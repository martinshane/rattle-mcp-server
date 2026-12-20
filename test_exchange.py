# SPDX-License-Identifier: Apache-2.0
"""Independent restricted HTTP model and complete offline exchange corpus."""

import re
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from policy import normalize

EXE = Path("bazel-bin/exchange/offline")
FIXTURES = Path("tests/fixtures/exchange")

WIRE = 1179648
HEAD = 16384
BODY = 1048576
FIELDS = 100
INFO = 8
CHUNKS = 4096

PR8 = b"mikamika06/awesome-rattle/8\n"
PR14 = b"anthropics/rattle/14\n"
MISSING = b"anthropics/rattle/2147483647\n"

OWNER = re.compile(rb"[A-Za-z0-9-]{1,39}")
REPO = re.compile(rb"[A-Za-z0-9._-]{1,100}")
NUMBER = re.compile(rb"[1-9][0-9]{0,9}")
FIELD = re.compile(rb"[A-Za-z0-9!#$%&'*+\-.^_`|~]+")
VALUE = re.compile(rb"[\t\x20-\x7e]*")
STATUS = re.compile(rb"HTTP/1\.1 ([0-9]{3}) ([\t\x20-\x7e]*)")
HEX = re.compile(rb"[0-9A-Fa-f]{1,8}")

RATE = b"x-ratelimit-remaining"

INVALID = (2, b"")
NOT_FOUND = (3, b"")
LIMITED = (4, b"")
UNAVAILABLE = (5, b"")
MERGED = (0, b"c11")
CLOSED = (0, b"c00")


def require(condition):
    if not condition:
        raise ValueError("HTTP profile")


def planner(prefix):
    parts = prefix.split(b"/")
    if len(parts) != 3:
        raise ValueError("planner")
    owner, repo, number = parts
    if (
        OWNER.fullmatch(owner) is None
        or REPO.fullmatch(repo) is None
        or repo in (b".", b"..")
        or NUMBER.fullmatch(number) is None
        or int(number) > 2147483647
    ):
        raise ValueError("planner")
    return int(number)


def decimal(text):
    require(bool(text) and text.isdigit())
    value = 0
    for byte in text:
        value = value * 10 + byte - 48
        require(value <= BODY)
    return value


def parse_head(block):
    lines = block.split(b"\r\n")
    match = STATUS.fullmatch(lines[0])
    require(match is not None)
    assert match is not None
    code = int(match.group(1))
    require(100 <= code <= 599 and code != 101)
    require(len(lines) - 1 <= FIELDS)

    framing = None
    names = []

    for row in lines[1:]:
        name, colon, value = row.partition(b":")
        require(colon == b":")
        require(FIELD.fullmatch(name) is not None)
        require(VALUE.fullmatch(value) is not None)
        name = name.lower()
        value = value.strip(b" \t")
        names.append((name, value))

        if name == b"content-length":
            require(framing is None)
            framing = decimal(value)
        elif name == b"transfer-encoding":
            require(framing is None and value.lower() == b"chunked")
            framing = "chunked"

    if code < 200 or code == 204:
        require(framing is None)

    return code, names, framing


def decode_chunks(raw):
    offset = 0
    decoded = bytearray()

    for index in range(CHUNKS + 1):
        end = raw.find(b"\r\n", offset)
        require(end >= offset)
        spelling = raw[offset:end]
        require(HEX.fullmatch(spelling) is not None)
        size = int(spelling, 16)
        require(size <= BODY - len(decoded))

        start = end + 2
        after = start + size
        require(after + 2 <= len(raw))
        require(raw[after : after + 2] == b"\r\n")

        offset = after + 2
        if size == 0:
            require(offset == len(raw))
            return bytes(decoded)

        require(index < CHUNKS)
        decoded.extend(raw[start:after])

    raise ValueError("chunk count")


def http(raw):
    require(len(raw) <= WIRE)
    offset = 0

    for index in range(INFO + 1):
        end = raw.find(b"\r\n\r\n", offset, HEAD)
        require(end >= offset)

        code, fields, framing = parse_head(raw[offset:end])
        offset = end + 4

        if code >= 200:
            break
        require(index < INFO)
    else:
        raise ValueError("no final response")

    wire_body = raw[offset:]

    if code in (204, 304):
        require(not wire_body)
        body = b""
    elif framing == "chunked":
        body = decode_chunks(wire_body)
    else:
        require(type(framing) is int)
        require(len(wire_body) <= BODY)
        require(len(wire_body) == framing)
        body = wire_body

    if code == 205:
        require(not body)

    return code, fields, body


def expected(frame):
    prefix, lf, raw = frame.partition(b"\n")
    if not lf:
        return INVALID

    try:
        number = planner(prefix)
    except ValueError:
        return INVALID

    try:
        code, fields, body = http(raw)
    except ValueError:
        return UNAVAILABLE

    if code == 404:
        return NOT_FOUND
    if code == 429:
        return LIMITED
    if code == 403:
        values = [value for name, value in fields if name == RATE]
        return LIMITED if values == [b"0"] else UNAVAILABLE
    if code != 200:
        return UNAVAILABLE

    try:
        return 0, normalize(body, number)
    except ValueError:
        return UNAVAILABLE


