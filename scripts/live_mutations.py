# SPDX-License-Identifier: Apache-2.0
"""Conditional MIR, source-review and adapter mutation evidence."""

import json
import re
import subprocess
import sys
from pathlib import Path

from mutations import attempt

TARGET = "//live:live"
SRC = "live/src/main.rt"
BUILD = "live/BUILD.bazel"
SPEC = "live/specs/Lib.antt"
POLICY = "live/proofs/Policy.antt"
SERVER = "server.py"


def goals(function, marker):
    return (f"error: `{function}` has goals", f"{SRC}:", marker)


PROOFS = {
    "L1": (
        [
            (
                SRC,
                "let request = wire.as_slice();",
                'let request: &[u8] = b"GET / HTTP/1.1\\r\\n\\r\\n";',
            )
        ],
        goals("contact", "prove"),
    ),
    "L2": (
        [
            (
                SRC,
                "let u = outbound::origin()?;",
                'let u = url::parse("https://example.invalid/")?;',
            )
        ],
        goals("authorize", "specs.Authorized"),
    ),
    "L3": (
        [
            (
                SRC,
                "exchange::interpret(number, raw.as_slice())",
                'exchange::interpret(b"8", raw.as_slice())',
            )
        ],
        goals("evaluate", "specs.Evaluated"),
    ),
    "L4": (
        [
            (
                SRC,
                "let mut buffer = Vec::zeroed(1179648);",
                "let mut buffer = Vec::zeroed(1179647);",
            )
        ],
        goals("contact", "prove"),
    ),
    "L5": (
        [
            (
                SRC,
                "return Outcome::Unavailable;",
                "return Outcome::Missing;",
            )
        ],
        goals("evaluate", "specs.Evaluated"),
    ),
    "L6": (
        [
            (
                SRC,
                "Outcome::Missing => (3, None)",
                "Outcome::Missing => (5, None)",
            )
        ],
        goals("encode", "specs.encode"),
    ),
    "L7": (
        [
            (
                SRC,
                "Outcome::Missing => (3, None)",
                "Outcome::Missing => (5, None)",
            ),
            (
                SPEC,
                "encode Missing = (3, none)",
                "encode Missing = (5, none)",
            ),
        ],
        ("error:", f"{POLICY}:", "selected input Missing hit"),
    ),
    "L8": (
        [
            (
                BUILD,
                '    axioms = ["tls::ffi::https_exchange"],\n',
                "",
            )
        ],
        ("live calls foreign code", "needs either foreign"),
    ),
    "L9": (
        [
            (
                BUILD,
                'axioms = ["tls::ffi::https_exchange"]',
                'axioms = ["tls::ffi::wrong_name"]',
            )
        ],
        (
            ("the program takes the contract of `tls::ffi::https_exchange` "
            "as an axiom"),
            "no `--axiom` allows that",
        ),
    ),
}

SOURCE = {
    "S1": (
        "let Some((u, wire, number)) = authorize(input) else {",
        ('let mut early = Vec::zeroed(1179648);\n'
        "    if let Some(first) = outbound::origin() {\n"
        '        let _ = tls::fetch(&first, b"x", early.as_mut_slice());\n'
        "    }\n"
        "    let Some((u, wire, number)) = authorize(input) else {"),
    ),
    "S2": (
        "        request,\n        buffer.as_mut_slice(),",
        ('        b"GET / HTTP/1.1\\r\\n\\r\\n",\n'
        "        buffer.as_mut_slice(),"),
    ),
    "S3": (
        "        destination,\n        request,",
        "        &u,\n        request,",
    ),
    "S4": (
        "let destination = &u;",
        ('let Some(other) = url::parse("https://example.invalid/") else {\n'
        "        return None;\n"
        "    };\n"
        "    let destination = &other;"),
    ),
    "S5": (
        "let raw = copy_body(bytes);",
        "let raw = copy_body(request);",
    ),
}

ADAPTER = {
    "A1": (
        "or type(number) is not int",
        "or not isinstance(number, int)",
        "test_isolation.Isolation.test_invalid_never_spawns",
    ),
    "A2": (
        'or repo in (".", "..")',
        'or repo == "."',
        "test_isolation.Isolation.test_invalid_never_spawns",
    ),
    "A3": (
        'env={},',
        "env=None,",
        "test_isolation.Isolation.test_environment_and_paths",
    ),
    "A4": (
        'if live.returncode:',
        'if live.returncode and not live.stdout:',
        "test_child.CheckedResult.test_nonzero_discards_stdout",
    ),
    "A5": (
        "result.stdout not in ALLOWED",
        "result.stdout.strip() not in ALLOWED",
        "test_child.CheckedResult.test_allowlist",
    ),
    "A6": (
        "chosen = requested if requested in SUPPORTED else VERSION",
        "chosen = VERSION",
        "test_wire.Protocol.test_protocol_versions",
    ),
    "A7": (
        "if rid in self.used:",
        "if rid in self.used or len(self.used) >= ID_WINDOW:",
        "test_wire.Protocol.test_id_window",
    ),
    "A8": (
        '        "id": rid,\n        "error": {"code": code, "message": ERRORS[code]},',
        '        "id": 0 if rid is None else rid,\n        "error": {"code": code, "message": ERRORS[code]},',
        "test_wire.Protocol.test_unreadable_id",
    ),
}


def replace_once(source, old, new):
    if not old or old == new or source.count(old) != 1:
        raise RuntimeError(f"expected exactly one edit site: {old!r}")
    return source.replace(old, new)


