# SPDX-License-Identifier: Apache-2.0
"""Generalized outbound proof mutations in a disposable Linux build."""

import json
import subprocess
import sys
from pathlib import Path

from mutations import attempt

TARGET = "//plan:plan"
SRC = "outbound/src/lib.rt"
SPEC = "outbound/specs/Lib.antt"
GRAMMAR = "outbound/specs/Grammar.antt"
WITNESSES = "plan/proofs/Witnesses.antt"


def goals(function, marker):
    return (
        f"error: `{function}` has goals",
        f"{SRC}:",
        marker,
    )


def witness(declaration):
    return (
        "error:",
        f"{WITNESSES}:",
        f"{declaration} = refl",
    )


FAULTS = {
    # Change only the actual request host.
    "Q1": (
        [(SRC, "Host: api.github.com", "Host: example.invalid")],
        goals("wire", "specs.wire"),
    ),
    # Exchange the two validated path components.
    "Q2": (
        [
            (
                SRC,
                "Some((wire(owner, repo, number), number))",
                "Some((wire(repo, owner, number), number))",
            )
        ],
        goals("prepare", "specs.prepared"),
    ),
    # Accept one or more trailing bytes.
    "Q3": (
        [
            (
                SRC,
                "if !empty_bytes(tail) {",
                "if tail.len() > 1 {",
            )
        ],
        goals("parse", "specs.parse"),
    ),
    # Add a nonempty extra header.
    "Q4": (
        [
            (
                SRC,
                r"Accept-Encoding: identity\r\nUser-Agent:",
                r"Accept-Encoding: identity\r\nAuthorization: fixture\r\nUser-Agent:",
            )
        ],
        goals("wire", "specs.wire"),
    ),
    # Change the method alone.
    "Q5": (
        [(SRC, 'b"GET /repos/"', 'b"POST /repos/"')],
        goals("wire", "specs.wire"),
    ),
    # Change only the mathematical request table. Two checks fail: the
    # `wire` contract and the independent literal witnesses. Bazel stops at
    # whichever failing action finishes first, so either is accepted.
    "Q6": (
        [(SPEC, 'bytes "/pulls/"', 'bytes "/issues/"')],
        [goals("wire", "specs.wire"), witness("eight-example")],
    ),
    # Coordinated path change must fail at the independent fixture.
    "Q7": (
        [
            (SRC, 'b"/pulls/"', 'b"/issues/"'),
            (SPEC, 'bytes "/pulls/"', 'bytes "/issues/"'),
        ],
        witness("eight-example"),
    ),
    # Coordinated number substitution, including the PR 8 example.
    "Q8": (
        [
            (
                SRC,
                "out.extend_from_bytes(number);",
                'out.extend_from_bytes(b"9");',
            ),
            (
                SPEC,
                '++ bytes "/pulls/") ++ n)',
                '++ bytes "/pulls/") ++ bytes "9")',
            ),
        ],
        witness("eight-example"),
    ),
    # The transport origin is independently pinned.
    "Q9": (
        [
            (
                SRC,
                'url::parse("https://api.github.com/")',
                'url::parse("https://example.invalid/")',
            ),
            (
                SPEC,
                'parse_url (bytes "https://api.github.com/")',
                'parse_url (bytes "https://example.invalid/")',
            ),
        ],
        ("error:", f"{GRAMMAR}:", "origin-fixed = refl"),
    ),
    # Invalid owner alphabet.
    "Q10": (
        [
            (
                SRC,
                "b.is_ascii_alphanumeric() || b == b'-'",
                "b.is_ascii_alphanumeric() || b == b'-' || b == b'_'",
            )
        ],
        goals("owner_byte", "specs.owner_byte"),
    ),
    # Coordinated owner length widening.
    "Q11": (
        [
            (SRC, "input.len() <= 39", "input.len() <= 40"),
            (SPEC, "leb (length xs) 39", "leb (length xs) 40"),
        ],
        witness("owner-too-long"),
    ),
    # Repository length widening.
    "Q12": (
        [(SRC, "input.len() <= 100", "input.len() <= 101")],
        goals("repo_ok", "specs.repo_ok"),
    ),
    # Accept a reserved path component.
    "Q13": (
        [
            (
                SRC,
                '&& !same(input, b"..")',
                '&& !same(input, b"...")',
            )
        ],
        goals("repo_ok", "specs.repo_ok"),
    ),
    # Permit leading zero.
    "Q14": (
        [(SRC, "return *b != b'0',", "return *b != b'9',")],
        goals("leading", "specs.leading"),
    ),
    # Upper bound is inclusive.
    "Q15": (
        [
            (
                SRC,
                "if next > 2147483647 {",
                "if next >= 2147483647 {",
            )
        ],
        goals("digits", "specs.digits"),
    ),
    # Substitute the returned ticket while preserving the actual wire.
    "Q16": (
        [
            (
                SRC,
                "Some((wire(owner, repo, number), number))",
                "Some((wire(owner, repo, number), owner))",
            )
        ],
        goals("prepare", "specs.prepared"),
    ),
    # Accept a different line terminator.
    "Q17": (
        [(SRC, r"cut(last, b'\n')?", r"cut(last, b'\r')?")],
        goals("parse", "specs.parse"),
    ),
    # Coordinated method change.
    "Q18": (
        [
            (SRC, 'b"GET /repos/"', 'b"POST /repos/"'),
            (SPEC, 'bytes "GET /repos/"', 'bytes "POST /repos/"'),
        ],
        witness("eight-example"),
    ),
}


