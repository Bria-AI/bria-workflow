import type { BriaClient } from "@bria-ai/client";

import type { Driver } from "../executor.js";

/** op -> v2 endpoint path. Verified against the v2 OpenAPI specs
 * (docs.bria.ai/_bundle/{image-editing,image-generation,video-editing,product-shot-editing}.yaml). */
export const ENDPOINTS: Record<string, string> = {
  text_to_image: "image/generate",
  remove_background: "image/edit/remove_background",
  expand_image: "image/edit/expand",
  blur_background: "image/edit/blur_background",
  increase_resolution: "image/edit/increase_resolution",
  generate_background: "image/edit/replace_background",
  erase_from_image: "image/edit/erase",
  virtual_tryon: "image/edit/product/virtual-tryon",
  remove_video_background: "video/edit/remove_background",
  erase_from_video: "video/edit/erase",
};

/** Binds the workflow executor to the real `@bria-ai/client`. Always submit + poll. */
export class BriaAdapter implements Driver {
  constructor(
    private readonly client: BriaClient,
    private readonly opts: { interval?: number; timeout?: number } = {},
  ) {}

  async runOp(op: string, payload: Record<string, unknown>): Promise<Record<string, unknown>> {
    const endpoint = ENDPOINTS[op];
    if (!endpoint) throw new Error(`no Bria endpoint mapped for op '${op}'`);
    const submitted = await this.client.submit(endpoint, payload, { raiseForStatus: true });
    const final = await this.client.poll(submitted.requestId, {
      interval: this.opts.interval ?? 1,
      timeout: this.opts.timeout ?? 300,
      raiseForStatus: true,
    });
    return (final.result ?? {}) as Record<string, unknown>;
  }
}
