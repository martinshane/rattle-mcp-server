# SPDX-License-Identifier: Apache-2.0
"""Only validated ASCII planner lines may reach a fixed executable."""

import os
import subprocess
import unittest
from unittest.mock import call, patch

import server

ARGS = {"owner": "Owner-1", "repo": "repo._-2", "number": 14}


class Isolation(unittest.TestCase):
    def test_environment_and_paths(self):
        result = b'{"content":[{"type":"text","text":"open"}],"isError":false}'

        with (
            patch.dict(os.environ, {"GITHUB_TOKEN": "NO_ECHO"}),
            patch.object(server.subprocess, "run") as run,
        ):
            run.side_effect = [
                subprocess.CompletedProcess([], 0, b"o00", b""),
                subprocess.CompletedProcess([], 0, result, b""),
            ]
            self.assertEqual(server.call(ARGS), server.text("open"))

            self.assertEqual(
                run.call_args_list,
                [
                    call(
                        [str(server.ROOT / "pr-live")],
                        input=b"Owner-1/repo._-2/14\n",
                        capture_output=True,
                        timeout=25,
                        env={},
                        check=False,
                    ),
                    call(
                        [str(server.ROOT / "pr-render")],
                        input=b"o00",
                        capture_output=True,
                        timeout=4,
                        env={},
                        check=False,
                    ),
                ],
            )

    def test_boundaries(self):
        for owner, repo, number in (
            ("a", "b", 1),
            ("-", "_", 2147483647),
            ("Z" * 39, "a" * 100, 2147483647),
            ("abc", ".repo", 100),
            ("abc", "...", 8),
        ):
            args = {"owner": owner, "repo": repo, "number": number}
            self.assertEqual(
                server.planner_line(args),
                f"{owner}/{repo}/{number}\n".encode("ascii"),
            )

    def test_invalid_never_spawns(self):
        bad = [
            {},
            None,
            {"snapshot": "awesome-8"},
            {**ARGS, "url": "https://NO_ECHO"},
            {**ARGS, "token": "NO_ECHO"},
            {**ARGS, "method": "POST"},
        ]

        for value in (
            "", "a/b", "a.b", "A_B", "x\n", "x\r", "x " ,
            "ü", "a" * 40, True, None, 4, [],
        ):
            bad.append({**ARGS, "owner": value})

        for value in (
            "", ".", "..", "/", "x/y", "x\n", "a b", "x%20",
            "é", "a" * 101, True, None, [], 3,
        ):
            bad.append({**ARGS, "repo": value})

        for value in (
            True, False, 0, -1, 2147483648, "8", "01", 1.0, None, [], {},
        ):
            bad.append({**ARGS, "number": value})

        with patch.object(server, "child") as child:
            for args in bad:
                with self.subTest(args=args):
                    self.assertEqual(
                        server.call(args),
                        server.text("invalid_arguments", True),
                    )
            child.assert_not_called()

    def test_invalid_does_not_consume_network_budget(self):
        rate = server.Rate()
        for _ in range(100):
            self.assertEqual(
                server.call({"number": 0}, rate=rate),
                server.text("invalid_arguments", True),
            )
        self.assertEqual(len(rate.hour), 0)
