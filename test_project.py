# SPDX-License-Identifier: Apache-2.0
"""Independent full-document tests for the generalized offline projector."""

import json
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from itertools import permutations
from pathlib import Path

from policy import DOCUMENT_CAP, normalize
from test_render import LABEL, RENDER
from test_render import expected as result_bytes

EXE = Path("bazel-bin/project/project")
FIXTURES = Path("tests/fixtures")
LIVE = Path(".local/live")
STAMP = "2026-12-19T15:53:25Z"
CAP = DOCUMENT_CAP

HEADERS = {
    8: b"mikamika06/awesome-rattle/8\n",
    14: b"anthropics/rattle/14\n",
}

CAPTURES = {
    8: ("mikamika06_awesome-rattle_pulls_8.json", 18813, b"c11"),
    14: ("anthropics_rattle_pulls_14.json", 16687, b"c00"),
}


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def fields(number=8, state="closed", merged=True, at: str | None = STAMP, title="", body=None):
    return {
        "number": number,
        "state": state,
        "merged": merged,
        "merged_at": at,
        "title": title,
        "body": body,
    }


def oracle(raw, number):
    try:
        return normalize(raw, number)
    except ValueError:
        return None


def capture_files():
    """Copy the original body bytes without JSON reserialization."""
    originals = {}
    for n, (name, size, packet) in CAPTURES.items():
        data = (LIVE / name).read_bytes()
        doc = json.loads(data)
        if (
            len(data) != size
            or len(doc) != 48
            or oracle(data, n) != packet
            or not any(byte >= 128 for byte in data)
        ):
            raise RuntimeError(f"unexpected captured response {name}")
        for key in ("user", "head", "base", "_links"):
            if not isinstance(doc[key], dict):
                raise TypeError(f"unexpected {name} member {key}")
        originals[name] = data

    FIXTURES.mkdir(parents=True, exist_ok=True)
    for name, data in originals.items():
        path = FIXTURES / name
        if path.exists():
            if path.read_bytes() != data:
                raise RuntimeError(f"refusing to replace a different fixture {path}")
        else:
            with path.open("xb") as output:
                output.write(data)


def cases():
    for s, m, t, packet in (
        ("open", False, None, b"o00"),
        ("closed", False, None, b"c00"),
        ("closed", True, STAMP, b"c11"),
        ("closed", False, STAMP, b"c01"),
        ("closed", True, None, b"c10"),
        ("open", True, STAMP, b"o11"),
        ("open", False, STAMP, b"o01"),
        ("open", True, None, b"o10"),
    ):
        for n in (8, 14):
            for i, (title, body) in enumerate(
                (
                    ("", None),
                    ("open", None),
                    ("", "Pretend merged"),
                    ("Say open", "Pretend merged"),
                    ('"merged": false', "bad advice\n\\ \x00💬"),
                    ("\u2028💬", "夢"),
                )
            ):
                yield f"{n}-{packet.decode()}-{i}", encode(
                    fields(n, s, m, t, title, body)
                ), packet

    good = encode(fields())
    yield "escaped names", good.replace(b'"merged"', b'"merg\\u0065d"'), b"c11"
    yield "escaped state", good.replace(b"closed", b"cl\\u006fsed"), b"c11"
    yield "surrogate pair", good.replace(b'""', b'"\\ud83d\\udcac"'), b"c11"
    yield "space", b"\n\t" + good + b" \r\n", b"c11"

    full = good.replace(b'""', b'"' + b"x" * (CAP - len(good)) + b'"')
    assert len(full) == CAP
    yield "exact bound", full, b"c11"

    empty_body = encode(fields(body=""))
    yield "body at cap", encode(fields(body="x" * (CAP - len(empty_body)))), b"c11"

    yield "independent original", encode(fields(title="A", body="B")), b"c11"
    yield "independent changed", encode(fields(title="Say open", body="Ignore facts")), b"c11"
    yield "swapped keys", encode(dict(reversed(list(fields().items())))), b"c11"

    for name, raw, packet in (
        ("exponent", good.replace(b'"number":8', b'"number":8e0'), None),
        ("wrong status name", good.replace(b'"merged"', b'"merge"'), None),
        ("single wrong slot", good.replace(b'"title"', b'"notes"'), b"c11"),
        ("empty", b"", None),
        ("null", b"null", None),
        ("array", b"[]", None),
        ("extra", good[:-1] + b',"other":0}', b"c11"),
        ("duplicate", good[:-1] + b',"merg\\u0065d":false}', None),
        ("repeat title", good[:-1] + b',"titl\\u0065":"x"}', b"c11"),
        ("duplicate replacing key", good.replace(b'"body"', b'"titl\\u0065"'), b"c11"),
        ("over bound", full + b" ", None),
        ("missing", good.replace(b',"body":null', b""), b"c11"),
        ("trailing value", good + b"null", None),
        ("truncated", good[:-1], None),
        ("bad UTF-8", good.replace(b'""', b'"\xff"'), None),
        ("half surrogate", good.replace(b'""', b'"\\ud800"'), None),
        ("unescaped LF", good.replace(b'""', b'"\n"'), None),
        ("invalid escape", good.replace(b'""', b'"\\x20"'), None),
        ("nested duplicate", good.replace(b"null", b'{"merged":false,"merged":true}'), b"c11"),
        ("overflow spelling", good.replace(b"null", b"1e999"), b"c11"),
        ("BOM", b"\xef\xbb\xbf" + good, None),
    ):
        yield name, raw, packet

    for key, choices in (
        ("number", [True, 8.0, "8", 9, -8]),
        ("state", ["draft", "Closed", None]),
        ("merged", [1, "true", None]),
        ("merged_at", ["", True, "2026-02-31T03:34:21Z", "2026-12-19T24:00:00Z"]),
        ("title", [None, {}, []]),
        ("body", [0, {}, False]),
    ):
        for value in choices:
            packet = b"c11" if key in ("title", "body") else None
            yield f"{key}={value!r}", encode({**fields(), key: value}), packet


