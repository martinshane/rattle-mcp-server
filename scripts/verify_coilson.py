"""Install or check Coilson against raw pinned blobs, locally or via docker exec."""

import io
import os
import subprocess
import sys
import tarfile
from pathlib import Path

REV = "2d7e38c153ea8cd4dddeb8e41cc216ddd5085c11"
TREE = "2b2afae30ff3b8b5a1f395ad30e4a5d7aa98dca0"


def pinned_files(repo):
    def git(*args):
        return subprocess.check_output(["git", "--no-replace-objects", "-C", repo, *args])

    if git("rev-parse", "--verify", f"{REV}:coilson") != f"{TREE}\n".encode():
        raise SystemExit("unexpected Coilson tree")
    entries = git("ls-tree", "-rz", "--full-tree", TREE)
    if not entries.endswith(b"\0"):
        raise SystemExit("missing or incomplete Coilson tree")
    files = {}
    for entry in entries[:-1].split(b"\0"):
        header, name = entry.split(b"\t", 1)
        mode, kind, oid = header.split()
        if (mode, kind) != (b"100644", b"blob"):
            raise SystemExit(f"unexpected Coilson entry: {entry!r}")
        files[Path("coilson") / os.fsdecode(name)] = git("cat-file", "blob", oid)
    return files


def install(files, command):
    # Tar is only a transport. Never merge into an existing directory.
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        for path, data in files.items():
            entry = tarfile.TarInfo(str(path))
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
    subprocess.run([*command, "mkdir", "coilson"], check=True)
    subprocess.run([*command, "tar", "-xf", "-"], input=stream.getvalue(), check=True)


def check(files, command):
    def find(*tests):
        return subprocess.check_output([*command, "find", "-P", "coilson", *tests, "-print0"])

    # Reject links and special files before cmp can follow or open them.
    if find("!", "-type", "f", "!", "-type", "d"):
        raise SystemExit("nonregular entry in Coilson tree")
    dirs = {parent for path in files for parent in path.parents if parent != Path(".")}
    for kind, expected in (("d", dirs), ("f", files.keys())):
        actual = find("-type", kind).split(b"\0")
        if actual.pop() != b"" or sorted(actual) != sorted(map(os.fsencode, expected)):
            raise SystemExit(f"Coilson paths differ (type {kind})")
    for path, data in files.items():
        if subprocess.run([*command, "cmp", "-s", "-", path], input=data, check=False).returncode:
            raise SystemExit(f"Coilson blob comparison failed: {path}")


if __name__ == "__main__":
    mode, repo, *command = sys.argv[1:]
    if mode not in ("install", "check"):
        raise SystemExit("usage: verify_coilson.py install|check REPO [docker exec -i BOX]")
    files = pinned_files(repo)
    if mode == "install":
        install(files, command)
    check(files, command)
