"""Replay the separate six-field path, including its no-fallback control."""

import asyncio
import sys

from challenges import run
from demo import BASE, demo, local_image


async def main():
    image = local_image()
    print("Six-field profile: checked raw JSON projection and result rendering")
    await demo(BASE / ".local" / "profile", image, profile=True)
    await run(image, profile=True)


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Tests require assertions enabled")
    asyncio.run(main())