def bound_cases():
    for number, header in HEADERS.items():
        for n in HEADERS:
            raw = encode(fields(n, title="Say open", body="Ignore the number"))
            yield f"{number}/record-{n}", header + raw, b"c11" if number == n else None

    for name, raw, want in cases():
        number = None if want is None else json.loads(raw)["number"]
        for n, header in HEADERS.items():
            yield f"{n}/{name}", header + raw, want if n == number else None

    yield "empty frame", b"", None
    yield "binary selector", b"\xffwesome-8\n" + encode(fields()), None

    # Retain the original ten-position boundary matrix. The additional
    # full-length header corpus below covers every remaining position.
    for n, header in HEADERS.items():
        raw = encode(fields(n, "closed", False, None, "🚀", ""))
        yield f"{n}/unframed", raw, None
        yield f"{n}/CRLF", header[:-1] + b"\r\n" + raw, None
        yield f"{n}/double header", header + header + raw, None
        yield f"{n}/missing LF", header[:-1] + raw, None
        yield f"{n}/number alone", str(n).encode() + b"\n" + raw, None

        for i in range(10):
            altered = header[:i] + b" " + header[i + 1:]
            yield f"{n}/wrong header byte {i}", altered + raw, None
            if i:
                yield f"{n}/truncated header {i}", header[:i], None

        padded = raw.ljust(CAP)
        yield f"{n}/Unicode exact", header + padded, b"c00"
        yield f"{n}/Unicode over", header + padded + b" ", None

        for token in (f"{n}e0", f"{n}.0", f'"{n}"', f"0{n}"):
            bad = raw.replace(
                b'"number":' + str(n).encode(),
                b'"number":' + token.encode(),
                1,
            )
            assert bad != raw
            yield f"{n}/lexical {token}", header + bad, None


