import type { Artifact } from "./artifact.js";
import { OPS } from "./ops.js";
import { type Node, nodeKey, nodeKind } from "./graph.js";

/** The dependency the executor runs against: one call per op. The Bria adapter implements it
 * via submit + poll. Keeping it an interface keeps the executor client-agnostic. */
export interface Driver {
  runOp(op: string, payload: Record<string, unknown>): Promise<Record<string, unknown>>;
}

export type ProgressEvent = "start" | "done" | "error";
export type OnEvent = (state: ProgressEvent, node: Node) => void;

/** Runs the DAG: independent branches concurrently (bounded), identical sub-pipelines once. */
export class Executor {
  private readonly cache = new Map<string, Promise<Artifact>>();
  private readonly sem: Semaphore;

  constructor(
    private readonly driver: Driver,
    concurrency = 8,
    private readonly onEvent?: OnEvent,
  ) {
    this.sem = new Semaphore(concurrency);
  }

  run(frontier: Node[]): Promise<Artifact[]> {
    return Promise.all(frontier.map((n) => this.resolve(n)));
  }

  private resolve(node: Node): Promise<Artifact> {
    const key = nodeKey(node);
    const cached = this.cache.get(key);
    if (cached) return cached;
    const p = this.runNode(node);
    this.cache.set(key, p);
    return p;
  }

  private async runNode(node: Node): Promise<Artifact> {
    const resolved: Record<string, Artifact> = {};
    await Promise.all(
      Object.entries(node.bindings).map(async ([slot, parent]) => {
        resolved[slot] = await this.resolve(parent);
      }),
    );
    if (node.op === "source")
      return { kind: nodeKind(node), url: String(node.params.url), meta: {} };

    await this.sem.acquire();
    try {
      this.onEvent?.("start", node);
      const payload = buildPayload(node, resolved);
      const result = await this.driver.runOp(node.op, payload);
      const art = normalize(node, result);
      this.onEvent?.("done", node);
      return art;
    } catch (err) {
      this.onEvent?.("error", node);
      throw err;
    } finally {
      this.sem.release();
    }
  }
}

function buildPayload(node: Node, resolved: Record<string, Artifact>): Record<string, unknown> {
  const sig = OPS[node.op]!;
  const p: Record<string, unknown> = { ...node.params };
  if (node.seed != null) p.seed = node.seed; // explicit pin wins
  // Carry passable params (e.g. seed) from the input's result by default.
  for (const field of sig.carry) {
    if (field in p || (node.drop ?? []).includes(field)) continue;
    for (const art of Object.values(resolved)) {
      const v = art.meta[field];
      if (v != null) {
        p[field] = v;
        break;
      }
    }
  }
  for (const [slot, art] of Object.entries(resolved)) {
    const spec = sig.inputs[slot]!;
    p[spec.field] = spec.asList ? [art.url] : art.url; // URL only; meta does not ride along
  }
  return p;
}

function normalize(node: Node, result: Record<string, unknown>): Artifact {
  let url: string | undefined;
  for (const key of ["result_url", "url", "image_url", "video_url", "result"]) {
    const v = result[key];
    if (typeof v === "string" && v.startsWith("http")) {
      url = v;
      break;
    }
  }
  if (!url) {
    const urls = result.urls;
    if (Array.isArray(urls) && typeof urls[0] === "string") url = urls[0];
  }
  if (!url) {
    for (const v of Object.values(result)) {
      if (typeof v === "string" && v.startsWith("http")) {
        url = v;
        break;
      }
    }
  }
  if (!url) throw new Error(`${node.op}: could not find a result URL in ${JSON.stringify(result)}`);
  const meta: Record<string, unknown> = {};
  for (const key of ["seed", "width", "height", "model_version"]) {
    if (key in result) meta[key] = result[key];
  }
  return { kind: nodeKind(node), url, meta };
}

/** A minimal async semaphore bounding concurrent API calls. */
class Semaphore {
  private permits: number;
  private readonly waiters: (() => void)[] = [];

  constructor(permits: number) {
    this.permits = permits;
  }

  async acquire(): Promise<void> {
    if (this.permits > 0) {
      this.permits--;
      return;
    }
    await new Promise<void>((resolve) => this.waiters.push(resolve));
  }

  release(): void {
    const next = this.waiters.shift();
    if (next) next();
    else this.permits++;
  }
}