def container_only():
    if (
        Path.cwd() != Path("/opt/site")
        or not Path("/.dockerenv").is_file()
        or Path(".git").exists()
    ):
        raise RuntimeError("Use only inside the disposable build container")


def edited(source, edits):
    locations = []
    for old, new in edits:
        if not old or old == new or source.count(old) != 1:
            raise RuntimeError(f"expected one mutation site: {old!r}")
        locations.append((source.index(old), old, new))

    end = len(source)
    for start, old, new in sorted(locations, reverse=True):
        if start + len(old) > end:
            raise RuntimeError("overlapping mutation sites")
        source = source[:start] + new + source[start + len(old):]
        end = start
    return source


def exercise():
    container_only()
    if attempt(TARGET)[0]:
        raise RuntimeError("a green planner baseline is required")

    for filename in (SRC, SPEC, GRAMMAR, WITNESSES):
        path = Path(filename)
        if not path.is_file() or path.resolve() != Path.cwd() / path:
            raise RuntimeError(f"unexpected source path: {filename}")

    failures = []
    for label, (edits, markers) in FAULTS.items():
        originals = {
            name: Path(name).read_bytes()
            for name, _, _ in edits
        }
        changes = {
            name: edited(
                data.decode("utf-8"),
                [(old, new) for path, old, new in edits if path == name],
            ).encode("utf-8")
            for name, data in originals.items()
        }

        try:
            for name, data in changes.items():
                Path(name).write_bytes(data)

            rc, output = attempt(TARGET)
            Path(label + ".log").write_text(output)
            choices = markers if isinstance(markers, list) else [markers]
            hit = next(
                (c for c in choices if all(marker in output for marker in c)),
                None,
            )
            missing = [] if hit else [m for m in choices[0] if m not in output]
            matched = rc == 1 and hit is not None
            if not matched:
                failures.append(label)
        finally:
            for name, data in originals.items():
                Path(name).write_bytes(data)
            restored, baseline = attempt(TARGET)
            if restored:
                Path(label + ".restore.log").write_text(baseline)
                raise RuntimeError(f"baseline failed after {label}")

        print(
            json.dumps(
                {
                    "test": label,
                    "rc": rc,
                    "proof_failure": matched,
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


def verified_executable(name):
    executable = Path("bazel-bin") / name / name
    verdict = Path(str(executable) + ".verdict")
    axioms = Path(str(verdict) + ".axioms")
    if (
        not executable.is_file()
        or not verdict.is_file()
        or not verdict.stat().st_size
        or axioms.exists()
        or axioms.is_symlink()
        or executable.read_bytes() != verdict.read_bytes()
    ):
        raise RuntimeError(f"missing or inconsistent verdict for {name}")
    return str(executable)


def invoke(program, data):
    result = subprocess.run(
        [program],
        input=data,
        capture_output=True,
        timeout=20,
        check=False,
    )
    if result.stderr:
        raise RuntimeError(f"unexpected stderr from {program}")
    return result.returncode, result.stdout


def cross():
    # The existing projector still uses its original selector framing.
    # This checks the two common examples across separately built CLIs.
    container_only()
    planner = verified_executable("plan")
    projector = verified_executable("project")

    cases = (
        (
            b"mikamika06",
            b"awesome-rattle",
            b"8",
            b"awesome-8\n",
        ),
        (
            b"anthropics",
            b"rattle",
            b"14",
            b"rattle-14\n",
        ),
    )

    for owner, repo, number, legacy in cases:
        selector = owner + b"/" + repo + b"/" + number + b"\n"
        rc, wire = invoke(planner, selector)
        line, separator, rest = wire.partition(b"\r\n")
        expected = (
            b"GET /repos/" + owner + b"/" + repo
            + b"/pulls/" + number + b" HTTP/1.1"
        )
        if (
            rc != 0
            or line != expected
            or separator != b"\r\n"
            or not rest.startswith(b"Host: api.github.com\r\n")
        ):
            raise RuntimeError(f"wrong planner binding for {selector!r}")

        for candidate in (b"8", b"14", b"9"):
            raw = (
                b'{"number":' + candidate
                + b',"state":"closed","merged":false,'
                + b'"merged_at":null,"title":"","body":null}'
            )
            observed = invoke(projector, legacy + raw)
            wanted = (0, b"c00") if candidate == number else (2, b"")
            if observed != wanted:
                raise RuntimeError(
                    f"wrong projector binding for {legacy!r}, {candidate!r}"
                )

            if invoke(planner, selector + raw) != (2, b""):
                raise RuntimeError("planner accepted an appended document")

    print(json.dumps({"legacy_cross_check": "passed", "selectors": 2}))


if __name__ == "__main__":
    if sys.argv[1:] == ["--cross"]:
        cross()
    elif len(sys.argv) == 1:
        exercise()
    else:
        raise SystemExit("usage: plan_mutations.py [--cross]")
