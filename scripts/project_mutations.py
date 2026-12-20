# SPDX-License-Identifier: Apache-2.0
"""Projection proof mutations. Disposable /opt/site build container only."""

import json
from pathlib import Path

from mutations import attempt

TARGET = "//project:project"
SRC = "projection/src/lib.rt"
SPEC = "projection/specs/Lib.antt"
CAL = "projection/src/calendar.rt"
RULES = "projection/specs/Calendar.antt"
CLI = "project/src/main.rt"
SEARCH = "projection/proofs/Search.antt"
LAWS = "projection/specs/Laws.antt"
WITNESSES = "project/proofs/Witnesses.antt"
TIMES = "project/proofs/Times.antt"
ROUTE = "project/specs/Lib.antt"


def goals(function, marker, source=SRC):
    return (
        f"error: `{function}` has goals",
        f"{source}:",
        marker,
    )


def witness(declaration, source=WITNESSES):
    return (
        "error:",
        f"{source}:",
        f"{declaration} = refl",
    )


FAULTS = {
    # Wrong decoded field role.
    "P1": (
        [(SRC, 'lookup("state", items)', 'lookup("title", items)')],
        goals("fields", "specs.fields"),
    ),
    # Restore the obsolete six-member gate.
    "P2": (
        [
            (
                SRC,
                '    row(\n        requested,\n        lookup("number", items),',
                (
                    '    if items.len() != 6 { return None; }\n'
                    '    row(\n        requested,\n        lookup("number", items),'
                ),
            )
        ],
        goals("fields", "specs.fields"),
    ),
    # Drop the final relevant lookup.
    "P3": (
        [(SRC, 'lookup("merged_at", items)', 'lookup("merged", items)')],
        goals("fields", "specs.fields"),
    ),
    # Reject the exact body cap.
    "P4": (
        [(SRC, "input.len() > 1048576", "input.len() >= 1048576")],
        goals("document", "goal returns-then-len-ge1048576"),
    ),
    # Bind to a constant instead of the actual planner ticket.
    "P5": (
        [
            (
                CLI,
                "projection::document(number, raw)",
                'projection::document(b"8", raw)',
            )
        ],
        goals("dispatch", "specs.Dispatch", CLI),
    ),
    # Permit first-match behavior.
    "P6": (
        [(SRC, "return (true, None);", "return prior;")],
        goals("visit", "specs.visit"),
    ),
    # Paired first-match behavior breaks the independent summary theorem.
    "P7": (
        [
            (SRC, "return (true, None);", "return prior;"),
            (
                SPEC,
                "cond prior.0 none (some value)",
                "cond prior.0 prior.1 (some value)",
            ),
        ],
        ("error:", f"{SEARCH}:", "keep-summary true value [ x ] = refl"),
    ),
    # Last-match semantics.
    "P8": (
        [(SRC, "return (true, None);", "return (true, Some(&item.1));")],
        goals("visit", "specs.visit"),
    ),
    # Compare roots with a different key during the scan.
    "P9": (
        [
            (
                SRC,
                "prior = visit(key, item, prior);",
                'prior = visit("merged", item, prior);',
            )
        ],
        ("error: `scan` has goals", f"{SRC}:", "loop-item"),
    ),
    # Methodically preserve contradictions.
    "P10": (
        [
            (
                SRC,
                "Some([s, m, a])",
                "Some([s, a, m])",
            )
        ],
        goals("assemble", "specs.assemble"),
    ),
    # Paired swap is caught by the independent packet theorem.
    "P11": (
        [
            (SRC, "Some([s, m, a])", "Some([s, a, m])"),
            (SPEC, "some [ s, m, a ]", "some [ s, a, m ]"),
        ],
        ("error:", f"{LAWS}:", "packet-code false false true = refl"),
    ),
    # Wrong field spelling.
    "P12": (
        [(SRC, 'lookup("number", items)', 'lookup("id", items)')],
        goals("fields", "specs.fields"),
    ),
    # Silently accept a mismatched number.
    "P13": (
        [
            (
                SRC,
                "return same_bytes(n.as_str().as_bytes(), requested)",
                'return same_bytes(requested, requested)',
            )
        ],
        goals("ticket", "specs.ticket"),
    ),
    # The entire raw document must reach the reader unchanged.
    "P14": (
        [
            (
                CLI,
                "dispatch(&line, raw)",
                "dispatch(&line, input)",
            )
        ],
        goals("process", "specs.Route", CLI),
    ),
    # Mistake CR for the first LF.
    "P15": (
        [(CLI, r"cut(input, b'\n')?", r"cut(input, b'\r')?")],
        goals("process", "specs.Route", CLI),
    ),
    # Change the planner terminator.
    "P16": (
        [(CLI, r"line.push(b'\n');", r"line.push(b'\r');")],
        goals("header", "specs.header", CLI),
    ),
    # Calendar digit positions.
    "P17": (
        [(CAL, "two(text[5], text[6]),", "two(text[6], text[5]),")],
        goals("calendar-date_part", "twin.date_part", CAL),
    ),
    # Gregorian century exception.
    "P18": (
        [
            (CAL, "year % 400 == 0", "year % 100 == 0"),
            (RULES, "eqb (year % 400) 0", "eqb (year % 100) 0"),
        ],
        witness("common-1900", TIMES),
    ),
    # A multiple of 400 must remain a leap year.
    "P19": (
        [
            (CAL, "year % 400 == 0", "year % 800 == 0"),
            (RULES, "eqb (year % 400) 0", "eqb (year % 800) 0"),
        ],
        witness("leap-2000", TIMES),
    ),
    # Leap seconds remain excluded.
    "P20": (
        [
            (CAL, "    s < 60", "    s < 61"),
            (RULES, "ltb second 60", "ltb second 61"),
        ],
        witness("no-leap-second", TIMES),
    ),
    # Paired selector of an irrelevant field.
    "P21": (
        [
            (SRC, 'lookup("state", items)', 'lookup("title", items)'),
            (
                SPEC,
                '(lookup (bytes "state") xs)',
                '(lookup (bytes "title") xs)',
            ),
        ],
        # The independent laws (profile-tree, observed) keep literal "state";
        # the diagnostic names the clash, not the declaration.
        ("error:", f"{LAWS}:", '`"state"` (expected) and the other has `"title"`'),
    ),
    # Contradictory status is not a projection failure.
    "P22": (
        [
            (
                SRC,
                "    Some([s, m, a])",
                "    if m != a { return None; }\n    Some([s, m, a])",
            )
        ],
        goals("assemble", "specs.assemble"),
    ),
    # Require the explicit first-LF evidence in the public relation.
    "P23": (
        [
            (
                ROUTE,
                "Valid h n =\n    Lacks 10 h\n    × (a : Bytes)",
                "Valid h n =\n    (a : Bytes)",
            )
        ],
        ("error:", f"{ROUTE}:", "explicit-line-guard h n evidence = evidence.0"),
    ),
    # Paired collapse of the state codes.
    "P24": (
        [
            (SRC, "return b'o';", "return b'c';"),
            (
                SPEC,
                'cond (same_text s (bytes "open")) 111',
                'cond (same_text s (bytes "open")) 99',
            ),
        ],
        witness("state-code true", LAWS),
    ),
    # Admit an otherwise valid timestamp with surplus bytes.
    "P25": (
        [
            (CAL, "if text.len() != 20 {", "if text.len() < 20 {"),
            (RULES, "eqb (length xs) 20", "leb 20 (length xs)"),
        ],
        witness("exact-timestamp-width", LAWS),
    ),
    # Give April 31 days and May 30 days on both sides.
    "P26": (
        [
            (CAL, "if month == 4 {", "if month == 5 {"),
            (RULES, "eqb month 4 ||", "eqb month 5 ||"),
        ],
        witness("no-april-thirty-one", TIMES),
    ),
    # Repeated root names must never yield the first value.
    "P27": (
        [
            (
                SPEC,
                "summary (_ ∷ _ ∷ _) = (true, none)",
                "summary (j ∷ _ ∷ _) = (true, some j)",
            )
        ],
        witness("repeated-root x y", LAWS),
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
        raise RuntimeError("a green projector baseline is required")

    for path in (SRC, SPEC, CLI, CAL, RULES, SEARCH, LAWS, WITNESSES, TIMES, ROUTE):
        source = Path(path)
        if not source.is_file() or source.resolve() != Path.cwd() / source:
            raise RuntimeError(f"unexpected source path: {path}")

    failures = []

    for label, (edits, markers) in FAULTS.items():
        original = {path: Path(path).read_bytes() for path, _, _ in edits}

        if len(original) != len(edits):
            raise RuntimeError(f"{label} expects at most one edit per file")

        replacements = {}
        for path, old, new in edits:
            source = original[path].decode("utf-8")
            if not old or old == new or source.count(old) != 1:
                raise RuntimeError(f"{label} expected one site in {path}: {old!r}")
            replacements[path] = source.replace(old, new).encode("utf-8")

        try:
            for path, data in replacements.items():
                Path(path).write_bytes(data)

            rc, output = attempt(TARGET)
            Path(label + ".log").write_text(output)

            missing = [marker for marker in markers if marker not in output]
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
                        for line in output.splitlines()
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
