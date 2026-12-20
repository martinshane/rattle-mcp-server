# SPDX-License-Identifier: Apache-2.0
#
# Assemble an Ubuntu-compatible runtime from the same pinned image
# that produced the verified executables. No native compilation here.

FROM ghcr.io/martinshane/rattle-toolchain@sha256:31c9d8ccd5b2340cdeeaab08a767a8aa426a063632bd0c123c2c7d358234e137 AS assemble

USER 0:0
WORKDIR /app

COPY .local/server/server.py ./
COPY .local/server/policy.py ./
COPY .local/server/pr-live ./
COPY .local/server/pr-live.verdict.axioms ./
COPY .local/server/pr-render ./
COPY .local/SHA256SUMS ./
COPY .local/THIRD_PARTY ./
COPY LICENSE NOTICE ./

RUN sha256sum -c SHA256SUMS \
    && test -s pr-live.verdict.axioms \
    && chmod 0555 pr-live pr-render \
    && chmod 0444 server.py policy.py pr-live.verdict.axioms \
        SHA256SUMS THIRD_PARTY LICENSE NOTICE

# Retain the standard library because the adapter uses only Python's
# built-in facilities. Collect the actual Linux runtime dependencies of
# both native binaries, the interpreter and its extension modules.
RUN /usr/bin/python3 -BEs - <<'PY'
import os
import re
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

root = Path("/runtime")
root.mkdir()

if sys.version_info[:2] != (3, 12):
    raise SystemExit("Unexpected Python runtime")

def copy(source, target=None):
    source = Path(source)
    destination = root / str(target or source).lstrip("/")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    return destination

python = Path("/usr/bin/python3")
real_python = python.resolve()

copy(real_python)
(root / "usr/bin/python3").symlink_to(real_python.name)

stdlib = Path(sysconfig.get_path("stdlib"))
if stdlib != Path("/usr/lib/python3.12"):
    raise SystemExit(f"Unexpected standard library: {stdlib}")

shutil.copytree(
    stdlib,
    root / "usr/lib/python3.12",
    symlinks=True,
    ignore=shutil.ignore_patterns(
        "__pycache__",
        "*.pyc",
        "config-*",
        "ensurepip",
        "idlelib",
        "tkinter",
        "test",
        "tests",
        "venv",
        "sitecustomize.py",
    ),
)

dependencies = set()

def collect(path):
    run = subprocess.run(
        ["ldd", str(path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
        check=False,
    )
    lines = run.stdout

    if "not found" in lines:
        raise SystemExit(f"Missing dependency of {path}:\n{lines}")

    if run.returncode:
        if "not a dynamic executable" in lines:
            return
        raise SystemExit(f"Cannot inspect {path}:\n{lines}")

    for line in lines.splitlines():
        match = re.search(r"(?:=>\s+|^\s*)(/[^\s]+)", line)
        if match:
            dependencies.add(Path(match.group(1)))

for executable in (real_python, Path("/app/pr-live"), Path("/app/pr-render")):
    collect(executable)

for extension in (root / "usr/lib/python3.12").rglob("*.so"):
    original = Path("/") / extension.relative_to(root)
    collect(original)

# These modules can be loaded by libc at runtime without appearing
# in the executable's direct dependency list.
for directory in (Path("/lib/x86_64-linux-gnu"), Path("/usr/lib/x86_64-linux-gnu")):
    for name in (
        "libnss_dns.so.2",
        "libnss_files.so.2",
        "libresolv.so.2",
        "libgcc_s.so.1",
    ):
        library = directory / name
        if library.is_file():
            dependencies.add(library)
            collect(library)

for dependency in sorted(dependencies):
    if not dependency.is_absolute() or not dependency.is_file():
        raise SystemExit(f"Invalid dependency: {dependency}")
    copy(dependency)

etc = root / "etc"
etc.mkdir(exist_ok=True)
(etc / "nsswitch.conf").write_text(
    "passwd: files\n"
    "group: files\n"
    "hosts: files dns\n"
)
(etc / "passwd").write_text(
    "rattle:x:65532:65532:Rattle MCP:/nonexistent:/nonexistent\n"
)
(etc / "group").write_text("rattle:x:65532:\n")

# Preserve distribution license documents for the files copied above.
packages = {
    "python3.12",
    "python3.12-minimal",
    "libpython3.12-stdlib",
    "libpython3.12-minimal",
    "libc6",
    "libgcc-s1",
}

for path in sorted(dependencies):
    for candidate in {str(path), str(path.resolve())}:
        query = subprocess.run(
            ["dpkg-query", "-S", candidate],
            capture_output=True,
            text=True,
            check=False,
        )
        if not query.returncode:
            for line in query.stdout.splitlines():
                packages.add(line.split(":", 1)[0])

for package in sorted(packages):
    if not re.fullmatch(r"[a-z0-9+.-]+", package):
        continue
    notice = Path("/usr/share/doc") / package / "copyright"
    if notice.is_file():
        copy(notice)

licenses = Path("/usr/share/common-licenses")
if licenses.is_dir():
    shutil.copytree(
        licenses,
        root / "usr/share/common-licenses",
        symlinks=True,
    )

shutil.copytree("/app", root / "app")
os.chmod(root / "app", 0o755)

for directory in (root / "tmp", root / "dev", root / "proc", root / "sys"):
    directory.mkdir(exist_ok=True)
PY

FROM scratch

ARG REVISION=unknown
ARG VERSION=0.1.0

LABEL org.opencontainers.image.title="Rattle MCP Server" \
      org.opencontainers.image.description="MCP server in Rattle for live public GitHub pull request status" \
      org.opencontainers.image.source="https://github.com/martinshane/rattle-mcp-server" \
      org.opencontainers.image.licenses="Apache-2.0" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}"

COPY --from=assemble /runtime/ /

ENV PATH=/usr/bin \
    LANG=C.UTF-8

WORKDIR /app
USER 65532:65532

ENTRYPOINT ["python3", "-BEs", "server.py"]
