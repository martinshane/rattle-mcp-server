# SPDX-License-Identifier: Apache-2.0
"""Official MCP SDK client against the network-disabled native exchange."""

import asyncio
import json
import shutil
import subprocess
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

from mcp import ClientSession, StdioServerParameters, stdio_client
from mcp.shared.exceptions import McpError

BASE = Path(__file__).resolve().parent
FIXTURES = BASE / "tests" / "fixtures" / "exchange"
SDK = BASE / ".local" / "sdk"
SERVER = BASE / ".local" / "server"

IMAGE = (
    "ghcr.io/martinshane/rattle-toolchain@sha256:"
    "31c9d8ccd5b2340cdeeaab08a767a8aa426a063632bd0c123c2c7d358234e137"
)

PR8 = {"owner": "mikamika06", "repo": "awesome-rattle", "number": 8}
PR14 = {"owner": "anthropics", "repo": "rattle", "number": 14}
MISSING = {"owner": "anthropics", "repo": "rattle", "number": 2147483647}


def local_image(explicit=None):
    digest = IMAGE.split("@")[1]
    if explicit is not None and explicit not in (IMAGE, digest):
        raise ValueError("only the pinned image is supported")
    for name in [explicit] if explicit is not None else [IMAGE, digest]:
        run = subprocess.run(
            ["docker", "image", "inspect", name],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
        )
        if run.returncode == 0:
            return name
    raise RuntimeError("Load the pinned toolchain image first: " + IMAGE)


def params(path, image, *, network=False):
    return StdioServerParameters(
        command="docker",
        args=[
            "run",
            "--rm",
            "-i",
            "--platform=linux/amd64",
            "--pull=never",
            "--network=bridge" if network else "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--pids-limit=32",
            "--memory=512m",
            "--user=65534:65534",
            "--workdir=/run/sdk",
            "--mount",
            f"type=bind,source={path.resolve()},target=/run/sdk,readonly",
            image,
            "python3",
            "-BEs",
            "server.py",
        ],
    )


def require(condition, reason):
    if not condition:
        raise AssertionError(reason)


async def initialize(client):
    require(version("mcp") == "1.30.0", "unexpected MCP SDK version")
    hello = await client.initialize()
    require(hello.protocolVersion == "2025-11-25", "protocol")
    require(hello.serverInfo.name == "rattle-mcp-server", "server name")
    require(hello.serverInfo.version == "0.1.0", "server version")
    await client.send_ping()

    tools = (await client.list_tools()).tools
    require([tool.name for tool in tools] == ["pr_status"], "tool inventory")
    tool = tools[0]
    require(tool.annotations.readOnlyHint is True, "read-only annotation")
    require(tool.annotations.openWorldHint is True, "open-world annotation")
    schema = tool.inputSchema
    require(set(schema["required"]) == {"owner", "repo", "number"}, "required")
    require(schema["additionalProperties"] is False, "additional properties")


async def check_tool(client, args, label, failed):
    response = await client.call_tool("pr_status", args)
    actual = response.model_dump(by_alias=True, exclude_none=True)
    expected = {
        "content": [{"type": "text", "text": label}],
        "isError": failed,
    }
    require(actual == expected, f"unexpected tool result: {actual!r}")
    return actual


def stage_test(path, response):
    path.chmod(0o755)

    for name in ("server.py", "policy.py"):
        source = BASE / name
        require(
            (SDK / name).read_bytes() == source.read_bytes(),
            f"stale SDK stage: {name}",
        )
        shutil.copyfile(source, path / name)
        (path / name).chmod(0o644)

    offline = path / "bazel-bin" / "exchange"
    offline.mkdir(parents=True)
    (path / "bazel-bin").chmod(0o755)
    offline.chmod(0o755)

    for source, target in (
        (SDK / "offline", offline / "offline"),
        (SDK / "pr-render", path / "pr-render"),
        (BASE / "tests" / "offline-live.sh", path / "pr-live"),
    ):
        shutil.copyfile(source, target)
        target.chmod(0o755)

    fixture = path / "response.bin"
    fixture.write_bytes(response)
    fixture.chmod(0o644)


async def scenario(image, response, cases, *, unknown=False):
    with tempfile.TemporaryDirectory(dir=BASE / ".local") as folder:
        path = Path(folder)
        stage_test(path, response)

        async with (
            asyncio.timeout(90),
            stdio_client(params(path, image)) as (reader, writer),
            ClientSession(reader, writer) as client,
        ):
            await initialize(client)
            results = []
            for args, label, failed in cases:
                results.append(await check_tool(client, args, label, failed))

            if unknown:
                try:
                    await client.call_tool("write_pr", {})
                except McpError as exc:
                    require(exc.error.code == -32602, "wrong unknown-tool error")
                else:
                    raise AssertionError("unlisted tool accepted")

            await client.send_ping()
            return results


def synthetic_open():
    raw = (FIXTURES / "pr8.bin").read_bytes()
    body = raw.partition(b"\r\n\r\n")[2]
    doc = json.loads(body)
    doc.update(state="open", merged=False, merged_at=None)
    payload = json.dumps(
        doc, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return (
        b"HTTP/1.1 200 Synthetic\r\nContent-Length: "
        + str(len(payload)).encode("ascii")
        + b"\r\n\r\n"
        + payload
    )


async def demo(image):
    invalid = [
        {**PR8, "owner": "bad/name"},
        {**PR8, "repo": ".."},
        {**PR8, "number": 0},
        {**PR8, "number": "8"},
        {**PR8, "number": True},
        {**PR8, "extra": "NO_ECHO"},
        {"snapshot": "awesome-8"},
    ]

    await scenario(
        image,
        (FIXTURES / "pr8.bin").read_bytes(),
        [
            (PR8, "merged", False),
            (PR14, "unavailable", True),
            *((args, "invalid_arguments", True) for args in invalid),
        ],
        unknown=True,
    )

    await scenario(
        image,
        (FIXTURES / "pr14.bin").read_bytes(),
        [(PR14, "closed_unmerged", False)],
    )

    await scenario(
        image,
        synthetic_open(),
        [(PR8, "open", False)],
    )

    await scenario(
        image,
        (FIXTURES / "missing.bin").read_bytes(),
        [(MISSING, "not_found", True)],
    )

    await scenario(
        image,
        (FIXTURES / "synthetic-pr8-403-zero.bin").read_bytes(),
        [(PR8, "rate_limited", True)],
    )

    await scenario(
        image,
        (FIXTURES / "synthetic-pr8-500.bin").read_bytes(),
        [(PR8, "unavailable", True)],
    )

    print("Official SDK offline integration complete.")


if __name__ == "__main__":
    if len(sys.argv) > 2:
        raise SystemExit("usage: demo.py [pinned-image]")
    asyncio.run(demo(local_image(sys.argv[1] if len(sys.argv) == 2 else None)))
