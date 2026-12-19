"""Check independent JSON projection obligations in a disposable Linux build only."""

import json
from pathlib import Path

from mutations import attempt

TARGET = "//project:project"
SRC = "project/src/main.rt"
SPEC = "project/specs/Lib.antt"
CAL = "project/src/calendar.rt"
RULES = "project/specs/Calendar.antt"
TITLE = (SRC, "state(status),", "state(title),")
FAULTS = {
    "P1": (
        [TITLE],
        (
            "row-returns known = grind_qf",
            "known.state.result ≡ state known.in-Some-b.field-0.now",
            "project/proofs/Lib.antt:",
        ),
    ),
    "P2": (
        [TITLE, (SPEC, "(state b)", "(state e)")],
        (
            "expected type `tree n (profile n s m a title body) ≡ some (facts s m a)`",
            "project/proofs/Profile.antt:",
            # Distinct final packet obligations; review again if the proof moves.
            "--> project/proofs/Witnesses.antt:105:8",  # original-packet
            "--> project/proofs/Witnesses.antt:119:8",  # changed-packet
            "--> project/proofs/Witnesses.antt:130:8",  # fourteen-packet
            "--> project/proofs/Orders.antt:443:8",  # reordered-packet
            "expected type `tree false (as_object reordered-pairs) ≡ some (99 ∷ 48 ∷ 48 ∷ [])`",
        ),
    ),
    "P3": (
        [(SRC, "if items.len() != 6 {", "if items.len() < 6 {")],
        (
            "error: `fields` has goals",
            "project/src/main.rt:",
            "goal lookup-requires,",
            "goal lookup-2-requires,",
            "goal lookup-3-requires,",
            "goal lookup-4-requires,",
            "goal lookup-5-requires,",
            "goal lookup-6-requires,",
            "goal returns,",
            "specs.fields eight items.now",
        ),
    ),
    "P4": (
        [(SRC, "if input.len() > 65536 {", "if input.len() >= 65536 {")],
        ("error: `document` has goals", "project/src/main.rt:", "goal returns-then-len-ge65536"),
    ),
    "P5": (
        [(SRC, "return document(true, raw);", "return document(false, raw);")],
        (
            "error: `answer` has goals",
            "project/src/main.rt:",
            "goal returns-then-equal_bytes,",
            "specs.Correct input.now result",
        ),
    ),
    "P6": (
        [
            (
                SRC,
                'return same_text(s, "14");',
                'if same_text(s, "8") { return true; }\n            return same_text(s, "14");',
            ),
            (
                SPEC,
                '(same_text n.text (bytes "14"))',
                '(same_text n.text (bytes "8") || same_text n.text (bytes "14"))',
            ),
        ],
        (
            "error:",
            "project/proofs/Profile.antt:",
            "cross-tree false true",
            "expected type `tree false (profile true s m a title body) ≡ none`",
        ),
    ),
    "P7": (
        [(path, r'"awesome-8\n"', '"awesome-8 "') for path in (SRC, SPEC)],
        (
            "error:",
            "--> project/proofs/Witnesses.antt:98:5",
            "--> project/proofs/Witnesses.antt:111:5",
            "--> project/proofs/Witnesses.antt:144:5",
            "framed true original",
            "framed true changed",
            "reject-cross fourteen true false",
        ),
    ),
    "P8": (
        [(SRC, "visit(key, &items[3], e)", "visit(key, &items[4], e)")],
        (
            "error:",
            "--> project/proofs/Lib.antt:72:5",  # lookup-returns
            "lookup-ensures-as-written",
            "known.args.key known.args.items known.visit-a.result.1",
            "lookup known.args.key.now known.args.items.now",
        ),
    ),
    "P9": (
        [
            (SRC, "return (true, None);", "return prior;"),
            (SPEC, "cond prior.0 none (some value)", "cond prior.0 prior.1 (some value)"),
        ],
        (
            "error:",
            "--> project/proofs/Orders.antt:69:29",
            "visit-rule key item prior = refl",
            "--> project/proofs/Orders.antt:83:33",
            "keep-summary true value [ x ] = refl",
            "--> project/proofs/Orders.antt:131:31",
            "commute true true a b prior = refl",
        ),
    ),
    "P10": (
        [
            (
                SRC,
                '    row(\n        eight,\n        lookup("number", items),',
                (
                    '    if !same_text(items[0].0.as_str(), "number") { return None; }\n'
                    '    row(\n        eight,\n        lookup("number", items),'
                ),
            ),
            (
                SPEC,
                (
                    "abbrev pub checked : Bool → List Pair → Option Bytes\n"
                    "checked eight xs =\n    cond (eqb (length xs) 6) (by-name eight xs) none"
                ),
                (
                    "abbrev pub first-number : List Pair → Bool\n"
                    "first-number [] = false\n"
                    'first-number (p ∷ _) = same_text p.0 (bytes "number")\n\n'
                    "abbrev pub checked : Bool → List Pair → Option Bytes\n"
                    "checked eight xs =\n    cond (eqb (length xs) 6 && first-number xs) (by-name eight xs) none"
                ),
            ),
        ],
        (
            "error:",
            "--> project/proofs/Orders.antt:182:13",  # order-invariant
            "cond (eqb (perm-size moves i) 6)",
            "&& first-number xs` (required)",
            "--> project/proofs/Orders.antt:443:8",  # reordered-packet
            "expected type `tree false (as_object reordered-pairs) ≡ some (99 ∷ 48 ∷ 48 ∷ [])`",
        ),
    ),
    "P11": (
        [(CAL, "two(text[5], text[6]),", "two(text[6], text[5]),")],
        (
            "error: `calendar-date_part` has goals",
            "project/src/calendar.rt:",
            "goal returns,",
            "twin.date_part",
        ),
    ),
    "P12": (
        [
            (CAL, "year % 400 == 0", "year % 100 == 0"),
            (RULES, "eqb (year % 400) 0", "eqb (year % 100) 0"),
        ],
        (
            "error:",
            "project/proofs/Times.antt:",
            "common-1900 = refl",
            "common-parse refl (sample-moves common-text)",
        ),
    ),
    "P13": (
        [
            (CAL, "year % 400 == 0", "year % 800 == 0"),
            (RULES, "eqb (year % 400) 0", "eqb (year % 800) 0"),
        ],
        (
            "error:",
            "project/proofs/Times.antt:",
            "leap-2000 = refl",
            "omega, leap-parse, leap-fine, refl",
        ),
    ),
    "P14": (
        [
            (CAL, "    s < 60", "    s < 61"),
            (RULES, "ltb second 60", "ltb second 61"),
        ],
        ("error:", "project/proofs/Times.antt:", "no-leap-second = refl"),
    ),
}


