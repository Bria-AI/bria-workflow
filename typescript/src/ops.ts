import type { Kind } from "./artifact.js";

/** A declared input slot: which wire field it maps to, the kind it accepts, and whether the
 * value is sent as a 1-element array (e.g. virtual-tryon's `garment_images`). */
export interface OpInput {
  field: string;
  kind: Kind;
  asList?: boolean;
}

export interface Op {
  inputs: Record<string, OpInput>;
  out: Kind;
  /** Passable params auto-carried from the input's result when this op accepts them. */
  carry: readonly string[];
}

/** The op registry — the ONLY place wire field names live. Verified against the v2 OpenAPI
 * specs. Endpoint paths live in `adapters/bria.ts`. */
export const OPS: Record<string, Op> = {
  source: { inputs: {}, out: "image", carry: [] },
  text_to_image: { inputs: {}, out: "image", carry: [] },
  remove_background: {
    inputs: { image: { field: "image", kind: "image" } },
    out: "image",
    carry: [],
  },
  expand_image: {
    inputs: { image: { field: "image", kind: "image" } },
    out: "image",
    carry: ["seed"],
  },
  blur_background: {
    inputs: { image: { field: "image", kind: "image" } },
    out: "image",
    carry: [],
  },
  increase_resolution: {
    inputs: { image: { field: "image", kind: "image" } },
    out: "image",
    carry: [],
  },
  generate_background: {
    inputs: { image: { field: "image", kind: "image" } },
    out: "image",
    carry: ["seed"],
  },
  erase_from_image: {
    inputs: { image: { field: "image", kind: "image" }, mask: { field: "mask", kind: "mask" } },
    out: "image",
    carry: [],
  },
  virtual_tryon: {
    inputs: {
      model: { field: "person_image", kind: "image" },
      garment: { field: "garment_images", kind: "image", asList: true },
    },
    out: "image",
    carry: ["seed"],
  },
  remove_video_background: {
    inputs: { video: { field: "video", kind: "video" } },
    out: "video",
    carry: [],
  },
  erase_from_video: {
    inputs: { video: { field: "video", kind: "video" }, mask: { field: "mask", kind: "video" } },
    out: "video",
    carry: [],
  },
};

/** Accepted keyword params per op (request fields minus the slot and infra fields the workflow
 * manages). Used to validate params at BUILD time. Generated from the v2 OpenAPI specs. */
const MOD = [
  "prompt_content_moderation",
  "visual_input_content_moderation",
  "visual_output_content_moderation",
];

export const PARAMS: Record<string, ReadonlySet<string>> = {
  source: new Set(["kind"]),
  text_to_image: new Set([
    ...MOD,
    "prompt",
    "structured_prompt",
    "resolution",
    "aspect_ratio",
    "seed",
    "output_type",
    "ip_signal",
  ]),
  remove_background: new Set([...MOD, "prompt", "preserve_alpha"]),
  expand_image: new Set([
    ...MOD,
    "aspect_ratio",
    "canvas_size",
    "original_image_size",
    "original_image_location",
    "prompt",
    "seed",
    "negative_prompt",
    "preserve_alpha",
  ]),
  blur_background: new Set([...MOD, "scale", "preserve_alpha"]),
  increase_resolution: new Set([...MOD, "preserve_alpha", "preserve_color", "desired_increase"]),
  generate_background: new Set([
    ...MOD,
    "mode",
    "ref_images",
    "enhance_ref_images",
    "prompt",
    "refine_prompt",
    "negative_prompt",
    "original_quality",
    "force_background_detection",
    "seed",
  ]),
  erase_from_image: new Set([...MOD, "mask_type", "composite", "preserve_alpha"]),
  virtual_tryon: new Set([...MOD, "instruction", "aspect_ratio", "seed", "output_type"]),
  remove_video_background: new Set([
    "background_color",
    "auto_zoom",
    "output_container_and_codec",
    "preserve_audio",
    "spill_suppression",
  ]),
  erase_from_video: new Set(["preserve_audio", "auto_trim", "output_container_and_codec"]),
};
