"""Host-only checks. Set COILSON_DIR to include the pinned Git export."""

import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path

from scripts import verify_coilson


class CoilsonTree(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(chdir(tmp))
        self.source = Path("coilson/src/lib.rt")
        self.files = {self.source: b"a\0b\n", Path("coilson/BUILD.bazel"): b""}
        verify_coilson.install(self.files, [])

    def test_exact_tree(self):
        verify_coilson.check(self.files, [])

    def test_changed_bytes_same_length(self):
        self.source.write_bytes(b"a\0c\n")
        with self.assertRaisesRegex(SystemExit, "blob comparison failed"):
            verify_coilson.check(self.files, [])

    def test_omission(self):
        self.source.unlink()
        with self.assertRaisesRegex(SystemExit, "paths"):
            verify_coilson.check(self.files, [])

    def test_extra_file(self):
        Path("coilson/src/extra\n").touch()
        with self.assertRaisesRegex(SystemExit, "paths"):
            verify_coilson.check(self.files, [])

    def test_extra_directory(self):
        Path("coilson/empty").mkdir()
        with self.assertRaisesRegex(SystemExit, "paths"):
            verify_coilson.check(self.files, [])

    def test_symlink_to_identical_file(self):
        self.source.rename("outside")
        self.source.symlink_to("../../outside")
        with self.assertRaisesRegex(SystemExit, "nonregular"):
            verify_coilson.check(self.files, [])

    def test_symlink_to_directory(self):
        self.source.parent.rename("outside")
        self.source.parent.symlink_to("../outside")
        with self.assertRaisesRegex(SystemExit, "nonregular"):
            verify_coilson.check(self.files, [])

    def test_extra_fifo(self):
        os.mkfifo("coilson/pipe")
        with self.assertRaisesRegex(SystemExit, "nonregular"):
            verify_coilson.check(self.files, [])


@unittest.skipUnless(os.environ.get("COILSON_DIR"), "set COILSON_DIR to a local clone")
class CoilsonCLI(unittest.TestCase):
    def setUp(self):
        self.repo = Path(os.environ["COILSON_DIR"]).resolve()
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def invoke(self, mode, *command):
        helper = Path(__file__).with_name("verify_coilson.py").resolve()
        return subprocess.run(
            [sys.executable, "-B", helper, mode, self.repo, *command],
            cwd=self.root,
            capture_output=True,
            check=False,
        )

    def test_export_matches_independent_git_blobs(self):
        commit = "2d7e38c153ea8cd4dddeb8e41cc216ddd5085c11"
        git = ["git", "--no-replace-objects", "-C", self.repo]
        names = subprocess.check_output([*git, "ls-tree", "-rz", "--name-only", commit, "coilson"])
        expected = {os.fsdecode(p) for p in names.split(b"\0") if p}
        for mode in ("install", "check"):
            result = self.invoke(mode)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            {str(p.relative_to(self.root)) for p in self.root.rglob("*") if p.is_file()}, expected
        )
        for name in expected:
            blob = subprocess.check_output([*git, "cat-file", "blob", f"{commit}:{name}"])
            self.assertEqual((self.root / name).read_bytes(), blob, name)

        source = self.root / "coilson/src/lib.rt"
        altered = b"\0" + source.read_bytes()[1:]
        source.write_bytes(altered)
        failed = self.invoke("check")
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn(b"coilson/src/lib.rt", failed.stderr)
        self.assertEqual(source.read_bytes(), altered)

    def test_install_checks_actual_extracted_bytes(self):
        # Run the real tools locally, corrupting one file just after extraction.
        corrupt = '"$@"; if [ "$1" = tar ]; then printf x > coilson/BUILD.bazel; fi'
        failed = self.invoke("install", "sh", "-ec", corrupt, "host")
        self.assertEqual((self.root / "coilson/BUILD.bazel").read_bytes(), b"x")
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn(b"blob comparison failed: coilson/BUILD.bazel", failed.stderr)
