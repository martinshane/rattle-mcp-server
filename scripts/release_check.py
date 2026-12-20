# SPDX-License-Identifier: Apache-2.0
"""Read-only pre-publication checks for a complete local Git history."""

import os
import posixpath
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]

ENV = os.environ.copy()
for key in tuple(ENV):
    if key.startswith("GIT_"):
        ENV.pop(key)

ENV.update(
    GIT_NO_REPLACE_OBJECTS="1",
    GIT_NO_LAZY_FETCH="1",
    GIT_ALLOW_PROTOCOL="",
    GIT_TERMINAL_PROMPT="0",
    GIT_OPTIONAL_LOCKS="0",
    GIT_CONFIG_NOSYSTEM="1",
    GIT_CONFIG_GLOBAL=os.devnull,
)

GIT = ["git", "--no-replace-objects", "-C", str(ROOT)]

REQUIRED = {
    "LICENSE",
    "NOTICE",
    "README.md",
    "requirements-test.txt",
    "DESIGN.md",
    "MUTATIONS.md",
    "Dockerfile",
    ".dockerignore",
    ".bazelrc",
    ".bazelversion",
    "MODULE.bazel",
    "MODULE.bazel.lock",
    ".github/workflows/check.yml",
    ".github/workflows/release.yml",
    "verify.sh",
    "server.py",
    "policy.py",
    "live/BUILD.bazel",
    "live/src/main.rt",
    "live/check.sh",
    "live/stage.sh",
    "scripts/verify_coilson.py",
    "scripts/verify_https.py",
    "scripts/release_check.py",
    "tests/fixtures/exchange/pr8.bin",
    "tests/fixtures/exchange/pr14.bin",
    "tests/fixtures/exchange/missing.bin",
}

RETIRE = {
    "awesome-8.json",
    "rattle-14.json",
    "scripts/stage.sh",
}

LOCAL_PARTS = {
    ".local",
    ".collab",
    ".venv",
    ".ruff_cache",
    "__pycache__",
    ".ssh",
    ".aws",
    ".gnupg",
    ".idea",
}

LOCAL_NAMES = {
    "HANDOFF.md",
    ".DS_Store",
    ".bazelrc.local",
    ".netrc",
    ".npmrc",
    ".pypirc",
    "credentials.json",
    "id_rsa",
    "id_ed25519",
}

SECRET_RULES = {
    "private-key": re.compile(
        rb"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED |PGP )?"
        rb"PRIVATE KEY(?: BLOCK)?-----"
    ),
    "github-token": re.compile(
        rb"\b(?:gh[pousr]_[A-Za-z0-9]{30,255}"
        rb"|github_pat_[A-Za-z0-9_]{50,255})\b"
    ),
    "aws-access-id": re.compile(
        rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"
    ),
    "google-api-key": re.compile(
        rb"\bAIza[A-Za-z0-9_-]{35}\b"
    ),
    "slack-token": re.compile(
        rb"\bxox[baprs]-[A-Za-z0-9-]{20,255}\b"
    ),
    "slack-webhook": re.compile(
        rb"https://hooks\.slack\.com/services/"
        rb"[A-Za-z0-9]+/[A-Za-z0-9]+/[A-Za-z0-9]+"
    ),
    "api-key": re.compile(
        rb"\bsk-(?:ant-|proj-|svcacct-)?[A-Za-z0-9_-]{32,255}\b"
    ),
    "credential-url": re.compile(
        rb"https?://[^/\s:@]{1,128}:[^/\s@]{8,256}@",
        re.IGNORECASE,
    ),
    "bearer-credential": re.compile(
        rb"\bBearer[ \t]+[A-Za-z0-9._~+/=-]{20,}",
        re.IGNORECASE,
    ),
    "credential-assignment": re.compile(
        rb"""(?ix)
        \b(
            password |
            passwd |
            client_secret |
            access_token |
            refresh_token |
            api_key |
            apikey |
            github_token |
            gh_token |
            aws_secret_access_key
        )\b
        ["']?
        [ \t]{0,12} [:=] [ \t]{0,12}
        ["']?
        ([a-z0-9_./+=-]{16,256})
        """
    ),
}

STALE = re.compile(
    r"\b(?:private|wip|todo)\b"
    r"|\bnot\s+yet\s+published\b"
    r"|\bwork\s+in\s+progress\b"
    r"|\bPENDING-DIAGNOSTIC\b"
    r"|<<PLACEHOLDER>>",
    re.IGNORECASE,
)

OLD_STORY = re.compile(
    r"\b(?:default snapshot mode|six-field profile|offline-only server)\b"
    r"|--six-field"
    r"|awesome-8\.json"
    r"|rattle-14\.json",
    re.IGNORECASE,
)

