# SPDX-License-Identifier: Apache-2.0
"""Exact child process boundary and stable tool errors."""

import json
import subprocess
import unittest
from unittest.mock import patch

import server

ARGS = {"owner": "mikamika06", "repo": "awesome-rattle", "number": 8}
LINE = b"mikamika06/awesome-rattle/8\n"


def process(status=0, stdout=b"", stderr=b""):
    return subprocess.CompletedProcess([], status, stdout, stderr)


def rendered(label):
    return json.dumps(server.text(label), separators=(",", ":")).encode("ascii")


class CheckedResult(unittest.TestCase):
    def test_exact_chain(self):
        for packet, label in (
            (b"o00", "open"),
            (b"c00", "closed_unmerged"),
            (b"c11", "merged"),
        ):
            with self.subTest(packet=packet), patch.object(server, "child") as child:
                child.side_effect = [process(0, packet), process(0, rendered(label))]
                self.assertEqual(server.call(ARGS), server.text(label))
                self.assertEqual(child.call_count, 2)
                self.assertEqual(
                    child.call_args_list[0].args,
                    ("pr-live", LINE, server.LIVE_TIMEOUT),
                )
                self.assertEqual(
                    child.call_args_list[1].args,
                    ("pr-render", packet, server.RENDER_TIMEOUT),
                )

    def test_nonzero_discards_stdout(self):
        for status, label in (
            (1, "unavailable"),
            (2, "invalid_arguments"),
            (3, "not_found"),
            (4, "rate_limited"),
            (5, "unavailable"),
            (6, "unavailable"),
            (-9, "unavailable"),
        ):
            for payload in (b"", b"c11", b"c1", b"NO_ECHO"):
                with (
                    self.subTest(status=status, payload=payload),
                    patch.object(
                        server,
                        "child",
                        return_value=process(status, payload, b"NO_ECHO"),
                    ) as child,
                ):
                    self.assertEqual(server.call(ARGS), server.text(label, True))
                    child.assert_called_once()

    def test_invalid_success_packet(self):
        for packet, noise in (
            (b"", b""),
            (b"c1", b""),
            (b"c11\n", b""),
            (b"x11", b""),
            (b"c21", b""),
            (b"o0x", b""),
            (b"c11", b"NO_ECHO"),
            (b"\x03", b""),
        ):
            with (
                self.subTest(packet=packet, noise=noise),
                patch.object(
                    server, "child", return_value=process(0, packet, noise)
                ) as child,
            ):
                self.assertEqual(server.call(ARGS), server.text("unavailable", True))
                child.assert_called_once()

    def test_contradictions_reach_renderer(self):
        for packet in (b"o01", b"o10", b"o11", b"c01", b"c10"):
            with self.subTest(packet=packet), patch.object(server, "child") as child:
                child.side_effect = [process(0, packet), process(2)]
                self.assertEqual(server.call(ARGS), server.text("unavailable", True))
                self.assertEqual(child.call_args_list[-1].args[1], packet)

    def test_allowlist(self):
        good = rendered("merged")
        for answer in (
            process(1, good),
            process(2, good),
            process(0, good + b"\n"),
            process(0, good, b"NO_ECHO"),
            process(0, good[:-1] + b',"extra":"NO_ECHO"}'),
            process(0, b"c11"),
            process(0, b""),
            process(0, b"\xff"),
        ):
            with self.subTest(answer=answer), patch.object(server, "child") as child:
                child.side_effect = [process(0, b"c11"), answer]
                self.assertEqual(server.call(ARGS), server.text("unavailable", True))

    def test_no_fallback(self):
        for failure in (
            FileNotFoundError("NO_ECHO"),
            PermissionError("NO_ECHO"),
            subprocess.TimeoutExpired("pr-live", 25, output=b"c11"),
        ):
            for stage in ("live", "renderer"):
                with (
                    self.subTest(failure=failure, stage=stage),
                    patch.object(server, "child") as child,
                ):
                    child.side_effect = (
                        [failure] if stage == "live" else [process(0, b"c11"), failure]
                    )
                    result = server.call(ARGS)
                    self.assertEqual(result, server.text("unavailable", True))
                    self.assertNotIn("NO_ECHO", json.dumps(result))
