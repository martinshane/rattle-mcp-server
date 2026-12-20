# SPDX-License-Identifier: Apache-2.0
"""Exchange proof mutations for a disposable /opt/site build container."""

import json
from pathlib import Path

from mutations import attempt

TARGET = "//exchange:offline"

SRC = "exchange/core/src/lib.rt"
RATE = "exchange/core/src/rate.rt"
SCAN = "exchange/core/src/scan.rt"
SPEC = "exchange/core/specs/Lib.antt"
CLI = "exchange/src/main.rt"
ROUTE = "exchange/specs/Lib.antt"
POLICY = "exchange/proofs/Policy.antt"


def goals(function, marker, source=SRC):
    return (
        f"error: `{function}` has goals",
        f"{source}:",
        marker,
    )


def witness(name, source=SPEC):
    return ("error:", f"{source}:", f"{name} = refl")


FAULTS = {
    # 404 classification.
    "E1": (
        [(SRC, "return Outcome::Missing;", "return Outcome::Unavailable;")],
        goals("failure", "specs.failure"),
    ),
    "E2": (
        [
            (SRC, "return Outcome::Missing;", "return Outcome::Unavailable;"),
            (SPEC, "cond (eqb code 404) Missing", "cond (eqb code 404) Unavailable"),
        ],
        witness("missing-404"),
    ),
    # All 429 responses must be limited.
    "E3": (
        [(SRC, "if code == 429 {", "if code == 428 {")],
        goals("failure", "specs.failure"),
    ),
    # Treat a bare 403 as evidence of rate limiting.
    "E4": (
        [
            (
                SRC,
                (
                    "if exhausted {\n        Outcome::Limited\n"
                    "    } else {\n        Outcome::Unavailable"
                ),
                (
                    "if exhausted {\n        Outcome::Limited\n"
                    "    } else {\n        Outcome::Limited"
                ),
            ),
            (
                SPEC,
                "forbidden b = cond b Limited Unavailable",
                "forbidden b = cond b Limited Limited",
            ),
        ],
        witness("bare-403"),
    ),
    # Redirect admitted to the body projector.
    "E5": (
        [(SRC, "    code == 200\n", "    code == 200 || code == 301\n")],
        goals("success", "specs.success"),
    ),
    "E6": (
        [
            (SRC, "    code == 200\n", "    code == 200 || code == 301\n"),
            (
                SPEC,
                "success code = eqb code 200",
                "success code = cond (eqb code 200) true (eqb code 301)",
            ),
        ],
        witness("moved-301"),
    ),
    # Wrong rate-limit field.
    "E7": (
        [
            (
                RATE,
                'b"x-ratelimit-remaining"',
                'b"x-ratelimit-limit"',
            )
        ],
        goals("rate-add", "specs.add", RATE),
    ),
    # Paired wrong field.
    "E8": (
        [
            (RATE, 'b"x-ratelimit-remaining"', 'b"x-ratelimit-limit"'),
            (
                SPEC,
                '(bytes "x-ratelimit-remaining")',
                '(bytes "x-ratelimit-limit")',
            ),
        ],
        witness("exact-zero"),
    ),
    # Accept two matching zero values.
    "E9": (
        [(RATE, "if !rest.is_empty() {", "if rest.len() > 1 {")],
        goals("rate-single", "specs.single", RATE),
    ),
    "E10": (
        [
            (RATE, "if !rest.is_empty() {", "if rest.len() > 1 {"),
            (
                SPEC,
                "cond (eqb (length xs) 0) (same x [ 48 ]) false",
                "cond (leb (length xs) 1) (same x [ 48 ]) false",
            ),
        ],
        witness("twice-403"),
    ),
    # Numeric parsing would mistakenly admit 00.
    "E11": (
        [
            (RATE, 'scan::same(first.as_slice(), b"0")',
             'scan::same(first.as_slice(), b"00")')
        ],
        goals("rate-single", "specs.single", RATE),
    ),
    # Lose trailing OWS normalization.
    "E12": (
        [(SCAN, "right(left(input))", "left(input)")],
        goals("scan-trim", "http.trim", SCAN),
    ),
    # Off-by-one in the supported final field count.
    "E13": (
        [
            (
                RATE,
                "more(99, headers, Vec::new())",
                "more(98, headers, Vec::new())",
            )
        ],
        goals("rate-exhausted", "specs.exhausted", RATE),
    ),
    # Accept close-delimited HTTP in the implementation alone.
    "E14": (
        [(SRC, "response::parse(wire)", "response::parse_closed(wire)")],
        goals("parse_wire", "goal returns"),
    ),
    # Change the accepted application size.
    "E15": (
        [(SRC, "wire.len() > 1179648", "wire.len() >= 1179648")],
        goals("interpret", "specs.Interpret"),
    ),
    # Ignore the planner's ticket.
    "E16": (
        [
            (
                CLI,
                "exchange::interpret(number, wire)",
                'exchange::interpret(b"8", wire)',
            )
        ],
        goals("dispatch", "specs.Dispatch", CLI),
    ),
    "E17": (
        [
            (
                CLI,
                "exchange::interpret(number, wire)",
                'exchange::interpret(b"8", wire)',
            ),
            (
                ROUTE,
                "ticket (some p) = some p.1",
                "ticket (some p) = some [ 56 ]",
            ),
        ],
        witness("ticket-fourteen", ROUTE),
    ),
    # An invalid line cannot become an availability error.
    "E18": (
        [
            (
                CLI,
                (
                    "let Some((_, number)) = outbound::prepare(line) else {\n"
                    "        return Outcome::Invalid;"
                ),
                (
                    "let Some((_, number)) = outbound::prepare(line) else {\n"
                    "        return Outcome::Unavailable;"
                ),
            )
        ],
        goals("dispatch", "specs.Dispatch", CLI),
    ),
    # Frame split and byte preservation.
    "E19": (
        [(CLI, r"cut(input, b'\n')", r"cut(input, b'\r')")],
        goals("process", "specs.Correct", CLI),
    ),
    "E20": (
        [(CLI, "dispatch(&line, wire)", "dispatch(&line, input)")],
        goals("process", "specs.Correct", CLI),
    ),
    # Exit code vocabulary.
    "E21": (
        [(CLI, "Outcome::Limited => (4, None)", "Outcome::Limited => (5, None)")],
        goals("encode", "specs.encode", CLI),
    ),
    "E22": (
        [
            (CLI, "Outcome::Limited => (4, None)", "Outcome::Limited => (5, None)"),
            (ROUTE, "encode Limited = (4, none)", "encode Limited = (5, none)"),
        ],
        ("error:", f"{POLICY}:", "selected input Limited hit"),
    ),
    # Project an unrelated byte slice.
    "E23": (
        [
            (
                SRC,
                "projection::document(requested, body)",
                "projection::document(requested, requested)",
            )
        ],
        # Caught in payload-returns at its projection-result argument; the
        # diagnostic shows the expected body, not the lemma name.
        (
            "error:",
            "exchange/core/proofs/Lib.antt:",
            "`known.args.body.now` (expected)",
        ),
    ),
    # Wrong rejection packet.
    "E24": (
        [(SRC, "None => Outcome::Unavailable,", "None => Outcome::Missing,")],
        goals("packet", "specs.packet"),
    ),
    # Change the implementation and its framing specification together.
    "E25": (
        [
            (SRC, "response::parse(wire)", "response::parse_closed(wire)"),
            (
                SPEC,
                "self_framed wire = parse false wire",
                "self_framed wire = parse true wire",
            ),
        ],
        witness("no-close-200"),
    ),
}


