# SPDX-License-Identifier: Apache-2.0
"""Opt-in live smoke test against the staged production server."""

import asyncio
import os
import unittest

from mcp import ClientSession, stdio_client

from demo import PR8, PR14, SERVER, check_tool, initialize, local_image, params

ENABLED = os.environ.get("RATTLE_LIVE_SMOKE") == "1"


@unittest.skipUnless(ENABLED, "set RATTLE_LIVE_SMOKE=1 to enable live GitHub requests")
class LiveSmoke(unittest.TestCase):
    def test_public_examples(self):
        self.assertEqual(
            {path.name for path in SERVER.iterdir()},
            {
                "server.py",
                "policy.py",
                "pr-live",
                "pr-live.verdict.axioms",
                "pr-render",
            },
        )
        self.assertTrue((SERVER / "pr-live").read_bytes().startswith(b"\x7fELF"))
        self.assertTrue((SERVER / "pr-render").read_bytes().startswith(b"\x7fELF"))
        asyncio.run(self.smoke())

    async def smoke(self):
        image = local_image()
        async with (
            asyncio.timeout(90),
            stdio_client(params(SERVER, image, network=True)) as (reader, writer),
            ClientSession(reader, writer) as client,
        ):
            await initialize(client)
            await check_tool(client, PR8, "merged", False)
            await check_tool(client, PR14, "closed_unmerged", False)


if __name__ == "__main__":
    unittest.main()
