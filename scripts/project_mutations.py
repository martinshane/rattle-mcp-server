"""Check independent JSON projection obligations in a disposable Linux build only."""

import json
from pathlib import Path

from mutations import attempt

TARGET = "//project:project"
SRC = "project/src/main.rt"
SPEC = "project/specs/Lib.antt"
TITLE = (SRC, "state(&b.1),", "state(&e.1),")
FAULTS = {
    "P1": (
        [TITLE],
        (
            "row-returns known = grind_qf",
            "known.state.result ≡ state known.args.b.now.1",
            "project/proofs/Lib.antt:",
        ),
    ),
    "P2": (
        [TITLE, (SPEC, "(state b.1)", "(state e.1)")],
        (
            "expected type `tree (profile n s m a title body)",
            "project/proofs/Profile.antt:",
            # Distinct final packet obligations; review again if the proof moves.
            "--> project/proofs/Witnesses.antt:81:6",  # original-packet
            "--> project/proofs/Witnesses.antt:93:6",  # changed-packet
        ),
    ),
    "P3": (
        [(SRC, "if items.len() != 6 {", "if items.len() < 6 {")],
        ("error: `fields` has goals", "project/src/main.rt:", "goal returns,", "specs.fields items.now"),
    ),
    "P4": (
        [(SRC, "if input.len() > 65536 {", "if input.len() >= 65536 {")],
        ("error: `answer` has goals", "project/src/main.rt:", "goal returns-then-len-ge65536"),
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
                    ][:5],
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
