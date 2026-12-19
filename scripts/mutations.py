"""Exercise proof checks in a disposable, prebuilt /opt/site, never in the source tree."""

import json
import subprocess
from pathlib import Path

LIB = "kernel/src/lib.rt"
CLI = "check/src/main.rt"
RENDER = "render/src/main.rt"
CASES = {
    "K1": [(LIB, "return 2;", "return 3;")],
    "K2": [
        (
            LIB,
            "    let state = byte_at(input, 0);",
            "    if byte_at(input, 3) == 255 { return 3; }\n    let state = byte_at(input, 0);",
        )
    ],
    "K3": [(CLI, "if input.len() != 3 {", "if input.len() < 3 {")],
    "K4": [
        (LIB, "return 2;", "return 3;"),
        ("kernel/specs/Lib.antt", "(eqb state 99) 2 0", "(eqb state 99) 3 0"),
    ],
    "R1": [(RENDER, "closed_unmerged", "closed_merged")],
    "R2": [(RENDER, r"open\"}],\"isError\":false}", r"open\"}],\"isError\":false}\n")],
    "R3": [(RENDER, "if tag == 1 {", "if tag == 2 {"), (RENDER, "if tag == 2 {", "if tag == 1 {")],
    "R4": [(RENDER, "if input.len() != 3 {", "if input.len() < 3 {")],
}


def attempt(target):
    run = subprocess.run(
        ["bazel", "build", "--config=recheck", "--jobs=4", target],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )
    return run.returncode, run.stdout


def main():
    if Path.cwd() != Path("/opt/site") or not Path("/.dockerenv").is_file() or Path(".git").exists():
        raise RuntimeError("Use only inside the disposable build container")
    rows = []
    for label, edits in CASES.items():
        target = {LIB: "//kernel:kernel", CLI: "//check:check", RENDER: "//render:render"}[edits[0][0]]
        assert attempt(target)[0] == 0
        originals = {name: Path(name).read_text() for name, _, _ in edits}
        try:
            for name, source in originals.items():
                # Compute all replacements against the original, including swaps.
                for start, old, new in sorted(
                    [(source.index(old), old, new) for path, old, new in edits if path == name],
                    reverse=True,
                ):
                    assert originals[name].count(old) == 1
                    assert source[start : start + len(old)] == old
                    source = source[:start] + new + source[start + len(old) :]
                Path(name).write_text(source)
            rc, log = attempt(target)
            Path("/opt/site/" + label + ".log").write_text(log)
            interesting = [
                s.strip()[:240]
                for s in log.splitlines()
                if any(
                    key in s
                    for key in ("error:", "goal ", "closed_unmerged_case", "  -->", "expected type")
                )
            ]
            expected = {
                "K1": "error: `decide` has goals",
                "K2": "error: `classify` has goals",
                "K4": "closed_unmerged_case xs = refl",
            }.get(label, "error: `answer` has goals")
            row = {
                "test": label,
                "rc": rc,
                "proof_failure": expected in log,
                "diagnostics": interesting[:7],
            }
        finally:
            for name, original in originals.items():
                Path(name).write_text(original)
            restored = attempt(target)[0]
        row["restored"] = restored
        print(json.dumps(row, ensure_ascii=False), flush=True)
        rows.append(row)
        if restored != 0:
            raise RuntimeError("baseline not restored")
    if not all(row["rc"] == 1 and row["proof_failure"] and row["diagnostics"] for row in rows):
        raise RuntimeError("inspect surviving mutation or absent diagnostic")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    main()
