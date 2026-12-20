"""Strict RPC decoding and independent bounded PR document projection."""

import datetime as dt
import json
import math
import re

# Preserve the existing RPC and legacy snapshot boundary.
CAP = 65536

DOCUMENT_CAP = 1048576
DOCUMENT_DEPTH = 128
RELEVANT = frozenset(("number", "state", "merged", "merged_at"))
UTC = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z"
)


class _Pairs(list):
    """JSON objects retain all decoded names until document validation."""


class _Spelling:
    """A JSON number that cannot be an admitted ticket."""

    __slots__ = ()


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate")
    return obj


def _constant(_text):
    raise ValueError("non-JSON constant")


def _integer(text):
    # Avoid Python's integer conversion limit for irrelevant numbers.
    if len(text) > 10 or text.startswith("-"):
        return _Spelling()
    return int(text)


def _check(value, depth=0):
    """Original strict RPC and snapshot policy."""
    if depth > 32:
        raise ValueError("depth")
    if isinstance(value, str):
        value.encode("utf-8", errors="strict")
    elif isinstance(value, dict):
        for key, item in value.items():
            key.encode("utf-8", errors="strict")
            _check(item, depth + 1)
    elif isinstance(value, list):
        for item in value:
            _check(item, depth + 1)
    elif isinstance(value, float) and not math.isfinite(value):
        raise ValueError("number")


def _document_value(value, depth=0):
    # Count containers, rather than rejecting a scalar leaf at depth 128.
    if isinstance(value, str):
        value.encode("utf-8", errors="strict")
        return value

    if isinstance(value, _Pairs):
        if depth >= DOCUMENT_DEPTH:
            raise ValueError("depth")
        obj = {}
        for key, child in value:
            key.encode("utf-8", errors="strict")
            item = _document_value(child, depth + 1)
            if depth == 0 and key in RELEVANT and key in obj:
                raise ValueError("duplicate relevant root name")
            obj[key] = item
        return obj

    if isinstance(value, list):
        if depth >= DOCUMENT_DEPTH:
            raise ValueError("depth")
        return [_document_value(child, depth + 1) for child in value]

    return value


def decode(raw: bytes, *, document=False):
    """Decode a strict RPC value or an explicitly selected PR document."""
    limit = DOCUMENT_CAP if document else CAP
    if not 0 < len(raw) <= limit:
        raise ValueError("size")
    try:
        text = raw.decode("utf-8", errors="strict")
        if document:
            value = json.loads(
                text,
                object_pairs_hook=_Pairs,
                parse_int=_integer,
                parse_float=lambda _text: _Spelling(),
                parse_constant=_constant,
            )
            return _document_value(value)

        value = json.loads(
            text,
            object_pairs_hook=_unique,
            parse_constant=_constant,
        )
        _check(value)
        return value
    except (ValueError, RecursionError):
        raise ValueError("document") from None


def normalize(raw: bytes, number: int) -> bytes:
    return project(decode(raw, document=True), number)


def project(pr, number: int) -> bytes:
    """Project already decoded data. Duplicate checks belong to decode."""
    if type(number) is not int or not 1 <= number <= 2147483647:
        raise ValueError("ticket")

    if (
        not isinstance(pr, dict)
        or type(pr.get("number")) is not int
        or pr["number"] != number
    ):
        raise ValueError("number")

    if (
        pr.get("state") not in ("open", "closed")
        or type(pr.get("merged")) is not bool
        or "merged_at" not in pr
    ):
        raise ValueError("status")

    at = pr["merged_at"]
    if at is not None:
        if not isinstance(at, str) or UTC.fullmatch(at) is None:
            raise ValueError("time")
        dt.datetime(
            int(at[0:4]),
            int(at[5:7]),
            int(at[8:10]),
            int(at[11:13]),
            int(at[14:16]),
            int(at[17:19]),
        )

    state = b"c" if pr["state"] == "closed" else b"o"
    return state + (b"1" if pr["merged"] else b"0") + (
        b"0" if at is None else b"1"
    )
