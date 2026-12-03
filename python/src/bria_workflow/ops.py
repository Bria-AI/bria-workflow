"""The op registry -- the ONLY place that knows wire field names.

Each op declares its input *slots* (logical name -> the wire field *that* op
expects, plus the kind it accepts) and the kind it produces. Rename a field,
add a mask input, or add an endpoint, and you touch one row here -- never the
builder, the executor, or any call site.

This table is small and hand-written in the prototype; in the real client it can
be generated from the OpenAPI spec, since every op is uniform (image(s) in ->
image out).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Op:
    # slot -> (wire_field, accepted_kind) or (wire_field, accepted_kind, as_list).
    # This is the ONLY place that knows how a producer's URL becomes a particular
    # consumer's input field. as_list=True wraps the URL in a 1-element array (some
    # v2 fields, e.g. virtual-tryon's garment_images, take an array).
    inputs: dict[str, tuple] = field(default_factory=dict)
    out: str = "image"  # kind this op produces
    multi: bool = False  # produces N artifacts (num_results / t2i)
    # Passthrough params this op accepts that are auto-carried from the input's result
    # (by default) -- e.g. {"seed"}. Only fields the upstream result actually reports
    # (seed, ...) ever flow. Verified against the v2 request schemas.
    carry: frozenset = frozenset()


# Slot names are the builder's vocabulary; the tuple's first element is the exact
# field the Bria v2 endpoint wants. Fields below are verified against the v2
# OpenAPI specs (docs.bria.ai/_bundle/*.yaml). Endpoint paths live in adapters/bria.py.
OPS: dict[str, Op] = {
    "source": Op({}, "image"),
    "text_to_image": Op({}, "image"),  # image/generate -> single result
    "remove_background": Op({"image": ("image", "image")}, "image"),
    "expand_image": Op({"image": ("image", "image")}, "image", carry=frozenset({"seed"})),
    "blur_background": Op({"image": ("image", "image")}, "image"),
    "increase_resolution": Op({"image": ("image", "image")}, "image"),
    "generate_background": Op(
        {"image": ("image", "image")},
        "image",  # replace_background (prompt=param)
        carry=frozenset({"seed"}),
    ),
    "erase_from_image": Op({"image": ("image", "image"), "mask": ("mask", "mask")}, "image"),  # erase: image*, mask*
    "virtual_tryon": Op(
        {
            "model": ("person_image", "image"),  # product/virtual-tryon
            "garment": ("garment_images", "image", True),
        },
        "image",  # garment_images is an array
        carry=frozenset({"seed"}),
    ),
    # video ops: inputs/outputs of kind "video" -> cannot be fed an "image" node:
    "remove_video_background": Op({"video": ("video", "video")}, "video"),
    "erase_from_video": Op({"video": ("video", "video"), "mask": ("mask", "video")}, "video"),  # video erase: video*, mask* (required)
}


# Accepted keyword params per op (the request fields minus the image/mask/video slots
# and the infra fields the workflow manages, sync/webhook_url). Used to validate
# **kwargs at BUILD time so typos/unknown params are caught before you run.
# Generated from the v2 OpenAPI specs -- regenerate with scripts/gen_ops_params.py.
# Content-moderation / infra flags every op also accepts; folded in to each set below.
_MOD = frozenset(
    {
        "prompt_content_moderation",
        "visual_input_content_moderation",
        "visual_output_content_moderation",
    }
)

PARAMS: dict[str, frozenset] = {
    "source": frozenset({"kind"}),
    "text_to_image": _MOD | {"prompt", "structured_prompt", "resolution", "aspect_ratio", "seed", "output_type", "ip_signal"},
    "remove_background": _MOD | {"prompt", "preserve_alpha"},
    "expand_image": _MOD
    | {"aspect_ratio", "canvas_size", "original_image_size", "original_image_location", "prompt", "seed", "negative_prompt", "preserve_alpha"},
    "blur_background": _MOD | {"scale", "preserve_alpha"},
    "increase_resolution": _MOD | {"preserve_alpha", "preserve_color", "desired_increase"},
    "generate_background": _MOD
    | {"mode", "ref_images", "enhance_ref_images", "prompt", "refine_prompt", "negative_prompt", "original_quality", "force_background_detection", "seed"},
    "erase_from_image": _MOD | {"mask_type", "composite", "preserve_alpha"},
    "virtual_tryon": _MOD | {"instruction", "aspect_ratio", "seed", "output_type"},
    "remove_video_background": frozenset({"background_color", "auto_zoom", "output_container_and_codec", "preserve_audio", "spill_suppression"}),
    "erase_from_video": frozenset({"preserve_audio", "auto_trim", "output_container_and_codec"}),
}
