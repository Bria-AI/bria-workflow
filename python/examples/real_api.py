"""Live example against the real Bria API (async submit + poll).

Prereqs:
    # put BRIA_API_TOKEN=... in a .env file next to pyproject.toml (gitignored),
    # or export it in your shell
    uv sync
    uv run python examples/real_api.py

`connect()` wraps a BriaAsyncClient and ALWAYS uses submit + poll under the hood.
Only `remove_background` is a verified endpoint mapping; others are best-guess in
bria_workflow/adapters/bria.py (ENDPOINTS) and may need adjusting as you test.
"""

from __future__ import annotations

import asyncio

from dotenv import load_dotenv

from bria_workflow import connect

load_dotenv()  # read BRIA_API_TOKEN from a local .env (gitignored)

SUN = "https://bria-test-images.s3.us-east-1.amazonaws.com/sun-example.png"


async def main():
    wf = connect()  # BRIA_API_TOKEN from env; async submit+poll

    chain = wf.source(SUN).remove_background().generate_background(prompt="the beach").blur_background()

    chain.plan()  # SYNC: preview the DAG, no API call, no await

    # LIVE: aexport()/collect() are the async ones (submit + poll + download)
    # paths = await chain.aexport("out/{f_id}.png")
    # print("remove_background ->", paths)

    # Fan-out (each branch submitted + polled concurrently):
    # paths = await wf.source(SUN).remove_background().times(3).aexport("out/cut_{index}.png")
    # print("times(3) ->", paths)


if __name__ == "__main__":
    asyncio.run(main())
