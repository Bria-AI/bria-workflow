"""Demo against the real Bria API (async submit + poll).

Reads BRIA_API_TOKEN from a local .env (see .env.example):

    uv run python examples/demo.py

`connect()` wraps a BriaAsyncClient and always uses submit + poll. Only
`remove_background` is a verified endpoint mapping; the fan-out / merge examples
at the bottom use ops whose endpoints are still best-guess in adapters/bria.py,
so they're left commented until you've verified those endpoints.
"""

from __future__ import annotations

import asyncio

from dotenv import load_dotenv

from bria_workflow import connect

load_dotenv()

SUN = "https://bria-test-images.s3.us-east-1.amazonaws.com/sun-example.png"


async def main():
    wf = connect()

    # 1) Preview the DAG (no API call), then run it.
    print("# pipeline")
    chain = wf.source(SUN).remove_background()
    chain.plan()
    paths = await chain.aexport("out/{f_id}.png")
    print("ran ->", paths)

    # 2) Build-time type safety (NO API call): an image can't feed a video op.
    print("\n# build-time type check")
    try:
        wf.source(SUN).remove_background().remove_video_background()
    except TypeError as e:
        print("rejected:", e)

    # 3) Fan-out & merge run the same way once their endpoints are verified:
    # await wf.source(SUN).remove_background().times(3).aexport("out/cut_{index}.png")
    # garment = wf.source(SUN).remove_background()
    # await wf.source(SUN).virtual_tryon(garment=garment).aexport("out/{f_id}.png")


if __name__ == "__main__":
    asyncio.run(main())
