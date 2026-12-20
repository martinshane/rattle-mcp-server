# SPDX-License-Identifier: Apache-2.0
"""Install or check the two pinned HTTPS libraries from local Git objects."""

import io
import os
import subprocess
import sys
import tarfile
from pathlib import Path

REV = "55aeaec520671e8db30a32089fd739899f76eb2f"
TREES = {
    "request": "e301d6a19ca9105ee661a40f3dffa99c976c82d9",
    "url": "ca8b6fadfab36db01ad16b4073a926edf1ae5e8e",
}


def pinned_files(repo):
    env = os.environ.copy()
    for key in (
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_COMMON_DIR",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_INDEX_FILE",
        "GIT_NAMESPACE",
    ):
        env.pop(key, None)
    env.update(
        GIT_NO_REPLACE_OBJECTS="1",
        GIT_NO_LAZY_FETCH="1",
        GIT_ALLOW_PROTOCOL="",
    )

    def git(*args):
        return subprocess.check_output(
            ["git", "--no-replace-objects", "-C", repo, *args],
            env=env,
        )

    if git("cat-file", "-t", REV) != b"commit\n":
        raise SystemExit("unexpected HTTPS commit object")

    files = {}
    for root, tree in TREES.items():
        actual = git("rev-parse", "--verify", f"{REV}:{root}")
        if actual != f"{tree}\n".encode():
            raise SystemExit(f"unexpected HTTPS tree for {root}")

        entries = git("ls-tree", "-rz", "--full-tree", tree)
        if not entries.endswith(b"\0"):
            raise SystemExit(f"missing or incomplete HTTPS tree for {root}")

        for entry in entries[:-1].split(b"\0"):
            header, name = entry.split(b"\t", 1)
            mode, kind, oid = header.split()
            if (mode, kind) != (b"100644", b"blob"):
                raise SystemExit(f"unexpected HTTPS entry: {entry!r}")
            if any(part in (b"", b".", b"..") for part in name.split(b"/")):
                raise SystemExit(f"unsafe HTTPS path: {name!r}")
            path = Path(root) / os.fsdecode(name)
            if path in files:
                raise SystemExit(f"duplicate HTTPS path: {path}")
            files[path] = git("cat-file", "blob", oid)

    return files


def install(files, command):
    # Only transport bytes obtained from the pinned Git objects.
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        for path, data in sorted(files.items()):
            entry = tarfile.TarInfo(path.as_posix())
            entry.mode = 0o644
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))

    # Check both destinations before creating either. Never merge trees.
    subprocess.run(
        [
            *command,
            "sh",
            "-ec",
            (
                "for p in request url; do "
                '[ ! -e "$p" ] && [ ! -L "$p" ] || exit 1; '
                "done; mkdir request url"
            ),
        ],
        check=True,
    )
    subprocess.run(
        [*command, "tar", "-xf", "-"],
        input=stream.getvalue(),
        check=True,
    )


def check(files, command):
    def find(*tests):
        return subprocess.check_output(
            [*command, "find", "-P", "request", "url", *tests, "-print0"]
        )

    # Reject links and special files before opening individual paths.
    if find("!", "-type", "f", "!", "-type", "d"):
        raise SystemExit("nonregular entry in HTTPS trees")

    if find(
        "-type", "f", "(",
        "-perm", "-0100", "-o",
        "-perm", "-0010", "-o",
        "-perm", "-0001", ")",
    ):
        raise SystemExit("unexpected executable file in HTTPS trees")

    dirs = {
        parent
        for path in files
        for parent in path.parents
        if parent != Path(".")
    }
    for kind, expected in (("d", dirs), ("f", files.keys())):
        actual = find("-type", kind).split(b"\0")
        if actual.pop() != b"" or sorted(actual) != sorted(map(os.fsencode, expected)):
            raise SystemExit(f"HTTPS paths differ (type {kind})")

    for path, data in sorted(files.items()):
        result = subprocess.run(
            [*command, "cmp", "-s", "-", str(path)],
            input=data,
            check=False,
        )
        if result.returncode:
            raise SystemExit(f"HTTPS blob comparison failed: {path}")


def main():
    args = sys.argv[1:]
    usage = "usage: verify_https.py install|check REPO [docker exec -i BOX]"
    if len(args) not in (2, 6):
        raise SystemExit(usage)
    mode, repo, *command = args
    if mode not in ("install", "check"):
        raise SystemExit(usage)
    if command and (
        command[:3] != ["docker", "exec", "-i"]
        or not command[3]
        or command[3].startswith("-")
    ):
        raise SystemExit(usage)

    files = pinned_files(repo)
    if mode == "install":
        install(files, command)
    check(files, command)

    print(f"HTTPS source verified at {REV} ({len(files)} files)")


if __name__ == "__main__":
    main()
