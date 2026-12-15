"""Typed per-op keyword params, for IDE autocomplete via PEP 692 Unpack[TypedDict].

Builder methods take ``**kwargs: Unpack[XxxParams]`` so editors suggest the param
names AND their allowed values (e.g. aspect_ratio). Generated from the v2 OpenAPI
specs; regenerate with scripts/gen_ops_params.py. Runtime validation still lives in
ops.PARAMS -- these types are for the editor.
"""

from __future__ import annotations

from typing import Literal, TypedDict

AspectRatio = Literal["1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9"]
OutputType = Literal["png", "jpeg"]
VideoCodec = Literal[
    "mp4_h264",
    "mp4_h265",
    "webm_vp9",
    "mov_h265",
    "mov_proresks",
    "mkv_h264",
    "mkv_h265",
    "mkv_vp9",
    "gif",
]


class TextToImageParams(TypedDict, total=False):
    structured_prompt: str
    resolution: Literal["1MP", "4MP"]
    aspect_ratio: AspectRatio
    seed: int
    output_type: OutputType
    ip_signal: bool
    prompt_content_moderation: bool
    visual_input_content_moderation: bool
    visual_output_content_moderation: bool


class RemoveBackgroundParams(TypedDict, total=False):
    prompt: str
    preserve_alpha: bool
    visual_input_content_moderation: bool
    visual_output_content_moderation: bool


class ExpandParams(TypedDict, total=False):
    aspect_ratio: AspectRatio
    canvas_size: list
    original_image_size: list
    original_image_location: list
    prompt: str
    prompt_content_moderation: bool
    seed: int
    negative_prompt: str
    preserve_alpha: bool
    visual_input_content_moderation: bool
    visual_output_content_moderation: bool


class BlurBackgroundParams(TypedDict, total=False):
    scale: int
    preserve_alpha: bool
    visual_input_content_moderation: bool
    visual_output_content_moderation: bool


class IncreaseResolutionParams(TypedDict, total=False):
    preserve_alpha: bool
    preserve_color: bool
    desired_increase: int
    visual_input_content_moderation: bool
    visual_output_content_moderation: bool


class ReplaceBackgroundParams(TypedDict, total=False):
    mode: Literal["base", "high_control", "fast"]
    ref_images: str
    enhance_ref_images: bool
    prompt: str
    refine_prompt: bool
    prompt_content_moderation: bool
    negative_prompt: str
    original_quality: bool
    force_background_detection: bool
    visual_output_content_moderation: bool
    seed: int


# 0.1.0 name; removing it breaks imports of bria_workflow.params.GenerateBackgroundParams.
GenerateBackgroundParams = ReplaceBackgroundParams


class EraseParams(TypedDict, total=False):
    mask_type: Literal["manual", "automatic"]
    composite: bool
    preserve_alpha: bool
    visual_input_content_moderation: bool
    visual_output_content_moderation: bool


class VirtualTryonParams(TypedDict, total=False):
    instruction: str
    aspect_ratio: AspectRatio
    seed: int
    output_type: OutputType
    visual_output_content_moderation: bool


class RemoveVideoBackgroundParams(TypedDict, total=False):
    background_color: Literal[
        "Transparent",
        "Black",
        "White",
        "Gray",
        "Red",
        "Green",
        "Blue",
        "Yellow",
        "Cyan",
        "Magenta",
        "Orange",
    ]
    auto_zoom: bool
    output_container_and_codec: VideoCodec
    preserve_audio: bool
    spill_suppression: float


class EraseVideoParams(TypedDict, total=False):
    preserve_audio: bool
    auto_trim: bool
    output_container_and_codec: VideoCodec