INLINE_LINK = re.compile(
    r"!?\[[^\]\n]*\]\(\s*(?:<([^>\n]+)>|([^\s)]+))"
    r"(?:\s+['\"][^'\"]*['\"])?\s*\)"
)

REFERENCE_LINK = re.compile(
    r"^\s{0,3}\[[^\]\n]+\]:\s*(?:<([^>\n]+)>|(\S+))",
    re.MULTILINE,
)

HTML_LINK = re.compile(
    r"""(?:href|src)\s*=\s*["']([^"']+)["']""",
    re.IGNORECASE,
)

errors = []


def problem(message):
    errors.append(message)
    print(f"FAIL {message}", file=sys.stderr)


def git(*args):
    return subprocess.check_output(
        [*GIT, *args],
        env=ENV,
        stderr=subprocess.PIPE,
    )


def names(data):
    return {
        os.fsdecode(item)
        for item in data.split(b"\0")
        if item
    }


def clean_path(name):
    path = Path(name)
    if path.is_absolute() or ".." in path.parts:
        return False
    if any(part in LOCAL_PARTS for part in path.parts):
        return False
    if path.name in LOCAL_NAMES:
        return False
    if path.name == ".env" or path.name.startswith(".env."):
        return False
    if path.name.endswith((".pyc", ".p12", ".pfx", ".key")):
        return False
    if any(part.startswith("bazel-") for part in path.parts):
        return False
    return not any(ord(char) < 32 for char in name)


