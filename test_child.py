"""Adapter contract: no fallbacks, partial output or tool-generated fields."""

import json
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server
from test_wire import READY, exchange, frame


class CheckedResult(unittest.TestCase):
    def test_only_canonical_results(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(server, "ROOT", Path(folder)):
            root = Path(folder)
            (root / "snapshots.json").write_bytes(Path("snapshots.json").read_bytes())
            exe = root / "pr-render"
            ok = b'{"content":[{"type":"text","text":"merged"}],"isError":false}'
            # A test double in a private directory, never the staged proof artifact.
            for payload, status, noise in [
                (ok, 0, b""),
                (ok, 1, b""),
                (ok, 2, b""),
                (ok, 0, b"noise"),
                (ok + b"\n", 0, b""),
                (b"\x03", 0, b""),
                (b"", 0, b""),
                (b"", 2, b""),
                (ok[:-1] + b',"extra":"NO_ECHO"}', 0, b""),
            ]:
                with self.subTest(status=status, payload=payload, noise=noise):
                    exe.write_text(
                        "#!/usr/bin/python3\nimport sys\n"
                        'if sys.stdin.buffer.read() != b"c11": sys.exit(3)\n'
                        f"sys.stdout.buffer.write({payload!r})\n"
                        f"sys.stderr.buffer.write({noise!r})\n"
                        f"sys.exit({status})\n"
                    )
                    exe.chmod(stat.S_IRWXU)
                    got = exchange(
                        READY
                        + frame(
                            "ok", "tools/call", name="pr_status", arguments={"snapshot": "awesome-8"}
                        )
                    )[-1]
                    self.assertEqual(got["id"], "ok")
                    if (payload, status, noise) == (ok, 0, b""):
                        self.assertEqual(got.get("result"), json.loads(ok))
                    elif (payload, status, noise) == (b"", 2, b""):
                        self.assertEqual(got.get("result"), server.text("unavailable", True))
                    else:
                        self.assertEqual(got.get("error", {}).get("code"), -32603)
                    self.assertNotIn("NO_ECHO", json.dumps(got))
