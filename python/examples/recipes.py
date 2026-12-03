"""Usage recipes for bria-workflow (runnable).

    uv run python examples/recipes.py            # plans every recipe (no API calls)
    uv run python examples/recipes.py --run      # also runs the cheap ones for real

Reads BRIA_API_TOKEN from a local .env (see .env.example). Each recipe returns an
unexecuted Workflow so you can .plan() it (free) or .aexport()/.collect() it (spends).
"""

from __future__ import annotations

import asyncio
import sys

from dotenv import load_dotenv

from bria_workflow import batch, connect

load_dotenv()

SUN = "https://bria-test-images.s3.us-east-1.amazonaws.com/sun-example.png"
MODEL = "https://bria-test-images.s3.us-east-1.amazonaws.com/sun-example.png"  # placeholder
GARMENT = "https://bria-test-images.s3.us-east-1.amazonaws.com/sun-example.png"  # placeholder


# --- recipes: each returns a Workflow you can plan() or run ---------------


def product_hero(wf, url=SUN):
    """Cut the product out, drop it on a studio background, upscale."""
    return wf.source(url).remove_background().generate_background(prompt="on marble, soft studio light").increase_resolution()


def ab_backgrounds(wf, url=SUN):
    """Two background options from ONE cutout (shared step runs once)."""
    cut = wf.source(url).remove_background()
    return batch(
        cut.generate_background(prompt="marble studio"),
        cut.generate_background(prompt="city sidewalk at golden hour"),
    )


def variations(wf, prompt="a red leather sneaker, product shot"):
    """Four different generations (fresh API seed per branch), run concurrently."""
    return wf.generate(prompt=prompt).times(4)


def packshot_ratios(wf, url=SUN):
    """Same cutout expanded to several aspect ratios in one run."""
    cut = wf.source(url).remove_background()
    return batch(
        cut.expand(aspect_ratio="1:1"),
        cut.expand(aspect_ratio="16:9"),
        cut.expand(aspect_ratio="4:5"),
    )


def try_on(wf, model=MODEL, garment=GARMENT):
    """Virtual try-on: a two-input merge (person + garment)."""
    g = wf.source(garment).remove_background()
    return wf.source(model).virtual_tryon(garment=g)


RECIPES = {
    "product_hero": product_hero,
    "ab_backgrounds": ab_backgrounds,
    "variations": variations,
    "packshot_ratios": packshot_ratios,
    "try_on": try_on,
}


async def main(run: bool = False):
    wf = connect()

    for name, build in RECIPES.items():
        print(f"\n===== {name} =====")
        build(wf).plan()  # free: shows the DAG, no API call

    if run:
        print("\n===== running product_hero for real =====")
        paths = await product_hero(wf).aexport("out/{f_id}.png", progress=True)
        print("wrote:", paths)

        print("\n===== reproducible: capture the seed it used =====")
        arts = await wf.generate(prompt="hero shot").collect(progress=True)
        print("seed used:", arts[0].get("seed"), "-> rerun with .with_seed(that)")


if __name__ == "__main__":
    asyncio.run(main(run="--run" in sys.argv))
