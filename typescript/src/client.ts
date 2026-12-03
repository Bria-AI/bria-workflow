import { BriaClient, type BriaClientOptions } from "@bria-ai/client";

import type { Kind } from "./artifact.js";
import type { Driver } from "./executor.js";
import { Workflow } from "./graph.js";
import type { TextToImageParams } from "./params.js";
import { BriaAdapter } from "./adapters/bria.js";

/**
 * Entry point. Wraps a driver (the real client, or any `Driver`) and hands it to the workflow
 * handles. The underlying client is never modified.
 */
export class WorkflowClient {
  constructor(private readonly driver: Driver) {}

  source(url: string, kind: Kind = "image"): Workflow {
    return Workflow.fromUrl(url, this.driver, kind);
  }

  generate(params: TextToImageParams = {}): Workflow {
    return Workflow.generate(this.driver, params);
  }
}

/** Build a WorkflowClient wired to the real Bria API (async submit + poll). */
export function connect(
  options: BriaClientOptions & { interval?: number; timeout?: number } = {},
): WorkflowClient {
  const { interval, timeout, ...clientOptions } = options;
  const client = new BriaClient(clientOptions);
  return new WorkflowClient(new BriaAdapter(client, { interval, timeout }));
}
