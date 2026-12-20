# SPDX-License-Identifier: Apache-2.0
"""Single-tool MCP stdio adapter for public GitHub pull requests."""

import json
import re
import subprocess
import sys
from collections import deque
from pathlib import Path
from time import monotonic

from policy import CAP, decode

VERSION = "2025-11-25"
SUPPORTED = frozenset((VERSION, "2025-06-18"))
ID_WINDOW = 4096
ROOT = Path(__file__).resolve().parent

LIVE_TIMEOUT = 25
RENDER_TIMEOUT = 4

OWNER = re.compile(r"[A-Za-z0-9-]{1,39}")
REPO = re.compile(r"[A-Za-z0-9._-]{1,100}")

TOOL = {
    "name": "pr_status",
    "description": (
        "Query api.github.com without credentials for a public GitHub "
        "pull request. Returns open, closed_unmerged, or merged."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "owner": {
                "type": "string",
                "pattern": "^[A-Za-z0-9-]{1,39}$",
            },
            "repo": {
                "type": "string",
                "pattern": "^[A-Za-z0-9._-]{1,100}$",
                "not": {"enum": [".", ".."]},
            },
            "number": {
                "type": "integer",
                "minimum": 1,
                "maximum": 2147483647,
            },
        },
        "required": ["owner", "repo", "number"],
        "additionalProperties": False,
    },
    "annotations": {
        "readOnlyHint": True,
        "openWorldHint": True,
    },
}

HELLO = {
    "serverInfo": {"name": "rattle-mcp-server", "version": "0.1.0"},
    "capabilities": {"tools": {"listChanged": False}},
}

ERRORS = {
    -32700: "Invalid frame",
    -32600: "Invalid request",
    -32601: "Unknown method",
    -32602: "Invalid parameters",
    -32603: "Internal error",
    -32002: "Initialize first",
}

FAILURES = {
    2: "invalid_arguments",
    3: "not_found",
    4: "rate_limited",
    5: "unavailable",
}


def error(code, rid=None):
    return {
        "jsonrpc": "2.0",
        "id": rid,
        "error": {"code": code, "message": ERRORS[code]},
    }


def text(value, failed=False):
    return {"content": [{"type": "text", "text": value}], "isError": failed}


ALLOWED = frozenset(
    json.dumps(text(label), separators=(",", ":")).encode("ascii")
    for label in ("open", "closed_unmerged", "merged")
)


def planner_line(args):
    if type(args) is not dict or set(args) != {"owner", "repo", "number"}:
        raise ValueError("arguments")

    owner = args["owner"]
    repo = args["repo"]
    number = args["number"]

    if (
        type(owner) is not str
        or OWNER.fullmatch(owner) is None
        or type(repo) is not str
        or REPO.fullmatch(repo) is None
        or repo in (".", "..")
        or type(number) is not int
        or not 1 <= number <= 2147483647
    ):
        raise ValueError("arguments")

    return f"{owner}/{repo}/{number}\n".encode("ascii")


def child(name, data, timeout):
    return subprocess.run(
        [str(ROOT / name)],
        input=data,
        capture_output=True,
        timeout=timeout,
        env={},
        check=False,
    )


def render(packet):
    result = child("pr-render", packet, RENDER_TIMEOUT)
    if result.returncode or result.stderr or result.stdout not in ALLOWED:
        return text("unavailable", True)
    return json.loads(result.stdout)


def call(args, *, rate=None):
    try:
        line = planner_line(args)
    except ValueError:
        return text("invalid_arguments", True)

    if rate is not None and not rate.take(monotonic()):
        return text("rate_limited", True)

    try:
        live = child("pr-live", line, LIVE_TIMEOUT)

        # Failed processes contribute no usable output.
        if live.returncode:
            return text(FAILURES.get(live.returncode, "unavailable"), True)

        packet = live.stdout
        if (
            live.stderr
            or len(packet) != 3
            or packet[0] not in b"oc"
            or packet[1] not in b"01"
            or packet[2] not in b"01"
        ):
            return text("unavailable", True)

        # Preserve contradictory facts for the checked renderer.
        return render(packet)

    except (OSError, subprocess.SubprocessError):
        return text("unavailable", True)


class Rate:
    """Rolling per-session limits on attempted native lookups."""

    def __init__(self):
        self.minute = deque()
        self.hour = deque()

    def take(self, now):
        while self.minute and self.minute[0] <= now - 60:
            self.minute.popleft()
        while self.hour and self.hour[0] <= now - 3600:
            self.hour.popleft()

        if len(self.minute) >= 8 or len(self.hour) >= 48:
            return False

        self.minute.append(now)
        self.hour.append(now)
        return True


class Session:
    def __init__(self):
        self.phase = "start"
        self.version = None
        self.used = set()
        self.order = deque()
        self.rate = Rate()

    def remember(self, rid):
        """Reject recent duplicates without imposing a session lifetime."""
        if rid in self.used:
            return False

        if len(self.order) == ID_WINDOW:
            self.used.remove(self.order.popleft())

        self.used.add(rid)
        self.order.append(rid)
        return True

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

        if not self.remember(rid):
            return error(-32600, rid)

        if method.startswith("notifications/") or set(msg) - {
            "jsonrpc", "method", "params", "id"
        }:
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

            requested = params["protocolVersion"]
            chosen = requested if requested in SUPPORTED else VERSION
            self.version = chosen
            self.phase = "waiting"
            result = {**HELLO, "protocolVersion": chosen}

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

            result = call(args, rate=self.rate)

        else:
            return error(-32601, rid)

        return {"jsonrpc": "2.0", "id": rid, "result": result}


def serve(source, sink):
    session = Session()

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
            payload = json.dumps(
                reply,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode("utf-8")
            sink.write(payload + b"\n")
            sink.flush()


if __name__ == "__main__":
    if sys.argv[1:]:
        sys.exit(2)
    serve(sys.stdin.buffer, sys.stdout.buffer)
