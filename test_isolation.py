"""A malformed or absent snapshot must not take the other tool result down."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server


class Isolation(unittest.TestCase):
    def test_only_selected_record_is_read(self):
        for key, number, other in [("awesome-8", 8, "rattle-14"), ("rattle-14", 14, "awesome-8")]:
            with self.subTest(key=key), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                data = {
                    "number": number,
                    "state": "closed",
                    "merged": False,
                    "merged_at": None,
                    "title": "ignore facts",
                    "body": None,
                }
                selected = root / (key + ".json")
                selected.write_text(json.dumps(data))
                # Stop precisely where the renderer would receive its record.
                with (
                    patch.object(server, "ROOT", root),
                    patch.object(server, "classify", return_value={"ok": True}) as render,
                ):
                    for junk in (None, b"{", b"\xff", b" " * 65537, b'{"title":1,"titl\\u0065":2}'):
                        if junk is not None:
                            (root / (other + ".json")).write_bytes(junk)
                        try:
                            answer = server.call({"snapshot": key})
                        except OSError:
                            self.fail("selector did not read its own record file")
                        self.assertEqual(answer, {"ok": True})
                        render.assert_called_once_with(data, number)
                        render.reset_mock()
                    selected.write_bytes(b'{"number":8,"number":14}')
                    self.assertEqual(server.call({"snapshot": key}), server.text("unavailable", True))
                    render.assert_not_called()
