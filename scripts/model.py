"""Independent, finite Python comparison. Neither a proof nor native execution."""

from itertools import product


def reference_cases():
    rows = {b"o00": 1, b"c00": 2, b"c11": 3}
    incorrect = collapsed = missing_stamp = checked = 0
    for state, merged, stamp in product(range(256), repeat=3):
        expected = rows.get(bytes((state, merged, stamp)), 0)
        result = 0
        if merged == stamp == 48:
            result = 1 if state == 111 else 2 if state == 99 else 0
        elif merged == stamp == 49 and state == 99:
            result = 3
        incorrect += result != expected
        collapsed += (3 if result == 2 else result) != expected
        missing_stamp += (3 if state == 99 and merged == 49 else result) != expected
        checked += 1
    return checked, incorrect, collapsed, missing_stamp


if __name__ == "__main__":
    result = reference_cases()
    print("triples, mismatches, collapse-closed mismatches, missing-stamp mismatches:", result)
    if result != (256**3, 0, 1, 255):
        raise SystemExit(1)