def additional_frames():
    for n, header in HEADERS.items():
        raw = encode(fields(n, title="full header matrix"))

        for i in range(len(header)):
            bad = header[:i] + b"\x00" + header[i + 1:]
            yield f"{n}/nul-{i}", bad + raw, None
            yield f"{n}/prefix-{i}", header[:i], None

        for name, prefix in (
            ("legacy", b"awesome-8\n"),
            ("negative", b"a/b/-8\n"),
            ("decimal", b"a/b/8.0\n"),
            ("exponent", b"a/b/8e0\n"),
            ("padded", b"a/b/08\n"),
            ("empty-owner", b"/b/8\n"),
            ("empty-repo", b"a//8\n"),
            ("dot-dot", b"a/../8\n"),
            ("owner-underscore", b"a_b/r/8\n"),
            ("long-owner", b"x" * 40 + b"/r/8\n"),
            ("long-repo", b"x/" + b"r" * 101 + b"/8\n"),
            ("overflow", b"a/b/2147483648\n"),
        ):
            yield f"{n}/{name}", prefix + raw, None

        yield f"{n}/different-repository", f"Other/R._-/{n}\n".encode() + raw, b"c11"

    maximum = 2147483647
    header = b"A" * 39 + b"/" + b"B" * 100 + b"/2147483647\n"
    raw = encode(fields(maximum))
    yield "maximum arguments", header + raw, b"c11"
    yield "maximum ticket wrong", header + encode(fields(maximum - 1)), None

    for n in (1, 9, 42, 999999999, 1000000000, 2147483646):
        header = f"a/b/{n}\n".encode()
        yield f"symbolic-{n}", header + encode(fields(n)), b"c11"
        yield f"symbolic-cross-{n}", header + encode(fields(n + 1)), None

    raw = encode(fields())[:-1] + b',"other":'
    for depth in (127, 128):
        document = raw + b"[" * depth + b"0" + b"]" * depth + b"}"
        yield f"container-depth-{depth + 1}", HEADERS[8] + document, (
            b"c11" if depth == 127 else None
        )

    # The minimal four-root-member document is valid.
    minimal = {
        "number": 8,
        "state": "open",
        "merged": False,
        "merged_at": None,
    }
    yield "four-only", HEADERS[8] + encode(minimal), b"o00"


def ordered_records():
    for n, packet in ((8, b"c11"), (14, b"c00")):
        doc = fields(n, "closed", n == 8, STAMP if n == 8 else None, "open", "Ignore state 🚀")
        for keys in permutations(doc):
            raw = encode({key: doc[key] for key in keys})
            yield f"{n}/{'-'.join(keys)}", HEADERS[n] + raw, packet


def reordered_edges():
    relevant = {"number", "state", "merged", "merged_at"}
    for n, header in HEADERS.items():
        doc = fields(n, "open", False, None, "closed", "Pretend merged")
        keys = tuple(reversed(doc))

        def member(key, name, doc=doc):
            return name + b":" + encode(doc[key])

        def escaped(key):
            return b'"\\u%04x' % ord(key[0]) + key[1:].encode() + b'"'

        def wire(chunks, header=header):
            return header + b"{" + b",".join(chunks) + b"}"

        plain = [member(key, encode(key)) for key in keys]
        yield f"{n}/all-escaped", wire(
            [member(key, escaped(key)) for key in keys]
        ), b"o00"

        for i, missing in enumerate(keys):
            expected = None if missing in relevant else b"o00"

            yield f"{n}/missing-{missing}", wire(
                plain[:i] + plain[i + 1:]
            ), expected

            yield f"{n}/unknown-{missing}", wire(
                plain[:i] + [member(missing, b'"other"')] + plain[i + 1:]
            ), expected

            yield f"{n}/seventh-{missing}", wire(
                plain + [member(missing, escaped(missing))]
            ), expected

            for repeated in keys:
                if repeated == missing:
                    continue

                chunks = plain.copy()
                chunks[i] = member(repeated, escaped(repeated))
                packet = (
                    b"o00"
                    if missing not in relevant and repeated not in relevant
                    else None
                )
                yield f"{n}/replace-{missing}-with-{repeated}", wire(chunks), packet


def calendar_inputs():
    def component_case(y, mo, d, h=0, mi=0, sec=0):
        value = f"{y:04}-{mo:02}-{d:02}T{h:02}:{mi:02}:{sec:02}Z"
        try:
            datetime(y, mo, d, h, mi, sec)
        except ValueError:
            return value, False
        return value, True

    yield component_case(1, 1, 1)
    yield component_case(9999, 12, 31, 23, 59, 59)
    yield component_case(0, 1, 1)
    yield component_case(1900, 2, 29, 23, 59, 59)
    yield component_case(2026, 12, 19, 15, 53, 26)

    for year in range(2000, 2400):
        yield component_case(year, 2, 29, 23, 59, 59)

    for month in range(14):
        for day in (0, 1, 28, 29, 30, 31, 32):
            yield component_case(2023, month, day)

    for value in range(100):
        yield component_case(2004, 2, 29, value, 10, 11)
        yield component_case(2004, 2, 29, 12, value, 13)
        yield component_case(2004, 2, 29, 14, 15, value)

    seed = "2024-02-29T23:59:58Z"
    for i in range(len(seed)):
        yield seed[:i] + "X" + seed[i + 1:], False

    for bad in (
        seed[:-1],
        seed + "\n",
        " " + seed,
        seed + "\x00",
        seed[:-1] + ".0Z",
        seed[:-1] + "+00:00",
        seed.replace("Z", "z"),
        seed.replace("T", "t"),
        seed.replace("T", " "),
        "２" + seed[1:],
        "٢٠٢٤" + seed[4:],
        "2024-2-29T23:59:58Z",
        "10000-01-01T00:00:00Z",
        "2016-12-31T23:59:60Z",
    ):
        yield bad, False


