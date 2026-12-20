# SPDX-License-Identifier: Apache-2.0
"""Independent byte oracle for the generalized offline request planner."""

import os
import re
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

EXE = Path("bazel-bin/plan/plan")
# The HTTPS client's own runtime test, read from the pinned commit of a local clone.
HTTPS_DIR = Path(os.environ.get("HTTPS_DIR", ".collab/https"))
HTTPS_REV = "55aeaec520671e8db30a32089fd739899f76eb2f"


def https_runtime_test():
    if not HTTPS_DIR.is_dir():
        return None
    env = {"PATH": os.environ.get("PATH", ""), "GIT_NO_REPLACE_OBJECTS": "1"}
    got = subprocess.run(
        ["git", "-C", str(HTTPS_DIR), "show", f"{HTTPS_REV}:demo/src/tests.rt"],
        capture_output=True,
        env=env,
        timeout=20,
        check=False,
    )
    return got.stdout.decode() if got.returncode == 0 else None

EXAMPLES = (
    (b"mikamika06", b"awesome-rattle", 8),
    (b"anthropics", b"rattle", 14),
)

OWNER = re.compile(rb"[A-Za-z0-9-]{1,39}")
REPO = re.compile(rb"[A-Za-z0-9._-]{1,100}")
NUMBER = re.compile(rb"[1-9][0-9]{0,9}")

FIXED = (
    b"Host: api.github.com",
    b"Connection: close",
    b"Accept-Encoding: identity",
    b"User-Agent: rattle-mcp-server",
    b"Accept: application/vnd.github+json",
    b"X-GitHub-Api-Version: 2022-11-28",
)


def frame(owner, repo, number):
    return owner + b"/" + repo + b"/" + str(number).encode("ascii") + b"\n"


def request(owner, repo, number):
    target = b"/repos/" + owner + b"/" + repo + b"/pulls/" + str(number).encode("ascii")
    return b"\r\n".join((b"GET " + target + b" HTTP/1.1", *FIXED, b"", b""))


def expected(raw):
    if not raw.endswith(b"\n") or len(raw) > 152:
        return 2, b"", b""

    parts = raw[:-1].split(b"/")
    if len(parts) != 3:
        return 2, b"", b""

    owner, repo, number = parts
    if not OWNER.fullmatch(owner):
        return 2, b"", b""
    if repo in (b".", b"..") or not REPO.fullmatch(repo):
        return 2, b"", b""
    if not NUMBER.fullmatch(number):
        return 2, b"", b""

    n = int(number)
    if n > 2147483647:
        return 2, b"", b""

    return 0, request(owner, repo, n), b""


def accepted():
    return (
        *EXAMPLES,
        (b"a", b"b", 1),
        (b"-", b"_", 1),
        (b"0", b"...", 9),
        (b"A-1", b"Repo._-9", 10),
        (b"A", b".github", 99),
        (b"a", b"repo.git", 100),
        (b"a--b", b"a..b", 123456),
        (b"x", b"y", 999999999),
        (b"x", b"y", 1000000000),
        (b"x", b"y", 2000000000),
        (b"x", b"y", 2147483646),
        (b"x", b"y", 2147483647),
        (b"A" * 39, b"b" * 100, 2147483647),
    )


def rejected():
    return (
        b"",
        b"\n",
        b"awesome-8\n",
        b"rattle-14\n",
        b"/r/1\n",
        b"a//1\n",
        b"a/b/\n",
        b"a/b/0\n",
        b"a/b/00\n",
        b"a/b/01\n",
        b"a/b/0000000001\n",
        b"a/b/+1\n",
        b"a/b/-1\n",
        b"a/b/1.0\n",
        b"a/b/1e1\n",
        b"a/b/2147483648\n",
        b"a/b/3000000000\n",
        b"a/b/9999999999\n",
        b"a/b/10000000000\n",
        b"a/b/18446744073709551616\n",
        b"a/b/1",
        b"a/b/1\r\n",
        b"a/b/1\n\n",
        b"a/b/1\nX",
        b"a/b/1\n\x00",
        b"a/b/1\n{}",
        b"a/b/1\na/b/2\n",
        b"a/b/1/2\n",
        b"a/b/1 \n",
        b"a/b/ 1\n",
        b" a/b/1\n",
        b"a /b/1\n",
        b"a/b /1\n",
        b"a_b/r/1\n",
        b"a.b/r/1\n",
        b"a/./1\n",
        b"a/../1\n",
        b"a/%2e%2e/1\n",
        b"a/b%2Fc/1\n",
        b"a/b?x/1\n",
        b"a/b#x/1\n",
        b"a/b\\c/1\n",
        b"a/b:80/1\n",
        b"a/b@x/1\n",
        b"https://api.github.com/repos/a/b/pulls/1\n",
        b"/repos/a/b/pulls/1\n",
        b"a/b/1\r\nHost: example.invalid\r\n\r\n",
        b"a/b/1\nAuthorization: fixture\n",
        b"\xef\xbb\xbfa/b/1\n",
        b"\xc3\xa9/r/1\n",
        b"a/\xe2\x98\x83/1\n",
        "a/b/１\n".encode(),
        b"a/b/\xff\n",
        b"a\x00/r/1\n",
        b"a/r\x00/1\n",
        b"a" * 40 + b"/r/1\n",
        b"a/" + b"r" * 101 + b"/1\n",
        b"a/b/" + b"9" * 65536 + b"\n",
        b"x" * 65536,
    )


