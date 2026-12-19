"""The optional adapter must send original bytes and fail closed without fallbacks."""

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server
from test_wire import READY, frame


def request():
    out = io.BytesIO()
    raw = (
        READY
        + frame(1, "tools/call", name="pr_status", arguments={"snapshot": "awesome-8"})
        + frame(2, "ping")
    )
    server.serve(io.BytesIO(raw), out, profile=True)
    _, answer, ping = [json.loads(x) for x in out.getvalue().splitlines()]
    assert ping["id"] == 2 and ping["result"] == {} and answer["id"] == 1
    return answer


class ProfileAdapter(unittest.TestCase):
    def test_projector_timeout_discards_partial_output(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch.object(server, "ROOT", Path(td)),
            patch.object(server, "project", side_effect=AssertionError("no fallback")),
            patch.object(server, "render", side_effect=AssertionError("no partial packet")),
        ):
            root = Path(td)
            (root / "awesome-8.json").write_bytes(Path("awesome-8.json").read_bytes())
            child = root / "pr-project"
            child.write_text(
                "#!/usr/bin/python3\nimport sys,time,pathlib\n"
                "sys.stdin.buffer.read()\n"
                "sys.stdout.buffer.write(b'c1')\nsys.stdout.buffer.flush()\n"
                "pathlib.Path(__file__).with_name('started').touch()\n"
                "time.sleep(12)\n"
                "pathlib.Path(__file__).with_name('finished').touch()\n"
            )
            child.chmod(0o700)
            # request() checks both request IDs and the following ping.
            self.assertEqual(request(), server.error(-32603, 1))
            self.assertTrue((root / "started").exists())
            # A late short packet also gives -32603. Require actual interruption.
            self.assertFalse((root / "finished").exists())

    def test_original_input_and_strict_output(self):
        raw = b" \t" + Path("awesome-8.json").read_bytes().replace(b"closed", b"cl\\u006fsed")
        with (
            tempfile.TemporaryDirectory() as td,
            patch.object(server, "ROOT", Path(td)),
            patch.object(server, "project", side_effect=AssertionError("no Python projection fallback")),
        ):
            root = Path(td)
            fixture = root / "awesome-8.json"
            fixture.write_bytes(raw)
            child = root / "pr-project"
            label = server.text("merged")
            payload = json.dumps(label, separators=(",", ":")).encode()
            renderer = root / "pr-render"
            renderer.write_text(
                '#!/usr/bin/python3\nimport sys\nif sys.stdin.buffer.read()!=b"c11": sys.exit(3)\n'
                + f"sys.stdout.buffer.write({payload!r})\n"
            )
            renderer.chmod(0o700)
            self.assertEqual(request()["error"]["code"], -32603)
            for code, reply, err in [
                (0, b"c11", b""),
                (2, b"", b""),
                (1, b"c11", b""),
                (0, b"c11\n", b""),
                (2, b"c11", b""),
                (0, b"c11", b"noise"),
                (0, b"c2x", b""),
            ]:
                child.write_text(
                    "#!/usr/bin/python3\nimport sys\n"
                    + f"if sys.stdin.buffer.read()!={raw!r}: sys.exit(3)\nsys.stdout.buffer.write({reply!r})\nsys.stderr.buffer.write({err!r})\nsys.exit({code})\n"
                )
                child.chmod(0o700)
                got = request()
                if (code, reply, err) == (0, b"c11", b""):
                    self.assertEqual(got["result"], label)
                elif (code, reply, err) == (2, b"", b""):
                    self.assertEqual(got["result"], server.text("unavailable", True))
                else:
                    self.assertEqual(got["error"]["code"], -32603)
            child.unlink()
            fixture.write_bytes(Path("rattle-14.json").read_bytes())
            self.assertEqual(request()["result"], server.text("unavailable", True))