# Independent expectations for every fixture, including the negative
# controls whose classification could otherwise agree by accident.

GOOD8 = {
    "chunked-7",
    "chunked-31",
    "chunked-257",
    "chunked-4096",
    "chunked-65536",
    "leading-zero-length",
    "mixed-te",
    "info-eight",
    "body-near",
    "body-exact",
    "chunk-body-exact",
    "nested-conflict",
    "prompt",
    "reordered",
    "irrelevant-duplicate",
}

LIMITS = {
    "429",
    "429-positive",
    "403-zero",
    "403-ows",
    "403-unrelated",
    "403-invalid-json",
    "403-info-conflict",
    "403-field-100-framed",
}

MISSING_CASES = {
    "head-exact",
    "fields-100-framed",
    "chunks-4096",
}

BAD = {
    "close",
    "fields-100",
    "fields-101-framed",
    "403-field-100",
    "403-field-101-framed",
    "403-none",
    "403-positive",
    "403-empty",
    "403-double",
    "403-comma",
    "403-internal",
    "403-suffix",
    "403-retry",
    "403-duplicate",
    "403-conflict",
    "403-reverse-conflict",
    "403-body-only",
    "403-info-only",
    "301",
    "302",
    "500",
    "204",
    "204-length",
    "205",
    "304",
    "101",
    "info-nine",
    "truncated",
    "extra-byte",
    "duplicate-length",
    "cl-te",
    "bad-crlf",
    "bare-lf",
    "bad-version",
    "bad-name",
    "folded",
    "obs-text",
    "bad-length",
    "bad-transfer",
    "404-truncated",
    "429-truncated",
    "403-truncated",
    "chunk-truncated",
    "chunk-extra",
    "chunk-extension",
    "chunk-trailer",
    "chunk-nine-digits",
    "chunk-oversize",
    "chunks-4097",
    "head-over",
    "fields-101",
    "body-over",
    "close-over",
    "chunk-body-over",
    "wire-exact",
    "wire-over",
    "nested-only",
    "wrong-number",
    "duplicate",
    "escaped-duplicate",
    "malformed-json",
    "invalid-utf8",
}


def inventory():
    result = {
        "pr8.bin": (PR8, MERGED),
        "pr14.bin": (PR14, CLOSED),
        "missing.bin": (MISSING, NOT_FOUND),
        "synthetic-pr14-chunked.bin": (PR14, CLOSED),
        "synthetic-pr14-wrong-body.bin": (PR14, UNAVAILABLE),
        "synthetic-pr8-contradiction.bin": (PR8, (0, b"c01")),
    }
    for group, answer in (
        (GOOD8, MERGED),
        (LIMITS, LIMITED),
        (MISSING_CASES, NOT_FOUND),
        (BAD, UNAVAILABLE),
    ):
        for case in group:
            name = f"synthetic-pr8-{case}.bin"
            if name in result:
                raise AssertionError(f"duplicate expectation {name}")
            result[name] = PR8, answer
    return result