def cases():
    rows = {}

    for owner, repo, number in accepted():
        raw = frame(owner, repo, number)
        rows[raw] = (0, request(owner, repo, number), b"")

    for raw in rejected():
        rows[raw] = (2, b"", b"")

    # Each possible byte is tried in all three argument positions.
    # Some substitutions are valid and must preserve the changed bytes.
    for byte in range(256):
        unit = bytes([byte])
        for raw in (
            b"a" + unit + b"/r/1\n",
            b"a/r" + unit + b"/1\n",
            b"a/r/1" + unit + b"\n",
        ):
            rows.setdefault(raw, expected(raw))

    for owner, repo, number in EXAMPLES:
        raw = frame(owner, repo, number)
        for i in range(len(raw)):
            candidate = raw[:i] + raw[i + 1:]
            rows.setdefault(candidate, expected(candidate))
        for i in range(len(raw) + 1):
            for byte in b"\x00\n\r /?#%:\xff":
                candidate = raw[:i] + bytes([byte]) + raw[i:]
                rows.setdefault(candidate, expected(candidate))

    return rows


def run(raw):
    got = subprocess.run(
        [str(EXE)],
        input=raw,
        capture_output=True,
        timeout=10,
        check=False,
    )
    return got.returncode, got.stdout, got.stderr


class Reference(unittest.TestCase):
    def test_positive_cases(self):
        for owner, repo, number in accepted():
            raw = frame(owner, repo, number)
            self.assertEqual(expected(raw), (0, request(owner, repo, number), b""), raw)

    def test_negative_cases(self):
        for raw in rejected():
            self.assertEqual(expected(raw), (2, b"", b""), raw[:100])

    def test_maximum_frame(self):
        raw = frame(b"a" * 39, b"b" * 100, 2147483647)
        self.assertEqual(len(raw), 152)
        self.assertEqual(expected(raw)[0], 0)

    def test_exact_framing(self):
        for owner, repo, number in accepted():
            wire = request(owner, repo, number)
            self.assertTrue(wire.endswith(b"\r\n\r\n"))
            self.assertEqual(wire.count(b"\r\n\r\n"), 1)
            self.assertEqual(wire.count(b"\n"), wire.count(b"\r\n"))
            self.assertNotIn(b"Authorization:", wire)
            self.assertNotIn(b"Cookie:", wire)

    def test_matches_https_runtime_test(self):
        # Same bytes as the HTTPS client's own tested requests, except that this
        # project identifies itself in User-Agent instead of the HTTPS demo.
        text = https_runtime_test()
        if text is None:
            self.skipTest("pinned HTTPS clone not present")
        for owner, repo, number in EXAMPLES:
            literal = request(owner, repo, number).decode("ascii")
            self.assertEqual(literal.count("User-Agent: rattle-mcp-server\r\n"), 1)
            literal = literal.replace("rattle-mcp-server", "rattle-https-tls-demo")
            escaped = literal.replace("\r", "\\r").replace("\n", "\\n")
            self.assertEqual(text.count(f'b"{escaped}"'), 1)


class Plan(unittest.TestCase):
    def test_requests_and_refusals(self):
        self.assertTrue(EXE.is_file(), "missing linked request planner")
        rows = cases()

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = pool.map(run, rows)
            for raw, observed in zip(rows, results):
                self.assertEqual(observed, rows[raw], raw[:160])

        successes = sum(result[0] == 0 for result in rows.values())
        print(
            f"Planner inputs {len(rows)}, accepted {successes}, "
            f"refused {len(rows) - successes}"
        )


if __name__ == "__main__":
    unittest.main()
