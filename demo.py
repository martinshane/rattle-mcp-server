"""An official MCP client; launch the enclosed demo as a networkless subprocess."""

import asyncio
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

from mcp import ClientSession, StdioServerParameters, stdio_client
from mcp.shared.exceptions import McpError

BASE = Path(__file__).resolve().parent
IMAGE = "ghcr.io/martinshane/rattle-toolchain@sha256:31c9d8ccd5b2340cdeeaab08a767a8aa426a063632bd0c123c2c7d358234e137"


def local_image(explicit=None):
    # Registry pull and local OCI import may give the same image different names.
    digest = IMAGE.split("@")[1]
    if explicit is not None and explicit not in (IMAGE, digest):
        raise ValueError("only the pinned image is supported")
    for name in [explicit] if explicit is not None else [IMAGE, digest]:
        if (
            subprocess.run(
                ["docker", "image", "inspect", name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=10,
                check=False,
            ).returncode
            == 0
        ):
            return name
    raise RuntimeError("Load the pinned toolchain image first: " + IMAGE)


def params(path, image, *, profile=False):
    return StdioServerParameters(
        command="docker",
        args=[
            "run",
            "--rm",
            "-i",
            "--platform=linux/amd64",
            "--pull=never",
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--pids-limit=32",
            "--memory=512m",
            "--user=65534:65534",
            "--workdir=/run/demo",
            "--mount",
            f"type=bind,source={path.resolve()},target=/run/demo,readonly",
            image,
            "python3",
            "-BEs",
            "server.py",
            *(["--six-field"] if profile else []),
        ],
    )


async def demo(folder, image, *, profile=False):
    for name in ("server.py", "policy.py", "awesome-8.json", "rattle-14.json"):
        assert (folder / name).read_bytes() == (BASE / name).read_bytes(), "stale demo: run verify.sh"
    files = {
        "server.py",
        "policy.py",
        "awesome-8.json",
        "rattle-14.json",
        "pr-render",
    }
    if profile:
        files.add("pr-project")
    assert {f.name for f in folder.iterdir()} == files
    async with (
        asyncio.timeout(60),
        stdio_client(params(folder, image, profile=profile)) as (reader, writer),
        ClientSession(reader, writer) as client,
    ):
        hello = await client.initialize()
        assert hello.protocolVersion == "2025-11-25"
        await client.send_ping()
        tools = (await client.list_tools()).tools
        assert [tool.name for tool in tools] == ["pr_status"]
        print("mcp", version("mcp"), hello.protocolVersion, "ping ok, tools:", tools[0].name)
        cases = [
            ({"snapshot": "awesome-8"}, "merged", False),
            ({"snapshot": "rattle-14"}, "closed_unmerged", False),
            ({"snapshot": "elsewhere"}, "invalid_snapshot", True),
            ({"snapshot": "awesome-8", "url": "NO_ECHO"}, "invalid_snapshot", True),
            ({"snapshot": "rattle-14", "method": "POST"}, "invalid_snapshot", True),
        ]
        for args, expected, failed in cases:
            reply = await client.call_tool("pr_status", args)
            assert (
                reply.isError is failed and len(reply.content) == 1 and reply.content[0].type == "text"
            ), reply
            assert reply.content[0].text == expected and "NO_ECHO" not in reply.model_dump_json()
            assert not reply.structuredContent
            print(args["snapshot"], sorted(set(args) - {"snapshot"}), "->", expected)
        try:
            await client.call_tool("write_pr", {})
        except McpError as exc:
            assert exc.error.code == -32602
            print("write_pr ->", exc.error.code)
        else:
            raise AssertionError("unlisted tool accepted")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Tests require assertions enabled")
    asyncio.run(demo(BASE / ".local" / "demo", local_image(sys.argv[1] if len(sys.argv) > 1 else None)))