def container_only():
    if (
        Path.cwd() != Path("/opt/site")
        or not Path("/.dockerenv").is_file()
        or Path(".git").exists()
    ):
        raise RuntimeError("Use only inside a disposable build container")


def exercise():
    container_only()

    if attempt(TARGET)[0]:
        raise RuntimeError("a green exchange baseline is required")

    for path in (SRC, RATE, SCAN, SPEC, CLI, ROUTE, POLICY):
        source = Path(path)
        if not source.is_file() or source.resolve() != Path.cwd() / source:
            raise RuntimeError(f"unexpected source path: {path}")

    failures = []

    for label, (edits, markers) in FAULTS.items():
        original = {path: Path(path).read_bytes() for path, _, _ in edits}
        if len(original) != len(edits):
            raise RuntimeError(f"{label} expects one edit per file")

        replacements = {}
        for path, old, new in edits:
            source = original[path].decode("utf-8")
            if not old or old == new or source.count(old) != 1:
                raise RuntimeError(f"{label} expected one site in {path}: {old!r}")
            replacements[path] = source.replace(old, new).encode("utf-8")

        try:
            for path, data in replacements.items():
                Path(path).write_bytes(data)

            rc, log = attempt(TARGET)
            Path(label + ".log").write_text(log)
            missing = [marker for marker in markers if marker not in log]
            caught = rc == 1 and not missing
            if not caught:
                failures.append(label)
        finally:
            for path, data in original.items():
                Path(path).write_bytes(data)

            restored, restore_log = attempt(TARGET)
            if restored:
                Path(label + ".restore.log").write_text(restore_log)
                raise RuntimeError(f"baseline failed after {label}")

        print(
            json.dumps(
                {
                    "test": label,
                    "rc": rc,
                    "proof_failure": caught,
                    "restored": restored,
                    "missing_markers": missing,
                    "diagnostics": [
                        line[:200]
                        for line in log.splitlines()
                        if line.lstrip().startswith(("error:", "-->", "goal "))
                    ][:10],
                },
                ensure_ascii=False,
            ),
            flush=True,
        )

    if failures:
        raise RuntimeError(f"review diagnostics for {failures}")


if __name__ == "__main__":
    exercise()