def exercise():
    if Path.cwd() != Path("/opt/site") or not Path("/.dockerenv").is_file() or Path(".git").exists():
        raise RuntimeError("Use only inside the disposable build container")
    if not __debug__ or attempt(TARGET)[0]:
        raise RuntimeError("a green build and enabled assertions are required")
    failures = []
    for label, (edits, markers) in FAULTS.items():
        original = {name: Path(name).read_text() for name, _, _ in edits}
        assert len(original) == len(edits)
        try:
            for name, old, new in edits:
                assert original[name].count(old) == 1
                Path(name).write_text(original[name].replace(old, new))
            rc, output = attempt(TARGET)
            Path(label + ".log").write_text(output)
            matched = rc == 1 and all(m in output for m in markers)
            if not matched:
                failures.append(label)
        finally:
            for name, baseline in original.items():
                Path(name).write_text(baseline)
            restored = attempt(TARGET)[0]
        print(
            json.dumps(
                {
                    "test": label,
                    "rc": rc,
                    "proof_failure": matched,
                    "restored": restored,
                    "diagnostics": [
                        s[:180]
                        for s in output.splitlines()
                        if s.lstrip().startswith(("error:", "-->", "goal "))
                    ][:8],
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
        if restored:
            raise RuntimeError(f"baseline failed after {label}")
    if failures:
        raise RuntimeError(f"review diagnostics for {failures}")


if __name__ == "__main__":
    exercise()
