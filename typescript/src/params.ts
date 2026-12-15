/** Typed per-op params for editor autocomplete (names AND allowed values). Keys are the real
 * v2 payload fields (snake_case, matching @bria-ai/client). Generated from the v2 OpenAPI specs.
 *
 * These are `type` aliases (not interfaces) so they stay assignable to `Record<string, unknown>`. */

export type AspectRatio = "1:1" | "2:3" | "3:2" | "3:4" | "4:3" | "4:5" | "5:4" | "9:16" | "16:9";
export type OutputType = "png" | "jpeg";
export type VideoCodec =
  | "mp4_h264"
  | "mp4_h265"
  | "webm_vp9"
  | "mov_h265"
  | "mov_proresks"
  | "mkv_h264"
  | "mkv_h265"
  | "mkv_vp9"
  | "gif";

type Moderation = {
  prompt_content_moderation?: boolean;
  visual_input_content_moderation?: boolean;
  visual_output_content_moderation?: boolean;
};

export type TextToImageParams = Moderation & {
  prompt?: string;
  structured_prompt?: string;
  resolution?: "1MP" | "4MP";
  aspect_ratio?: AspectRatio;
  seed?: number;
  output_type?: OutputType;
  ip_signal?: boolean;
};

export type RemoveBackgroundParams = Moderation & {
  prompt?: string;
  preserve_alpha?: boolean;
};

export type ExpandParams = Moderation & {
  aspect_ratio?: AspectRatio;
  canvas_size?: number[];
  original_image_size?: number[];
  original_image_location?: number[];
  prompt?: string;
  seed?: number;
  negative_prompt?: string;
  preserve_alpha?: boolean;
};

export type BlurBackgroundParams = Moderation & {
  scale?: number;
  preserve_alpha?: boolean;
};

export type IncreaseResolutionParams = Moderation & {
  preserve_alpha?: boolean;
  preserve_color?: boolean;
  desired_increase?: number;
};

export type ReplaceBackgroundParams = Moderation & {
  mode?: "base" | "high_control" | "fast";
  ref_images?: string[];
  enhance_ref_images?: boolean;
  prompt?: string;
  refine_prompt?: boolean;
  negative_prompt?: string;
  original_quality?: boolean;
  force_background_detection?: boolean;
  seed?: number;
};

/** @deprecated The 0.1.0 name of {@link ReplaceBackgroundParams}. */
export type GenerateBackgroundParams = ReplaceBackgroundParams;

export type EraseParams = Moderation & {
  mask_type?: "manual" | "automatic";
  composite?: boolean;
  preserve_alpha?: boolean;
};

export type VirtualTryonParams = Moderation & {
  instruction?: string;
  aspect_ratio?: AspectRatio;
  seed?: number;
  output_type?: OutputType;
};

export type RemoveVideoBackgroundParams = {
  background_color?:
    | "Transparent"
    | "Black"
    | "White"
    | "Gray"
    | "Red"
    | "Green"
    | "Blue"
    | "Yellow"
    | "Cyan"
    | "Magenta"
    | "Orange";
  auto_zoom?: boolean;
  output_container_and_codec?: VideoCodec;
  preserve_audio?: boolean;
  spill_suppression?: number;
};

export type EraseVideoParams = {
  preserve_audio?: boolean;
  auto_trim?: boolean;
  output_container_and_codec?: VideoCodec;
};