def check_repository():
    top = Path(os.fsdecode(git("rev-parse", "--show-toplevel").strip()))
    if top.resolve() != ROOT:
        raise SystemExit("Unexpected repository root")

    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        raise SystemExit("A complete local history is required")

    grafts = Path(os.fsdecode(git("rev-parse", "--git-path", "info/grafts").strip()))
    if not grafts.is_absolute():
        grafts = ROOT / grafts
    if grafts.exists() and grafts.stat().st_size:
        raise SystemExit("Git grafts prevent an unambiguous history review")

    if git("for-each-ref", "--format=%(refname)", "refs/replace/").strip():
        raise SystemExit("Remove or review Git replacement references")

    revision = git("rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    print(f"Release candidate {revision}")


def tree_inventory():
    tree = {}

    for row in git("ls-tree", "-rz", "--full-tree", "HEAD").split(b"\0"):
        if not row:
            continue
        header, raw_name = row.split(b"\t", 1)
        mode, kind, oid = header.split()
        name = os.fsdecode(raw_name)

        if kind != b"blob" or mode not in (b"100644", b"100755"):
            problem(f"Unexpected Git entry type for {name!r}")
            continue

        if not clean_path(name):
            problem(f"Local or sensitive path in release tree: {name!r}")

        tree[name] = (mode, oid)

    index = {}

    for row in git("ls-files", "--stage", "-z").split(b"\0"):
        if not row:
            continue
        header, raw_name = row.split(b"\t", 1)
        mode, oid, stage = header.split()
        name = os.fsdecode(raw_name)

        if stage != b"0":
            problem(f"Unmerged index entry: {name!r}")
            continue

        index[name] = (mode, oid)

    for name in sorted(tree.keys() - index.keys()):
        problem(f"Committed file missing from index: {name!r}")

    for name in sorted(index.keys() - tree.keys()):
        problem(f"Indexed file absent from HEAD: {name!r}")

    for name in sorted(tree.keys() & index.keys()):
        if tree[name] != index[name]:
            problem(f"Index differs from committed tree: {name!r}")

    for name in sorted(names(git("ls-files", "--others", "--exclude-standard", "-z"))):
        problem(f"Untracked file requires review: {name!r}")

    for name in sorted(REQUIRED - tree.keys()):
        problem(f"Missing required release file: {name!r}")

    for name in sorted(RETIRE & tree.keys()):
        problem(f"Retired snapshot artifact still tracked: {name!r}")

    print(f"Committed file count {len(tree)}")
    return tree


def check_worktree(tree):
    for name, (mode, oid) in sorted(tree.items()):
        path = ROOT / name

        if path.is_symlink() or not path.is_file():
            problem(f"Missing or nonregular working file: {name!r}")
            continue

        if path.resolve() != path:
            problem(f"Working path resolves through a link: {name!r}")
            continue

        if path.read_bytes() != git("cat-file", "blob", oid.decode("ascii")):
            problem(f"Working bytes differ from HEAD: {name!r}")

        if bool(path.stat().st_mode & 0o111) != (mode == b"100755"):
            problem(f"Working executable mode differs from HEAD: {name!r}")


def scan_history():
    objects = set(
        git(
            "rev-list",
            "--objects",
            "--no-object-names",
            "--all",
            "HEAD",
        ).splitlines()
    )

    objects.update(
        git("for-each-ref", "--format=%(objectname)").splitlines()
    )

    if not objects:
        raise SystemExit("No reachable history to scan")

    counts = {"blob": 0, "commit": 0, "tag": 0, "tree": 0}

    with subprocess.Popen(
        [*GIT, "cat-file", "--batch"],
        env=ENV,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as process:
        assert process.stdin is not None
        assert process.stdout is not None

        try:
            for oid in sorted(objects):
                if not re.fullmatch(rb"[0-9a-f]{40,64}", oid):
                    raise SystemExit("Invalid Git object identifier")

                process.stdin.write(oid + b"\n")
                process.stdin.flush()

                header = process.stdout.readline().split()
                if len(header) != 3 or header[0] != oid:
                    raise SystemExit("Missing or incomplete Git history")

                kind = header[1].decode("ascii")
                length = int(header[2])

                if kind not in counts:
                    raise SystemExit(f"Unexpected Git object type: {kind}")

                data = process.stdout.read(length)
                if len(data) != length or process.stdout.read(1) != b"\n":
                    raise SystemExit("Incomplete Git object read")

                counts[kind] += 1

                if kind == "tree":
                    continue

                for rule, pattern in SECRET_RULES.items():
                    if pattern.search(data):
                        problem(
                            f"Possible credential, rule {rule}, "
                            f"{kind} {oid.decode('ascii')}"
                        )
        finally:
            process.stdin.close()

        if process.wait():
            raise SystemExit("Git object scan failed")

    print(
        "History scanned "
        + ", ".join(f"{count} {kind}s" for kind, count in counts.items())
    )


def without_fences(text):
    result = []
    fence = None

    for line in text.splitlines():
        marker = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
        if marker:
            token = marker.group(1)
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
            continue

        if fence is None:
            result.append(line)

    return "\n".join(result)


def check_links(tree):
    readme = ROOT / "README.md"
    if not readme.is_file():
        return

    text = without_fences(readme.read_text(encoding="utf-8"))
    links = []

    for pattern in (INLINE_LINK, REFERENCE_LINK):
        for match in pattern.finditer(text):
            links.append(match.group(1) or match.group(2))

    links.extend(HTML_LINK.findall(text))

    checked = 0

    for link in links:
        parsed = urlsplit(link)

        if parsed.scheme in ("http", "https", "mailto"):
            continue

        if parsed.scheme or parsed.netloc:
            problem(f"Unsupported README link scheme: {link!r}")
            continue

        if not parsed.path:
            continue

        target = unquote(parsed.path)

        if target.startswith("/"):
            problem(f"Absolute local README link: {link!r}")
            continue

        target = posixpath.normpath(target)

        if target == ".." or target.startswith("../"):
            problem(f"README link leaves the release tree: {link!r}")
            continue

        if target == ".":
            continue

        if target not in tree and not any(
            name.startswith(target + "/") for name in tree
        ):
            problem(f"README link missing from committed tree: {link!r}")
        else:
            checked += 1

    print(f"Local README links checked {checked}")


def check_docs(tree):
    for name in sorted(tree):
        if not name.lower().endswith((".md", ".rst", ".adoc")):
            continue

        text = (ROOT / name).read_text(encoding="utf-8")

        for line_number, line in enumerate(text.splitlines(), 1):
            if "\u2014" in line:
                problem(f"Em dash in {name}:{line_number}")

            if STALE.search(line):
                problem(f"Release wording requires review in {name}:{line_number}")

            if OLD_STORY.search(line):
                problem(f"Obsolete adapter wording in {name}:{line_number}")

    license_file = ROOT / "LICENSE"
    if license_file.is_file():
        license_text = license_file.read_text(encoding="utf-8")
        if (
            "Apache License" not in license_text
            or "Version 2.0, January 2004" not in license_text
            or "END OF TERMS AND CONDITIONS" not in license_text
        ):
            problem("LICENSE does not contain the expected Apache 2.0 text")


def main():
    check_repository()
    tree = tree_inventory()
    check_worktree(tree)
    scan_history()
    check_docs(tree)
    check_links(tree)

    if errors:
        raise SystemExit(f"Release check failed with {len(errors)} finding(s)")

    print("Release checklist passed")
    print("External links, fixture rights and secret review still require judgment.")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        print(
            f"Git command failed with exit {exc.returncode}",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
