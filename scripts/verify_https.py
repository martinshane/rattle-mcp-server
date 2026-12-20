# SPDX-License-Identifier: Apache-2.0
"""Import and compare the pinned HTTPS dependencies from local Git objects."""

import io
import os
import subprocess
import sys
import tarfile
from pathlib import Path

REV = "55aeaec520671e8db30a32089fd739899f76eb2f"

TREES = {
    "request": "e301d6a19ca9105ee661a40f3dffa99c976c82d9",
    "response": "0bf953bb7a82cb908d3b0006dc8f2ce598b59c63",
    "tls": "fa031156acd062685966c9628a89db96d6030791",
    "url": "ca8b6fadfab36db01ad16b4073a926edf1ae5e8e",
}

GRAMMAR = "7fd5a44117b207d266ef6cbd807d2d2fa2831cd1"

REQUIRED = {
    "request/BUILD.bazel",
    "response/BUILD.bazel",
    "tls/BUILD.bazel",
    "tls/bearssl.BUILD.bazel",
    "tls/c/https_exchange.c",
    "tls/c/https_exchange.h",
    "tls/check/BUILD.bazel",
    "tls/expected.verdict.axioms",
    "tls/src/ffi.rt",
    "tls/src/lib.rt",
    "url/BUILD.bazel",
    "url/grammar/BUILD.bazel",
    "url/grammar/specs/Lib.antt",
}


def pinned_files(repo):
    env = os.environ.copy()
    for key in tuple(env):
        if key.startswith("GIT_"):
            env.pop(key)
    env.update(
        GIT_NO_REPLACE_OBJECTS="1",
        GIT_NO_LAZY_FETCH="1",
        GIT_ALLOW_PROTOCOL="",
        GIT_TERMINAL_PROMPT="0",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
    )

    def git(*args):
        return subprocess.check_output(
            ["git", "--no-replace-objects", "-C", repo, *args],
            env=env,
        )

    if git("cat-file", "-t", REV) != b"commit\n":
        raise SystemExit("unexpected HTTPS commit object")

    grammar = git("rev-parse", "--verify", f"{REV}:url/grammar")
    if grammar != f"{GRAMMAR}\n".encode():
        raise SystemExit("unexpected URL grammar tree")

    files = {}

    for root, tree in TREES.items():
        actual = git("rev-parse", "--verify", f"{REV}:{root}")
        if actual != f"{tree}\n".encode():
            raise SystemExit(f"unexpected HTTPS tree for {root}")

        entries = git("ls-tree", "-rz", "--full-tree", tree)
        if not entries.endswith(b"\0"):
            raise SystemExit(f"incomplete HTTPS tree for {root}")

        for entry in entries[:-1].split(b"\0"):
            header, name = entry.split(b"\t", 1)
            mode, kind, oid = header.split()
            if (mode, kind) != (b"100644", b"blob"):
                raise SystemExit(f"unexpected HTTPS entry: {entry!r}")
            if any(part in (b"", b".", b"..") for part in name.split(b"/")):
                raise SystemExit(f"unsafe path: {name!r}")

            path = Path(root) / os.fsdecode(name)
            if path in files:
                raise SystemExit(f"duplicate source path: {path}")

            files[path] = git("cat-file", "blob", oid)

    missing = REQUIRED - {path.as_posix() for path in files}
    if missing:
        raise SystemExit(f"missing pinned HTTPS files: {sorted(missing)}")
    return files


def install(files, command):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        for path, data in sorted(files.items()):
            entry = tarfile.TarInfo(path.as_posix())
            entry.mode = 0o644
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))

    subprocess.run(
        [
            *command,
            "sh",
            "-ec",
            'for p do test ! -e "$p" && test ! -L "$p" || exit 1; done; mkdir "$@"',
            "install-https",
            *TREES,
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
            [*command, "find", "-P", *TREES, *tests, "-print0"]
        )

    if find("!", "-type", "f", "!", "-type", "d"):
        raise SystemExit("nonregular HTTPS source entry")

    if find(
        "-type", "f", "(",
        "-perm", "-0100", "-o",
        "-perm", "-0010", "-o",
        "-perm", "-0001", ")",
    ):
        raise SystemExit("unexpected executable file in HTTPS trees")

    directories = {
        parent
        for path in files
        for parent in path.parents
        if parent != Path(".")
    }

    for kind, expected in (("d", directories), ("f", files.keys())):
        actual = find("-type", kind).split(b"\0")
        if actual.pop() != b"" or sorted(actual) != sorted(map(os.fsencode, expected)):
            raise SystemExit(f"HTTPS inventory differs for type {kind}")

    for path, data in sorted(files.items()):
        result = subprocess.run(
            [*command, "cmp", "-s", "-", str(path)],
            input=data,
            check=False,
        )
        if result.returncode:
            raise SystemExit(f"HTTPS source comparison failed: {path}")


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
    print(f"HTTPS dependencies verified at {REV} ({len(files)} files)")


if __name__ == "__main__":
    main()
