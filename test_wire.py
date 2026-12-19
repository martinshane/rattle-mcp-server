import io
import json
import unittest
from pathlib import Path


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


def exchange(data):
    from server import serve

    out = io.BytesIO()
    serve(io.BytesIO(data), out)
    return [json.loads(line) for line in out.getvalue().splitlines()]


class Protocol(unittest.TestCase):
    def test_handshake_discovery(self):
        replies = exchange(READY + frame("p", "ping") + frame(1, "tools/list"))
        self.assertEqual([r["id"] for r in replies], [0, "p", 1])
        self.assertEqual(replies[0]["result"]["protocolVersion"], "2025-11-25")
        self.assertEqual(set(replies[0]["result"]["capabilities"]), {"tools"})
        self.assertEqual(replies[1]["result"], {})
        tools = replies[2]["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], ["pr_status"])
        self.assertFalse(tools[0]["inputSchema"]["additionalProperties"])

    def test_lifecycle(self):
        r = exchange(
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
            [x.get("error", {}).get("code") for x in r],
            [-32002, None, -32002, -32600, None, -32600, None],
        )
        self.assertEqual(r[1]["result"]["protocolVersion"], "2025-11-25")
        self.assertEqual(r[-1]["id"], "3")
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
        r = exchange(b"".join(x + b"\n" for x in bad) + READY + frame("ok", "ping") + b"{")
        self.assertEqual(
            [x.get("error", {}).get("code") for x in r],
            [-32700] * 5 + [-32600] * 5 + [None, None, -32700],
        )
        self.assertEqual(r[-2]["id"], "ok")
        self.assertTrue(all(len(json.dumps(x)) < 2048 for x in r))

    def test_no_unknown_tool_or_arbitrary_destination(self):
        probe = "DO_NOT_ECHO"
        denied = [
            {"snapshot": probe},
            {"snapshot": "awesome-8", "url": probe},
            {"snapshot": ["awesome-8"]},
            {"snapshot": "rattle-14", "method": "POST"},
            {},
            {"snapshot": "awesome-8", "message": probe},
        ]
        r = exchange(
            READY
            + frame(1, probe)
            + frame(2, "tools/call", name=probe)
            + frame(3, "tools/call", name="pr_status", arguments=probe)
            + b"".join(
                frame(i, "tools/call", name="pr_status", arguments=a) for i, a in enumerate(denied, 4)
            )
        )
        self.assertEqual([x["error"]["code"] for x in r[1:4]], [-32601, -32602, -32602])
        self.assertEqual([v["result"]["isError"] for v in r[4:]], [True] * len(denied))
        self.assertNotIn(probe, json.dumps(r))

    def test_allowlist_is_not_always_deny(self):
        from server import Session

        session = Session()
        for line in READY.splitlines():
            session.handle(json.loads(line))
        # Neither allowed selector can be mistaken for an invalid argument.
        for i, key in enumerate(("awesome-8", "rattle-14"), 1):
            answer = session.handle(
                json.loads(frame(i, "tools/call", name="pr_status", arguments={"snapshot": key}))
            )
            self.assertEqual(answer.get("error", {}).get("code"), -32603)

    def test_notifications_and_framing(self):
        r = exchange(
            READY
            + frame(None, "tools/call", name="pr_status", arguments={"snapshot": "awesome-8"})
            + frame(1, "tools/list", cursor="invalid")
            + frame(None, "notifications/unknown")
            + b" " * 200000
            + b"\n"
            + frame(2, "ping")
        )
        self.assertEqual([x.get("error", {}).get("code") for x in r], [None, -32602, -32700, None])

    def test_no_mixed_envelopes(self):
        req = {
            "jsonrpc": "2.0",
            "method": "tools/call",
            "params": {"name": "pr_status", "arguments": {"snapshot": "awesome-8"}},
        }
        rows = [
            dict(req, id=5, result={"bad": 1}),
            dict(req, id=6, error={}),
            dict(req, id=7, method="notifications/initialized"),
        ]
        out = exchange(READY + b"".join(json.dumps(row).encode() + b"\n" for row in rows))
        self.assertEqual([t.get("error", {}).get("code") for t in out[1:]], [-32600] * len(rows))
        bad_note = (
            init() + frame(None, "notifications/initialized", _meta="bad") + frame(9, "tools/list")
        )
        self.assertEqual(exchange(bad_note)[1]["error"]["code"], -32002)

    def test_exact_cap_and_escaped_ids(self):
        rid = "\x01" * 128
        ping = frame(rid, "ping").rstrip(b"\n")
        got = exchange(
            READY + ping.ljust(65536) + b"\n" + frame(22, "ping").strip().ljust(65537) + b"\n"
        )
        self.assertEqual(got[1]["id"], rid)
        self.assertEqual(got[-1]["error"]["code"], -32700)
        self.assertLess(len(json.dumps(got[1])), 2048)

    def test_duplicate_input_names(self):
        claimed = frame(88, "tools/call", name="pr_status", arguments={"snapshot": "awesome-8"})
        ambiguous = claimed.replace(b'"snapshot"', b'"snapsh\\u006ft":"rattle-14","snapshot"')
        self.assertEqual(exchange(READY + ambiguous)[1]["error"]["code"], -32700)

    def test_readable_id_on_errors(self):
        for rid in (0, "", "123", 123, "a" * 129, 2**53):
            env = {"jsonrpc": "2.0", "id": rid, "method": None}
            out = exchange(json.dumps(env).encode() + b"\n")
            self.assertEqual(out[0].get("id"), rid)
            self.assertEqual(out[0]["error"]["code"], -32600)
        self.assertEqual(exchange(frame("", "ping"))[0]["id"], "")

    def test_rate_limit_and_recovery(self):
        import server

        self.assertTrue(hasattr(server, "Rate"), "a lifetime id cap is not rate limiting")
        limit = server.Rate()
        for _ in range(12):
            self.assertTrue(limit.take(3.0))
        self.assertFalse(limit.take(3.0))
        self.assertTrue(limit.take(5.0))
        r = exchange(
            READY
            + b"".join(
                frame(i, "tools/call", name="pr_status", arguments={"snapshot": "missing"})
                for i in range(1, 15)
            )
        )
        self.assertEqual(r[-1]["result"]["content"][0]["text"], "rate_limited")
        self.assertTrue(r[-1]["result"]["isError"])

    def test_bad_child_must_not_look_like_a_valid_classification(self):
        # No executable in the source directory; failure is a server error.
        self.assertFalse(Path("pr-render").exists())
        out = exchange(
            READY + frame(10, "tools/call", name="pr_status", arguments={"snapshot": "awesome-8"})
        )
        self.assertEqual(out[-1].get("error", {}).get("code"), -32603)
        self.assertEqual(out[-1]["id"], 10)
        self.assertNotIn("pr-render", json.dumps(out))