def cases():
    records = inventory()
    actual = {path.name for path in FIXTURES.iterdir()}
    if actual != set(records):
        raise AssertionError(f"unexpected fixtures: {sorted(actual ^ set(records))}")

    for name, (line, answer) in sorted(records.items()):
        raw = (FIXTURES / name).read_bytes()
        yield name, line + raw, answer

    eight = (FIXTURES / "pr8.bin").read_bytes()
    fourteen = (FIXTURES / "pr14.bin").read_bytes()
    missing = (FIXTURES / "missing.bin").read_bytes()
    limited = (FIXTURES / "synthetic-pr8-403-zero.bin").read_bytes()

    yield "cross-eight", PR14 + eight, UNAVAILABLE
    yield "cross-fourteen", PR8 + fourteen, UNAVAILABLE
    yield "no-response", PR8, UNAVAILABLE
    yield "no-line", b"mikamika06/awesome-rattle/8", INVALID
    yield "empty", b"", INVALID
    yield "status-like-line", eight, INVALID
    yield "garbage-prefix", b"X" + PR8 + eight, MERGED

    # Repository identity is deliberately not an inbound JSON claim.
    yield "same-number-different-origin", b"x/y/8\n" + eight, MERGED

    for index, bad in enumerate(
        (
            b"\n",
            b"/repo/8\n",
            b"owner//8\n",
            b"owner/./8\n",
            b"owner/../8\n",
            b"owner/repo/0\n",
            b"owner/repo/08\n",
            b"owner/repo/2147483648\n",
            b"owner/repo/8\r\n",
            b"owner/repo/8/extra\n",
            b"owner/repo/+8\n",
            b"owner/repo/8 \n",
            b"owner/repo/\xff\n",
            b"x" * 40 + b"/repo/8\n",
            b"owner/" + b"x" * 101 + b"/8\n",
        )
    ):
        for label, raw in (
            ("ok", eight),
            ("missing", missing),
            ("limited", limited),
            ("malformed", b"\xff"),
            ("oversized", b"x" * (WIRE + 1)),
        ):
            yield f"invalid-{index}-{label}", bad + raw, INVALID

    # The response parser must consume exactly a complete response.
    for label, raw in (("eight", eight), ("fourteen", fourteen)):
        prefix = PR8 if label == "eight" else PR14
        boundary = raw.index(b"\r\n\r\n") + 4
        for length in (0, 1, 12, boundary - 1, boundary, len(raw) - 1):
            yield f"cut-{label}-{length}", prefix + raw[:length], UNAVAILABLE

    # Ordinary statuses require independent framing even for empty bodies.
    yield "plain-404", PR8 + b"HTTP/1.1 404 Missing\r\n\r\n", UNAVAILABLE
    yield "plain-429", PR8 + b"HTTP/1.1 429 Limited\r\n\r\n", UNAVAILABLE
    yield "empty-404", PR8 + b"HTTP/1.1 404 Missing\r\nContent-Length: 0\r\n\r\n", NOT_FOUND
    yield "empty-429", PR8 + b"HTTP/1.1 429 Limited\r\nContent-Length: 0\r\n\r\n", LIMITED
    yield "bare-exhausted-403", PR8 + (
        b"HTTP/1.1 403 Forbidden\r\nX-RateLimit-Remaining: 0\r\n\r\n"
    ), UNAVAILABLE

    document = b'{"number":8,"state":"open","merged":false,"merged_at":null}'
    if len(document) != 59:
        raise AssertionError("framing witness drift")
    yield "witness-close", PR8 + b"HTTP/1.1 200 OK\r\n\r\n" + document, UNAVAILABLE
    yield "witness-fixed", PR8 + (
        b"HTTP/1.1 200 OK\r\nContent-Length: 59\r\n\r\n" + document
    ), (0, b"o00")


def invoke(case):
    label, frame, wanted = case
    model = expected(frame)
    if model != wanted:
        raise AssertionError(f"{label}: model {model!r} != control {wanted!r}")

    run = subprocess.run(
        [str(EXE)],
        input=frame,
        capture_output=True,
        timeout=60,
        check=False,
    )
    observed = run.returncode, run.stdout

    if observed != wanted or run.stderr:
        raise AssertionError(
            f"{label}: observed {observed!r}, wanted {wanted!r}, "
            f"stderr={run.stderr[:200]!r}"
        )
    return label, observed


class ExchangeTests(unittest.TestCase):
    def test_corpus(self):
        self.assertTrue(EXE.is_file(), f"missing executable: {EXE}")

        data = list(cases())
        self.assertEqual(len({label for label, _, _ in data}), len(data))

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(invoke, data))

        self.assertEqual(len(results), len(data))
        self.assertEqual({answer[0] for _, answer in results}, {0, 2, 3, 4, 5})

        for label, (status, output) in results:
            with self.subTest(case=label):
                if status == 0:
                    self.assertRegex(output, rb"\A[oc][01][01]\Z")
                else:
                    self.assertEqual(output, b"")

    def test_original_captures(self):
        for name, size, status, length in (
            ("pr8.bin", 20161, 200, 18813),
            ("pr14.bin", 18035, 200, 16687),
            ("missing.bin", 1275, 404, 120),
        ):
            raw = (FIXTURES / name).read_bytes()
            code, fields, body = http(raw)
            self.assertEqual((len(raw), code, len(body)), (size, status, length))
            self.assertIn((b"connection", b"close"), fields)

    def test_independent_framing(self):
        for code in (200, 403, 404, 429, 500):
            prefix = f"HTTP/1.1 {code} Synthetic\r\n".encode()
            for body in (b"", b"{}"):
                with self.subTest(code=code, body=body):
                    with self.assertRaises(ValueError):
                        http(prefix + b"\r\n" + body)
                    fixed = prefix + f"Content-Length: {len(body)}\r\n\r\n".encode()
                    self.assertEqual(http(fixed + body)[2], body)

        for code in (204, 304):
            bare = f"HTTP/1.1 {code} Empty\r\n\r\n".encode()
            self.assertEqual(http(bare)[2], b"")
            with self.assertRaises(ValueError):
                http(bare + b"x")

    def test_head_and_body_boundaries(self):
        def read(name):
            return (FIXTURES / f"synthetic-pr8-{name}.bin").read_bytes()

        self.assertEqual(len(read("head-exact")), HEAD)
        self.assertEqual(len(read("head-over")), HEAD + 1)
        self.assertEqual(len(read("wire-exact")), WIRE)
        self.assertEqual(len(read("wire-over")), WIRE + 1)
        self.assertEqual(len(http(read("body-exact"))[2]), BODY)
        self.assertEqual(len(http(read("chunk-body-exact"))[2]), BODY)

        for name in ("body-over", "chunk-body-over", "close", "close-over"):
            with self.assertRaises(ValueError):
                http(read(name))


if __name__ == "__main__":
    unittest.main()
