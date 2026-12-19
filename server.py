"""Offline stdio subset; see DESIGN.md for proof and protocol boundaries."""

import json
import subprocess
import sys
from collections import deque
from pathlib import Path
from time import monotonic

from policy import CAP, decode, project

VERSION = "2025-11-25"
CASES = {"awesome-8": ("awesome-8.json", 8), "rattle-14": ("rattle-14.json", 14)}
TOOL = {
    "name": "pr_status",
    "description": "Classify an offline public PR snapshot. This does not query GitHub.",
    "inputSchema": {
        "type": "object",
        "properties": {"snapshot": {"type": "string", "enum": list(CASES)}},
        "required": ["snapshot"],
        "additionalProperties": False,
    },
    "annotations": {"readOnlyHint": True, "openWorldHint": False},
}
HELLO = {
    "protocolVersion": VERSION,
    "serverInfo": {"name": "pr-status-offline", "version": "0.1.0"},
    "capabilities": {"tools": {"listChanged": False}},
}


ERRORS = {
    -32700: "Invalid frame",
    -32600: "Invalid request",
    -32601: "Unknown method",
    -32603: "Internal error",
    -32602: "Invalid parameters",
    -32002: "Initialize first",
}


def error(code, rid=None):
    msg = {"jsonrpc": "2.0", "error": {"code": code, "message": ERRORS[code]}}
    if rid is not None:
        msg["id"] = rid
    return msg


def text(value, failed=False):
    return {"content": [{"type": "text", "text": value}], "isError": failed}


ROOT = Path(__file__).resolve().parent
# Validate the exact result bytes before passing them to the envelope encoder.
ALLOWED = frozenset(
    json.dumps(text(label), separators=(",", ":")).encode("ascii")
    for label in ("open", "closed_unmerged", "merged")
)


def classify(raw, expected_number):
    # A single configured executable; no user-supplied commands, arguments or paths.
    return render(project(raw, expected_number))


def profile_packet(raw):
    # Original bounded file bytes. Never rewrite, reorder or filter keys first.
    status = subprocess.run(
        [str(ROOT / "pr-project")], input=raw, capture_output=True, timeout=4, env={}, check=False
    )
    if status.returncode == 2 and not status.stdout and not status.stderr:
        raise ValueError("unsupported record")
    packet = status.stdout
    if (
        status.returncode
        or status.stderr
        or len(packet) != 3
        or packet[0] not in b"oc"
        or packet[1] not in b"01"
        or packet[2] not in b"01"
    ):
        raise RuntimeError("invalid projection")
    return packet


def render(packet):
    status = subprocess.run(
        [str(ROOT / "pr-render")], input=packet, capture_output=True, timeout=4, env={}, check=False
    )
    if status.returncode == 2 and not status.stdout and not status.stderr:
        raise ValueError("invalid status")
    if status.returncode or status.stderr or status.stdout not in ALLOWED:
        raise RuntimeError("invalid child response")
    return json.loads(status.stdout)


def call(args, *, profile=False):
    selector = args.get("snapshot")
    if set(args) != {"snapshot"} or not isinstance(selector, str) or selector not in CASES:
        return text("invalid_snapshot", True)
    try:
        filename, number = CASES[selector]
        with (ROOT / filename).open("rb") as src:
            raw = src.read(CAP + 1)
        record = decode(raw)
        if profile:
            # Separate trusted selector binding: the projector admits either number.
            if (
                not isinstance(record, dict)
                or type(record.get("number")) is not int
                or record["number"] != number
            ):
                raise ValueError("number")
            return render(profile_packet(raw))
        return classify(record, number)
    except (KeyError, ValueError):
        return text("unavailable", True)


class Rate:
    """Per-session rolling window for tools/call, including invalid arguments."""

    def __init__(self):
        self.starts = deque()

    def take(self, now):
        while self.starts and self.starts[0] <= now - 1.0:
            self.starts.popleft()
        if len(self.starts) >= 12:
            return False
        self.starts.append(now)
        return True


class Session:
    def __init__(self, *, profile=False):
        self.profile = profile
        self.phase = "start"
        self.used = set()
        self.rate = Rate()

    def handle(self, msg):
        if not isinstance(msg, dict):
            return error(-32600)
        rid = msg.get("id")
        if msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
            return error(-32600, rid if type(rid) in (int, str) else None)
        method = msg["method"]
        params = msg.get("params", {})
        if "id" not in msg:
            if (
                method == "notifications/initialized"
                and self.phase == "waiting"
                and isinstance(params, dict)
                and not set(params) - {"_meta"}
                and isinstance(params.get("_meta", {}), dict)
                and not set(msg) - {"jsonrpc", "method", "params"}
            ):
                self.phase = "ready"
            return None
        if not (
            (type(rid) is int and abs(rid) < 2**53)
            or (isinstance(rid, str) and len(rid.encode()) <= 128)
        ):
            return error(-32600, rid if type(rid) in (int, str) else None)
        if rid in self.used or len(self.used) >= 4096:
            return error(-32600, rid)
        self.used.add(rid)
        if method.startswith("notifications/") or set(msg) - {"jsonrpc", "method", "params", "id"}:
            return error(-32600, rid)
        if not isinstance(params, dict) or not isinstance(params.get("_meta", {}), dict):
            return error(-32602, rid)
        if method == "initialize":
            if self.phase != "start":
                return error(-32600, rid)
            who = params.get("clientInfo")
            if (
                not isinstance(params.get("protocolVersion"), str)
                or not isinstance(params.get("capabilities"), dict)
                or not isinstance(who, dict)
                or not all(isinstance(who.get(k), str) for k in ("name", "version"))
            ):
                return error(-32602, rid)
            self.phase = "waiting"
            result = HELLO
        elif method == "ping":
            result = {}
        elif self.phase != "ready":
            return error(-32002, rid)
        elif method == "tools/list":
            if set(params) - {"_meta"}:
                return error(-32602, rid)
            result = {"tools": [TOOL]}
        elif method == "tools/call":
            args = params.get("arguments", {})
            if (
                params.get("name") != TOOL["name"]
                or not isinstance(args, dict)
                or set(params) - {"name", "arguments", "_meta"}
            ):
                return error(-32602, rid)
            try:
                result = (
                    call(args, profile=self.profile)
                    if self.rate.take(monotonic())
                    else text("rate_limited", True)
                )
            except (RuntimeError, OSError, subprocess.SubprocessError):
                return error(-32603, rid)
        else:
            return error(-32601, rid)
        return {"jsonrpc": "2.0", "id": rid, "result": result}


def serve(source, sink, *, profile=False):
    session = Session(profile=profile)
    while line := source.readline(CAP + 2):
        if not line.endswith(b"\n"):
            while line and not line.endswith(b"\n"):
                line = source.readline(CAP + 2)
            reply = error(-32700)
        else:
            try:
                message = decode(line[:-1])
            except ValueError:
                reply = error(-32700)
            else:
                reply = session.handle(message)
        if reply is not None:
            payload = json.dumps(reply, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            sink.write(payload + b"\n")
            sink.flush()


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--six-field"]):
        sys.exit(2)
    serve(sys.stdin.buffer, sys.stdout.buffer, profile=bool(sys.argv[1:]))