def audit(source):
    """Review guard. This is a syntactic check, separate from proof."""

    if len(re.findall(r"\btls\s*::\s*fetch\b", source)) != 1:
        raise ValueError("expected exactly one qualified TLS call")

    if re.search(r"\buse\s+tls\b|\bextern\b|\bunsafe\b", source):
        raise ValueError("unexpected transport import or foreign operation")

    start = source.index("fn contact(")
    end = source.index("\n#[total]\nfn evaluate(", start)
    contact = source[start:end]

    if source.count("outbound::prepare(") != 1:
        raise ValueError("planner call count")
    if source.count("outbound::origin(") != 1:
        raise ValueError("origin call count")
    if source.count("exchange::interpret(") != 1:
        raise ValueError("interpreter call count")

    ordered = (
        "let Some((u, wire, number)) = authorize(input) else {",
        "return None;",
        "let destination = &u;",
        "let request = wire.as_slice();",
        "let mut buffer = Vec::zeroed(1179648);",
        "specs.Authorized input.now destination.now request.now number.now",
        ("let (count, received) = tls::fetch(\n"
        "        destination,\n"
        "        request,\n"
        "        buffer.as_mut_slice(),\n"
        "    );"),
        "let Some(bytes) = received else {",
        "return Some((wire, number, None));",
        "let raw = copy_body(bytes);",
        "Some((wire, number, Some(raw)))",
    )

    offset = 0
    for item in ordered:
        if contact.count(item) != 1:
            raise ValueError(f"missing or repeated reviewed operation: {item}")
        position = contact.find(item, offset)
        if position < 0:
            raise ValueError(f"operation order changed: {item}")
        offset = position + len(item)

    if contact.count("tls::") != 1:
        raise ValueError("unexpected transport reference")

    if "exchange::" in contact or "projection::" in contact:
        raise ValueError("classification inside transport boundary")

    authorization = source[source.index("fn authorize(") : start]
    required = (
        "let (wire, number) = outbound::prepare(input)?;",
        "let u = outbound::origin()?;",
        "Some((u, wire, number))",
    )
    positions = [authorization.index(item) for item in required]
    if positions != sorted(positions):
        raise ValueError("authorization order changed")

    if "exchange::interpret(number, raw.as_slice())" not in source:
        raise ValueError("ticket or response substitution")


def source_controls():
    source = Path(SRC).read_text()
    audit(source)

    for label, (old, new) in SOURCE.items():
        mutated = replace_once(source, old, new)
        try:
            audit(mutated)
        except ValueError as exc:
            print(json.dumps({"test": label, "source_rejection": str(exc)}))
        else:
            raise RuntimeError(f"source guard missed {label}")


def container_only():
    if (
        Path.cwd() != Path("/opt/site")
        or not Path("/.dockerenv").is_file()
        or Path(".git").exists()
    ):
        raise RuntimeError("disposable build container required")

    for name in (SRC, BUILD, SPEC, POLICY, SERVER):
        path = Path(name)
        if not path.is_file() or path.resolve() != Path.cwd() / path:
            raise RuntimeError(f"unexpected path: {name}")


def run_unit(name):
    return subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "-v", name],
        capture_output=True,
        text=True,
        check=False,
    )


def adapter_controls():
    path = Path(SERVER)
    original = path.read_bytes()

    for label, (old, new, name) in ADAPTER.items():
        if run_unit(name).returncode:
            raise RuntimeError(f"adapter baseline failed for {name}")

        modified = replace_once(original.decode("utf-8"), old, new)
        try:
            path.write_text(modified)
            run = run_unit(name)
            log = run.stdout + run.stderr
            Path(label + ".log").write_text(log)
            caught = (
                run.returncode == 1
                and "FAIL:" in log
                and name.rsplit(".", 1)[1] in log
            )
        finally:
            path.write_bytes(original)

        if run_unit(name).returncode:
            raise RuntimeError(f"adapter restoration failed for {label}")
        if not caught:
            raise RuntimeError(f"adapter mutation missed: {label}")
        print(json.dumps({"test": label, "adapter_test_failure": True}))


def proof_controls():
    if attempt(TARGET)[0]:
        raise RuntimeError("a green live baseline is required")

    failures = []

    for label, (edits, markers) in PROOFS.items():
        original = {name: Path(name).read_bytes() for name, _, _ in edits}
        if len(original) != len(edits):
            raise RuntimeError(f"multiple edits to one file in {label}")

        changes = {
            name: replace_once(original[name].decode("utf-8"), old, new)
            for name, old, new in edits
        }

        try:
            for name, source in changes.items():
                Path(name).write_text(source)

            rc, log = attempt(TARGET)
            Path(label + ".log").write_text(log)
            missing = [marker for marker in markers if marker not in log]
            caught = rc == 1 and not missing
            if not caught:
                failures.append(label)
        finally:
            for name, data in original.items():
                Path(name).write_bytes(data)
            restored, restore_log = attempt(TARGET)
            if restored:
                Path(label + ".restore.log").write_text(restore_log)
                raise RuntimeError(f"baseline failed after {label}")

        print(
            json.dumps(
                {
                    "test": label,
                    "category": "verdict" if label in ("L8", "L9") else "proof",
                    "rc": rc,
                    "caught": caught,
                    "missing_markers": missing,
                    "restored": restored,
                }
            ),
            flush=True,
        )

    if failures:
        raise RuntimeError(f"review live diagnostics for {failures}")


if __name__ == "__main__":
    container_only()
    if sys.argv[1:] == ["--audit"]:
        audit(Path(SRC).read_text())
        print("Reviewed live call-site structure matches.")
    elif not sys.argv[1:]:
        source_controls()
        adapter_controls()
        proof_controls()
    else:
        raise SystemExit("usage: live_mutations.py [--audit]")
