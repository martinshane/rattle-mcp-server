"""Trusted, bounded JSON decoder and projection. No network access."""

import datetime as dt
import json
import math
import re

CAP = 65536


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate")
    return obj


def _check(value, depth=0):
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


def decode(raw: bytes):
    if not 0 < len(raw) <= CAP:
        raise ValueError("size")
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
        _check(obj)
        return obj
    except (ValueError, RecursionError):
        raise ValueError("document") from None


def normalize(raw: bytes, number: int) -> bytes:
    return project(decode(raw), number)


def project(pr, number: int) -> bytes:
    """Project a previously validated JSON object without re-encoding ignored fields."""
    if not isinstance(pr, dict) or type(pr.get("number")) is not int or pr["number"] != number:
        raise ValueError("number")
    if (
        pr.get("state") not in ("open", "closed")
        or type(pr.get("merged")) is not bool
        or "merged_at" not in pr
    ):
        raise ValueError("status")
    at = pr["merged_at"]
    if at is not None:
        if not isinstance(at, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", at
        ):
            raise ValueError("time")
        # Never normalize 24:00:00 to a different date, even if the parser can.
        if at[11:13] >= "24":
            raise ValueError("time")
        dt.datetime.fromisoformat(at)
    state = b"c" if pr["state"] == "closed" else b"o"
    return state + (b"1" if pr["merged"] else b"0") + (b"0" if at is None else b"1")
