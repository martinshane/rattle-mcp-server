# SPDX-License-Identifier: Apache-2.0
"""Retirement of snapshot mode and interruption of a running child."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server
from test_wire import READY, exchange, frame

ARGS = {"owner": "mikamika06", "repo": "awesome-rattle", "number": 8}


class LiveAdapter(unittest.TestCase):
    def test_obsolete_mode_is_refused(self):
        run = subprocess.run(
            [sys.executable, "-BEs", str(server.ROOT / "server.py"), "--six-field"],
            input=READY,
            capture_output=True,
            timeout=5,
            check=False,
        )
        self.assertEqual((run.returncode, run.stdout), (2, b""))

    def test_no_snapshot_lookup(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch.object(server, "ROOT", Path(td)),
            patch.object(server, "child") as child,
        ):
            (Path(td) / "awesome-8.json").write_bytes(b'{"number":8}')
            self.assertEqual(
                server.call({"snapshot": "awesome-8"}),
                server.text("invalid_arguments", True),
            )
            child.assert_not_called()

    def test_timeout_discards_partial_packet_and_recovers(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch.object(server, "ROOT", Path(td)),
            patch.object(server, "LIVE_TIMEOUT", 2),
            patch.object(server, "render") as render,
        ):
            root = Path(td)
            child = root / "pr-live"
            child.write_text(
                f"#!{sys.executable}\n"
                "import pathlib,sys,time\n"
                "sys.stdin.buffer.read()\n"
                "pathlib.Path(__file__).with_name('started').touch()\n"
                "sys.stdout.buffer.write(b'c11')\n"
                "sys.stdout.buffer.flush()\n"
                "time.sleep(10)\n"
                "pathlib.Path(__file__).with_name('finished').touch()\n"
            )
            child.chmod(0o700)

            got = exchange(
                READY
                + frame(1, "tools/call", name="pr_status", arguments=ARGS)
                + frame(2, "ping")
            )

            self.assertEqual(got[1]["result"], server.text("unavailable", True))
            self.assertEqual(got[2]["result"], {})
            self.assertTrue((root / "started").exists())
            self.assertFalse((root / "finished").exists())
            self.assertNotIn("c11", json.dumps(got))
            render.assert_not_called()
