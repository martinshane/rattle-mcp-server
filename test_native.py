"""Black-box contract for the checked Linux executable. Run inside the toolchain container."""

import itertools
import subprocess
import unittest
from pathlib import Path

EXE = Path("bazel-bin/check/check")
EXPECTED = {b"o00": b"\x01", b"c00": b"\x02", b"c11": b"\x03"}


class Native(unittest.TestCase):
    def test_exact_triples_and_invalid_input(self):
        self.assertTrue(EXE.is_file(), "missing checked Rattle executable")
        cases = [bytes(t) for t in itertools.product(b"oc?", b"01?", b"01?")]
        cases += [b"", b"c", b"c1", b"c11\n", b"c00\x00", b"o00extra", b"\xff00"]
        for payload in cases:
            with self.subTest(payload=payload):
                r = subprocess.run(
                    [str(EXE)], input=payload, capture_output=True, timeout=5, check=False
                )
                self.assertEqual(
                    (r.returncode, r.stdout, r.stderr),
                    (0 if payload in EXPECTED else 2, EXPECTED.get(payload, b""), b""),
                )
        print("native cases:", len(cases), "valid:", len(EXPECTED))


if __name__ == "__main__":
    unittest.main()
