# SPDX-License-Identifier: Apache-2.0

import io
import json
import unittest
from unittest.mock import patch

import server


def frame(i, method, **params):
    req = {"jsonrpc": "2.0", "method": method, "params": params}
    if i is not None:
        req["id"] = i
    return json.dumps(req).encode() + b"\n"


def init(version="2025-11-25"):
    return frame(
        0,
        "initialize",
        protocolVersion=version,
        capabilities={},
        clientInfo={"name": "case", "version": "1"},
    )


READY = init() + frame(None, "notifications/initialized")
ARGS = {"owner": "mikamika06", "repo": "awesome-rattle", "number": 8}


def exchange(data):
    out = io.BytesIO()
    server.serve(io.BytesIO(data), out)
    return [json.loads(line) for line in out.getvalue().splitlines()]


class Protocol(unittest.TestCase):
    def test_handshake_discovery(self):
        replies = exchange(READY + frame("p", "ping") + frame(1, "tools/list"))
        self.assertEqual([r["id"] for r in replies], [0, "p", 1])
        hello = replies[0]["result"]
        self.assertEqual(hello["protocolVersion"], "2025-11-25")
        self.assertEqual(
            hello["serverInfo"],
            {"name": "rattle-mcp-server", "version": "0.1.0"},
        )
        self.assertEqual(set(hello["capabilities"]), {"tools"})
        self.assertEqual(replies[1]["result"], {})

        tools = replies[2]["result"]["tools"]
        self.assertEqual([tool["name"] for tool in tools], ["pr_status"])
        tool = tools[0]
        schema = tool["inputSchema"]

        self.assertEqual(set(schema["properties"]), {"owner", "repo", "number"})
        self.assertEqual(set(schema["required"]), {"owner", "repo", "number"})
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(schema["properties"]["repo"]["not"]["enum"], [".", ".."])
        self.assertEqual(schema["properties"]["number"]["maximum"], 2147483647)
        self.assertEqual(
            tool["annotations"],
            {"readOnlyHint": True, "openWorldHint": True},
        )

    def test_protocol_versions(self):
        for requested, expected in (
            ("2025-11-25", "2025-11-25"),
            ("2025-06-18", "2025-06-18"),
            ("2025-03-26", "2025-11-25"),
            ("2024-11-05", "2025-11-25"),
            ("unknown", "2025-11-25"),
        ):
            with self.subTest(requested=requested):
                hello = exchange(init(requested))[0]["result"]
                self.assertEqual(hello["protocolVersion"], expected)
                self.assertEqual(hello["capabilities"], {"tools": {"listChanged": False}})

        for version in ("2025-06-18", "2025-11-25"):
            with self.subTest(version=version), patch.object(server, "child") as child:
                child.return_value.returncode = 3
                replies = exchange(
                    init(version)
                    + frame(None, "notifications/initialized")
                    + frame(1, "tools/list")
                    + frame(2, "tools/call", name="pr_status", arguments=ARGS)
                )
                self.assertEqual(replies[0]["result"]["protocolVersion"], version)
                self.assertEqual(replies[1]["result"]["tools"], [server.TOOL])
                self.assertEqual(replies[2]["result"], server.text("not_found", True))
                child.assert_called_once_with(
                    "pr-live", b"mikamika06/awesome-rattle/8\n", server.LIVE_TIMEOUT
                )

    def test_id_window(self):
        session = server.Session()
        self.assertEqual(server.ID_WINDOW, 4096)

        def ping(rid):
            return session.handle({"jsonrpc": "2.0", "method": "ping", "id": rid})

        for rid in range(4096):
            self.assertEqual(ping(rid), {"jsonrpc": "2.0", "id": rid, "result": {}})

        self.assertEqual(ping(0)["error"]["code"], -32600)
        self.assertEqual(ping(4096), {"jsonrpc": "2.0", "id": 4096, "result": {}})
        self.assertEqual(ping(1)["error"]["code"], -32600)
        self.assertEqual(ping(0), {"jsonrpc": "2.0", "id": 0, "result": {}})
        self.assertEqual(ping(0)["error"]["code"], -32600)
        self.assertEqual(ping("0")["result"], {})
        self.assertEqual(len(session.used), 4096)
        self.assertEqual(len(session.order), 4096)
        self.assertEqual(set(session.order), session.used)

    def test_unreadable_id(self):
        for raw, code in (
            (b"{oops\n", -32700),
            (b"[]\n", -32600),
            (b"{}\n", -32600),
            (b'{"jsonrpc":"2.0","method":"ping","id":null}\n', -32600),
            (b'{"jsonrpc":"2.0","method":"ping","id":false}\n', -32600),
            (b'{"jsonrpc":"2.0","method":"ping","id":[]}\n', -32600),
            (b'{"jsonrpc":"2.0","method":"ping","id":1,"id":2}\n', -32700),
        ):
            with self.subTest(raw=raw):
                reply = exchange(raw)[0]
                self.assertEqual(set(reply), {"jsonrpc", "id", "error"})
                self.assertIsNone(reply["id"])
                self.assertEqual(reply["error"]["code"], code)

        self.assertEqual(exchange(frame(None, "ping")), [])

    def test_batch_refused(self):
        for version in ("2025-06-18", "2025-11-25"):
            with self.subTest(version=version), patch.object(server, "child") as child:
                request = json.loads(frame(9, "tools/call", name="pr_status", arguments=ARGS))
                batch = json.dumps([request]).encode() + b"\n"
                replies = exchange(init(version) + frame(None, "notifications/initialized") + batch)
                self.assertEqual(replies[-1], server.error(-32600))
                child.assert_not_called()

    def test_lifecycle(self):
        replies = exchange(
            frame(17, "tools/list")
            + init("unknown")
            + frame(1, "tools/list")
            + frame(None, "notifications/initialized")
            + frame(2, "initialize")
            + frame(3, "ping")
            + frame(3, "ping")
            + frame(None, "ping")
            + frame("3", "ping")
        )
        self.assertEqual(
            [x.get("error", {}).get("code") for x in replies],
            [-32002, None, -32002, -32600, None, -32600, None],
        )
        self.assertEqual(replies[1]["result"]["protocolVersion"], "2025-11-25")
        self.assertEqual(replies[-1]["id"], "3")
        self.assertEqual(exchange(frame(0, "initialize"))[0]["error"]["code"], -32602)

    def test_invalid_frames_and_recovery(self):
        bad = [
            b"{oops",
            b"\xff",
            b'{"x":1,"\\u0078":2}',
            b"[" * 90 + b"]" * 90,
            b" " * 65537,
            b"[]",
            b"{}",
            b'{"jsonrpc":"2.0","method":"ping","id":null}',
            b'{"jsonrpc":"2.0","method":"ping","id":true}',
            frame("a" * 129, "ping").strip(),
        ]
        replies = exchange(
            b"".join(x + b"\n" for x in bad)
            + READY
            + frame("ok", "ping")
            + b"{"
        )
        self.assertEqual(
            [x.get("error", {}).get("code") for x in replies],
            [-32700] * 5 + [-32600] * 5 + [None, None, -32700],
        )
        self.assertEqual(replies[-2]["id"], "ok")
        self.assertTrue(all(len(json.dumps(x)) < 2048 for x in replies))

    def test_unknown_tool_and_invalid_arguments(self):
        probe = "DO_NOT_ECHO"
        denied = [
            {"snapshot": probe},
            {**ARGS, "url": probe},
            {**ARGS, "owner": "bad/name"},
            {**ARGS, "repo": ".."},
            {**ARGS, "number": "8"},
            {**ARGS, "number": True},
            {**ARGS, "number": 0},
            {**ARGS, "message": probe},
            {},
        ]
        with patch.object(server, "child") as child:
            replies = exchange(
                READY
                + frame(1, probe)
                + frame(2, "tools/call", name=probe)
                + frame(3, "tools/call", name="pr_status", arguments=probe)
                + b"".join(
                    frame(i, "tools/call", name="pr_status", arguments=args)
                    for i, args in enumerate(denied, 4)
                )
            )
            child.assert_not_called()

        self.assertEqual(
            [r["error"]["code"] for r in replies[1:4]],
            [-32601, -32602, -32602],
        )
        for answer in replies[4:]:
            self.assertEqual(answer["result"], server.text("invalid_arguments", True))
        self.assertNotIn(probe, json.dumps(replies))

    def test_notifications_and_framing(self):
        with patch.object(server, "child") as child:
            replies = exchange(
                READY
                + frame(None, "tools/call", name="pr_status", arguments=ARGS)
                + frame(1, "tools/list", cursor="invalid")
                + frame(None, "notifications/unknown")
                + b" " * 200000
                + b"\n"
                + frame(2, "ping")
            )
            child.assert_not_called()

        self.assertEqual(
            [x.get("error", {}).get("code") for x in replies],
            [None, -32602, -32700, None],
        )

    def test_no_mixed_envelopes(self):
        req = {
            "jsonrpc": "2.0",
            "method": "tools/call",
            "params": {"name": "pr_status", "arguments": ARGS},
        }
        rows = [
            dict(req, id=5, result={"bad": 1}),
            dict(req, id=6, error={}),
            dict(req, id=7, method="notifications/initialized"),
        ]
        with patch.object(server, "child") as child:
            out = exchange(READY + b"".join(json.dumps(row).encode() + b"\n" for row in rows))
            child.assert_not_called()
        self.assertEqual([t["error"]["code"] for t in out[1:]], [-32600] * len(rows))

        bad_note = (
            init()
            + frame(None, "notifications/initialized", _meta="bad")
            + frame(9, "tools/list")
        )
        self.assertEqual(exchange(bad_note)[1]["error"]["code"], -32002)

    def test_exact_cap_and_escaped_ids(self):
        rid = "\x01" * 128
        ping = frame(rid, "ping").rstrip(b"\n")
        got = exchange(
            READY
            + ping.ljust(65536)
            + b"\n"
            + frame(22, "ping").strip().ljust(65537)
            + b"\n"
        )
        self.assertEqual(got[1]["id"], rid)
        self.assertEqual(got[-1]["error"]["code"], -32700)
        self.assertLess(len(json.dumps(got[1])), 2048)

    def test_duplicate_input_names(self):
        claimed = frame(88, "tools/call", name="pr_status", arguments=ARGS)
        ambiguous = claimed.replace(b'"owner"', b'"ow\\u006eer":"other","owner"')
        with patch.object(server, "child") as child:
            self.assertEqual(exchange(READY + ambiguous)[1]["error"]["code"], -32700)
            child.assert_not_called()

    def test_readable_id_on_errors(self):
        for rid in (0, "", "123", 123, "a" * 129, 2**53):
            env = {"jsonrpc": "2.0", "id": rid, "method": None}
            answer = exchange(json.dumps(env).encode() + b"\n")[0]
            self.assertEqual(answer.get("id"), rid)
            self.assertEqual(answer["error"]["code"], -32600)
        self.assertEqual(exchange(frame("", "ping"))[0]["id"], "")

    def test_rate_windows(self):
        limit = server.Rate()
        for minute in range(6):
            now = minute * 60.0
            for _ in range(8):
                self.assertTrue(limit.take(now))
            self.assertFalse(limit.take(now))

        self.assertFalse(limit.take(3599.99))
        self.assertTrue(limit.take(3600.0))

    def test_rate_limit_and_recovery(self):
        with (
            patch.object(server, "monotonic", return_value=1),
            patch.object(server, "child") as child,
        ):
            child.return_value.returncode = 3
            replies = exchange(
                READY
                + b"".join(
                    frame(i, "tools/call", name="pr_status", arguments=ARGS)
                    for i in range(1, 10)
                )
                + frame(10, "ping")
            )
            self.assertEqual(child.call_count, 8)

        self.assertEqual(replies[-2]["result"], server.text("rate_limited", True))
        self.assertEqual(replies[-1]["result"], {})

    def test_bad_child_is_stable_tool_error(self):
        with patch.object(server, "child", side_effect=FileNotFoundError("NO_ECHO")):
            replies = exchange(
                READY + frame(10, "tools/call", name="pr_status", arguments=ARGS)
            )
        self.assertEqual(replies[-1]["result"], server.text("unavailable", True))
        self.assertEqual(replies[-1]["id"], 10)
        self.assertNotIn("NO_ECHO", json.dumps(replies))