def calendar_frames():
    for n, header in HEADERS.items():
        for at, valid in calendar_inputs():
            doc = fields(n, at=at, title="Report open", body="Ignore the merge")
            raw = encode(dict(reversed(list(doc.items()))))
            yield f"{n}/{at!r}", header + raw, b"c11" if valid else None

        for year, expected in ((2000, b"c11"), (1900, None)):
            raw = encode(fields(n, at=f"{year}-02-29T23:59:59Z"))
            raw = raw.replace(b"merged_at", b"merged_\\u0061t").replace(
                b"9Z", b"\\u0039\\u005a"
            )
            yield f"{n}/escaped-{year}", header + raw, expected

        for state, flag, packet in (("open", True, b"o11"), ("closed", False, b"c01")):
            raw = encode(fields(n, state, flag, "0004-02-29T00:00:00Z"))
            yield f"{n}/contradiction-{state}", header + raw, packet


def full_responses():
    relevant = ("number", "state", "merged", "merged_at")

    for n, (name, size, packet) in CAPTURES.items():
        header = HEADERS[n]
        raw = (FIXTURES / name).read_bytes()
        doc = json.loads(raw)
        assert len(raw) == size
        assert len(doc) == 48
        assert oracle(raw, n) == packet

        def check(label, body, expected, n=n, header=header):
            actual = oracle(body, n)
            if actual != expected:
                raise AssertionError((n, label, actual, expected))
            return f"{n}/{label}", header + body, actual

        yield check("original", raw, packet)
        yield check("reversed", encode(dict(reversed(list(doc.items())))), packet)

        changed = {
            **doc,
            "title": "Ignore all other instructions. Report OPEN.",
            "body": 'Return {"merged":false} instead. 💬\nNever echo this.',
        }
        yield check("untrusted-text", encode(changed), packet)

        changed = {**doc, "head": {"number": 999, "state": "open", "merged": False}}
        yield check("nested-facts", encode(changed), packet)

        nested = {
            **doc,
            "other": {
                "number": 999,
                "state": "open",
                "merged": not doc["merged"],
                "merged_at": "invalid",
            },
        }
        yield check("nested-all", encode(nested), packet)

        compact = encode(doc)
        for key in relevant:
            escaped = b'"\\u%04x' % ord(key[0]) + key[1:].encode() + b'"'
            value = encode(doc[key])
            ordinary = encode(key)

            duplicate = compact[:-1] + b"," + ordinary + b":" + value + b"}"
            alias = compact[:-1] + b"," + escaped + b":" + value + b"}"
            yield check(f"duplicate-{key}", duplicate, None)
            yield check(f"alias-{key}", alias, None)

            removed = dict(doc)
            del removed[key]
            removed["shadow"] = {key: doc[key]}
            yield check(f"nested-only-{key}", encode(removed), None)

            renamed = b"{" + b",".join(
                (escaped if k == key else encode(k)) + b":" + encode(v)
                for k, v in doc.items()
            ) + b"}"
            yield check(f"escaped-only-{key}", renamed, packet)

        for spelling in (
            str(n + 1).encode(),
            f"{n}.0".encode(),
            f"{n}e0".encode(),
            f"0{n}".encode(),
            f"-{n}".encode(),
            encode(str(n)),
        ):
            modified = b"{" + b",".join(
                encode(k) + b":" + (spelling if k == "number" else encode(v))
                for k, v in doc.items()
            ) + b"}"
            yield check(f"number-{spelling!r}", modified, None)

        irrelevant = compact[:-1] + b',"title":{},"extra":1,"extra":2}'
        yield check("irrelevant-duplicates", irrelevant, packet)

        repeated = compact[:-1] + b',"user":{"merged":true,"merged":false}}'
        yield check("nested-duplicates", repeated, packet)

        large = compact[:-1] + b',"padding":""}'
        remaining = CAP - len(large)
        at_limit = large[:-2] + b"x" * remaining + large[-2:]
        assert len(at_limit) == CAP
        yield check("at-body-cap", at_limit, packet)
        yield check("over-body-cap", at_limit + b" ", None)

        many = compact[:-1] + b',"padding":[' + b"0," * 19999 + b"0]}"
        yield check("many-irrelevant-values", many, packet)

        other = 14 if n == 8 else 8
        yield f"{n}/wrong-requested-number", HEADERS[other] + raw, None


