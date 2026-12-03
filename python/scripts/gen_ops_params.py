"""Regenerate the per-op accepted-param sets from the Bria v2 OpenAPI specs.

    uv run python scripts/gen_ops_params.py

Prints a PARAMS dict you can paste into src/bria_workflow/ops.py. Keeps the param
registry honest against the live specs instead of hand-maintained drift.

Needs: pyyaml (a dev dep) and network access to docs.bria.ai.
"""

from __future__ import annotations

import urllib.request

import yaml

BASE = "https://docs.bria.ai/_bundle"
# op -> (spec file, path within that spec)
OP_SPEC = {
    "text_to_image": ("image-generation", "/image/generate"),
    "remove_background": ("image-editing", "/remove_background"),
    "expand_image": ("image-editing", "/expand"),
    "blur_background": ("image-editing", "/blur_background"),
    "increase_resolution": ("image-editing", "/increase_resolution"),
    "generate_background": ("image-editing", "/replace_background"),
    "erase_from_image": ("image-editing", "/erase"),
    "virtual_tryon": ("product-shot-editing", "/image/edit/product/virtual-tryon"),
    "remove_video_background": ("video-editing", "/remove_background"),
    "erase_from_video": ("video-editing", "/erase"),
}
SLOTS = {"image", "mask", "video", "person_image", "garment_images", "images"}
INFRA = {"sync", "webhook_url"}


def load(spec: str) -> dict:
    with urllib.request.urlopen(f"{BASE}/{spec}.yaml") as r:  # noqa: S310
        return yaml.safe_load(r.read())


def main() -> None:
    specs = {s: load(s) for s in {v[0] for v in OP_SPEC.values()}}
    print("PARAMS: dict[str, frozenset] = {")
    for op, (spec, path) in OP_SPEC.items():
        post = specs[spec]["paths"].get(path, {}).get("post", {})
        try:
            props = post["requestBody"]["content"]["application/json"]["schema"]["properties"]
        except Exception:
            props = {}
        params = sorted(p for p in props if p not in SLOTS and p not in INFRA)
        print(f'    "{op}": frozenset({params!r}),')
    print("}")


if __name__ == "__main__":
    main()
