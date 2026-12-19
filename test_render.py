"""Check the native tool-result bytes against independent JSON serialization."""

import itertools
import json
import subprocess
import unittest
from pathlib import Path

RENDER = Path("bazel-bin/render/render")
LABEL = {b"o00": "open", b"c00": "closed_unmerged", b"c11": "merged"}


def expected(name):
    result = {"content": [{"type": "text", "text": name}], "isError": False}
    return json.dumps(result, separators=(",", ":")).encode("ascii")


class Render(unittest.TestCase):
    def test_native_result_only(self):
        self.assertTrue(RENDER.is_file(), "missing checked tool-result renderer")
        packets = [bytes(row) for row in itertools.product(b"oc?", b"01?", b"01?")]
        packets += [b"", b"o", b"c0", b"c11\n", b"c00\xff", b"o00extra", b"\xff11"]
        for packet in packets:
            with self.subTest(input=packet):
                run = subprocess.run(
                    [str(RENDER)], input=packet, capture_output=True, timeout=5, check=False
                )
                target = (0, expected(LABEL[packet])) if packet in LABEL else (2, b"")
                self.assertEqual((run.returncode, run.stdout, run.stderr), (*target, b""))
        print("renderer cases:", len(packets), "valid:", len(LABEL))


if __name__ == "__main__":
    unittest.main()