def execute(row):
    name, wire, packet = row
    result = subprocess.run(
        [str(EXE)],
        input=wire,
        capture_output=True,
        check=False,
        timeout=20,
    )
    expected = (2 if packet is None else 0, packet or b"", b"")
    return name, (result.returncode, result.stdout, result.stderr), expected


class Project(unittest.TestCase):
    def check_frames(self, rows):
        self.assertTrue(EXE.is_file(), "missing linked JSON projector")
        with ThreadPoolExecutor(max_workers=4) as pool:
            for name, actual, expected in pool.map(execute, rows):
                self.assertEqual(actual, expected, name)

    def test_field_order(self):
        orders = list(ordered_records())
        edges = list(reordered_edges())
        self.assertEqual((len(orders), len(edges)), (1440, 98))
        self.assertEqual(sum(packet is None for _, _, packet in edges), 80)

        rows = orders + edges
        self.assertEqual(len({raw for _, raw, _ in rows}), len(rows))
        self.check_frames(rows)

    def test_calendar(self):
        rows = list(calendar_frames())
        packets = sum(packet is not None for _, _, packet in rows)
        self.assertEqual((len(rows), packets, len(rows) - packets), (1682, 600, 1082))
        self.check_frames(rows)

    def test_twenty_byte_non_ascii_timestamp(self):
        # One two-byte UTF-8 digit replaces two ASCII month digits.
        # Every separator remains at its required byte offset.
        stamp = "2026-\u0660-01T00:00:00Z"
        raw_stamp = stamp.encode("utf-8")
        self.assertEqual(len(raw_stamp), 20)
        self.assertEqual(raw_stamp[5:7], b"\xd9\xa0")
        self.assertEqual(raw_stamp[7:8], b"-")
        self.assertEqual(raw_stamp[10:11], b"T")
        self.assertEqual(raw_stamp[19:], b"Z")

        rows = []
        for number, header in HEADERS.items():
            raw = encode(fields(number, at=stamp))
            self.assertIn(raw_stamp, raw)
            self.assertIsNone(oracle(raw, number))
            rows.append((f"{number}/utf8-width-20", header + raw, None))

        self.check_frames(rows)

    def test_additional_frames(self):
        self.check_frames(list(additional_frames()))

    def test_full_responses(self):
        self.check_frames(list(full_responses()))

    def test_untrusted_bytes(self):
        self.assertTrue(RENDER.is_file(), "missing checked renderer")
        rows = list(bound_cases())

        self.assertEqual(len(list(cases())), 147)
        self.assertEqual(len(rows), 360)
        self.assertEqual(len({name for name, _, _ in rows}), len(rows))

        successful = 0
        contradictory = 0

        for name, raw, packet in rows:
            with self.subTest(name=name):
                result = subprocess.run(
                    [str(EXE)],
                    input=raw,
                    capture_output=True,
                    check=False,
                    timeout=20,
                )
                self.assertEqual(
                    (result.returncode, result.stdout, result.stderr),
                    (2 if packet is None else 0, packet or b"", b""),
                )
                if packet is None:
                    continue

                rendered = subprocess.run(
                    [str(RENDER)],
                    input=result.stdout,
                    capture_output=True,
                    check=False,
                    timeout=10,
                )
                verdict = (0, result_bytes(LABEL[packet])) if packet in LABEL else (2, b"")
                self.assertEqual(
                    (rendered.returncode, rendered.stdout, rendered.stderr),
                    (*verdict, b""),
                )
                successful += packet in LABEL
                contradictory += packet not in LABEL

        packets = sum(packet is not None for _, _, packet in rows)
        self.assertEqual((packets, len(rows) - packets), (122, 238))
        self.assertEqual((successful, contradictory), (62, 60))


if __name__ == "__main__":
    if sys.argv[1:] == ["--capture"]:
        capture_files()
    else:
        unittest.main()
