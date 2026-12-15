import { createHash } from "node:crypto";
import { mkdir } from "node:fs/promises";
import { basename, dirname, extname } from "node:path";
import { writeFile } from "node:fs/promises";

import type { Artifact, Kind } from "./artifact.js";
import { OPS, PARAMS } from "./ops.js";
import type {
  BlurBackgroundParams,
  EraseParams,
  EraseVideoParams,
  ExpandParams,
  IncreaseResolutionParams,
  RemoveBackgroundParams,
  RemoveVideoBackgroundParams,
  ReplaceBackgroundParams,
  TextToImageParams,
  VirtualTryonParams,
} from "./params.js";
import { Executor, type Driver } from "./executor.js";
import { makeProgress, type Progress } from "./progress.js";

/** An immutable node in the content-addressed DAG. Building a chain constructs these; nothing
 * runs until a terminal (`collect`/`export`). */
export interface Node {
  op: string;
  params: Record<string, unknown>;
  bindings: Record<string, Node>; // slot -> parent node
  seed?: number | null; // sent on the wire when set
  nonce?: number | null; // per-branch fan-out variant; NEVER sent
  drop?: string[]; // carried params to suppress
  srcKind?: Kind; // a source carries its own kind
}

export function nodeKind(n: Node): Kind {
  if (n.op === "source") return n.srcKind ?? "image";
  const op = OPS[n.op];
  if (!op) throw new Error(`unknown op '${n.op}'`);
  return op.out;
}

/** Content hash — identical sub-pipelines share a key and run once. */
export function nodeKey(n: Node): string {
  const h = createHash("sha256");
  h.update(n.op);
  const params = Object.keys(n.params)
    .sort()
    .map((k) => [k, n.params[k]]);
  h.update(JSON.stringify(params));
  h.update(String(n.seed ?? null));
  h.update(String(n.nonce ?? null));
  h.update(JSON.stringify((n.drop ?? []).slice().sort()));
  h.update(String(n.srcKind ?? ""));
  for (const slot of Object.keys(n.bindings).sort()) {
    h.update(slot);
    h.update(nodeKey(n.bindings[slot]!));
  }
  return h.digest("hex").slice(0, 16);
}

type Slot = Workflow | "self";

/** Handle to the current frontier of the graph (one node, or a fan-out collection). */
export class Workflow {
  constructor(
    private readonly nodes: Node[],
    private readonly driver: Driver,
  ) {}

  get _nodes(): Node[] {
    return this.nodes;
  }
  get _driver(): Driver {
    return this.driver;
  }

  static fromUrl(url: string, driver: Driver, kind: Kind = "image"): Workflow {
    return new Workflow([{ op: "source", params: { url }, bindings: {}, srcKind: kind }], driver);
  }

  static generate(driver: Driver, params: TextToImageParams = {}): Workflow {
    return new Workflow([{ op: "text_to_image", params: { ...params }, bindings: {} }], driver);
  }

  // --- single-input ops ---
  removeBackground(params: RemoveBackgroundParams = {}): Workflow {
    return this.apply("remove_background", params, { image: "self" });
  }
  expand(params: ExpandParams = {}): Workflow {
    return this.apply("expand_image", params, { image: "self" });
  }
  blurBackground(params: BlurBackgroundParams = {}): Workflow {
    return this.apply("blur_background", params, { image: "self" });
  }
  increaseResolution(params: IncreaseResolutionParams = {}): Workflow {
    return this.apply("increase_resolution", params, { image: "self" });
  }
  replaceBackground(params: ReplaceBackgroundParams = {}): Workflow {
    return this.apply("replace_background", params, { image: "self" });
  }
  /** @deprecated The 0.1.0 name of {@link Workflow.replaceBackground}; builds the same node. */
  generateBackground(params: ReplaceBackgroundParams = {}): Workflow {
    return this.replaceBackground(params);
  }

  // --- multi-input ops ---
  virtualTryon(garment: Workflow, params: VirtualTryonParams = {}): Workflow {
    return this.apply("virtual_tryon", params, { model: "self", garment });
  }
  erase(mask: Workflow, params: EraseParams = {}): Workflow {
    return this.apply("erase_from_image", params, { image: "self", mask });
  }

  // --- video ops ---
  removeVideoBackground(params: RemoveVideoBackgroundParams = {}): Workflow {
    return this.apply("remove_video_background", params, { video: "self" });
  }
  eraseVideo(mask: Workflow, params: EraseVideoParams = {}): Workflow {
    return this.apply("erase_from_video", params, { video: "self", mask });
  }

  // --- seed control ---
  withSeed(seed: number): Workflow {
    return new Workflow(
      this.nodes.map((n) => ({ ...n, seed })),
      this.driver,
    );
  }
  freshSeed(): Workflow {
    return new Workflow(
      this.nodes.map((n) => ({ ...n, seed: null, drop: [...(n.drop ?? []), "seed"] })),
      this.driver,
    );
  }

  // --- fan-out ---
  times(n: number, opts: { seed?: "default" | "random" | number[] } = {}): Workflow {
    const mode = opts.seed ?? "default";
    let seeds: (number | null)[];
    if (Array.isArray(mode)) {
      if (mode.length !== n) throw new Error(`times(${n}) needs ${n} seeds, got ${mode.length}`);
      seeds = mode;
    } else if (mode === "random") {
      seeds = Array.from({ length: n }, () => Math.floor(Math.random() * 2 ** 31));
    } else {
      seeds = Array.from({ length: n }, () => null);
    }
    const out: Node[] = [];
    for (const b of this.nodes) {
      for (let i = 0; i < n; i++) out.push({ ...b, seed: seeds[i], nonce: i });
    }
    return new Workflow(out, this.driver);
  }

  // --- inspection ---
  help(): string {
    const ops = [...new Set(this.nodes.map((n) => n.op))];
    const text = ops.map((op) => describe(op)).join("\n");
    console.log(text);
    return text;
  }

  /** Pretty-print the DAG as a vertical flow (sources at top, outputs at bottom), without running. */
  plan(): string {
    const order: Node[] = [];
    const seen = new Set<string>();
    const walk = (n: Node) => {
      const k = nodeKey(n);
      if (seen.has(k)) return;
      seen.add(k);
      for (const slot of Object.keys(n.bindings)) walk(n.bindings[slot]!);
      order.push(n);
    };
    for (const n of this.nodes) walk(n);

    const children = new Map<string, [string, Node][]>();
    for (const n of order) {
      for (const [slot, p] of Object.entries(n.bindings)) {
        const k = nodeKey(p);
        (children.get(k) ?? children.set(k, []).get(k)!).push([slot, n]);
      }
    }
    const outKeys = new Set(this.nodes.map(nodeKey));
    const ops = order.filter((n) => n.op !== "source").length;
    const outs = this.nodes.length;
    const lines = [
      `Workflow · ${outs} output${outs === 1 ? "" : "s"} · ${ops} op${ops === 1 ? "" : "s"}`,
      "",
    ];
    const printed = new Set<string>();
    const glyph = (n: Node) => (outKeys.has(nodeKey(n)) ? "◉" : "●");
    const label = (n: Node) => {
      const d = nodeDetail(n);
      return `${n.op}${d ? `   ${d}` : ""}${outKeys.has(nodeKey(n)) ? "   → output" : ""}`;
    };
    const ready = (n: Node): [string, Node][] =>
      (children.get(nodeKey(n)) ?? []).filter(
        ([, c]) =>
          !printed.has(nodeKey(c)) &&
          Object.values(c.bindings).every((p) => printed.has(nodeKey(p))),
      );
    const subtree = (n: Node, prefix: string) => {
      const kids = ready(n);
      if (kids.length === 0) return;
      if (kids.length === 1) {
        const c = kids[0]![1];
        lines.push(`${prefix}│`, `${prefix}▼`, `${prefix}${glyph(c)} ${label(c)}`);
        printed.add(nodeKey(c));
        subtree(c, prefix);
      } else {
        kids.forEach(([, c], i) => {
          const last = i === kids.length - 1;
          lines.push(`${prefix}${last ? "└──▼ " : "├──▼ "}${glyph(c)} ${label(c)}`);
          printed.add(nodeKey(c));
          subtree(c, prefix + (last ? "     " : "│    "));
        });
      }
    };
    for (const root of order) {
      if (Object.keys(root.bindings).length > 0 || printed.has(nodeKey(root))) continue;
      lines.push(`${glyph(root)} ${label(root)}`);
      printed.add(nodeKey(root));
      subtree(root, "");
    }
    const text = lines.join("\n");
    console.log(text);
    return text;
  }

  // --- terminals (all async) ---
  async collect(opts: { progress?: Progress } = {}): Promise<Artifact[]> {
    const { onEvent, close } = makeProgress(opts.progress, countOps(this.nodes));
    try {
      return await new Executor(this.driver, 8, onEvent).run(this.nodes);
    } finally {
      close?.();
    }
  }

  async export(opts: { dist: string; download?: boolean; progress?: Progress }): Promise<string[]> {
    const download = opts.download ?? true;
    const arts = await this.collect({ progress: opts.progress });
    const paths: string[] = [];
    for (let i = 0; i < arts.length; i++) {
      const art = arts[i]!;
      const node = this.nodes[i]!;
      const fId = basename(art.url, extname(art.url)) || nodeKey(node);
      const fields: Record<string, unknown> = {
        ...art.meta,
        f_id: fId,
        index: i,
        op: node.op,
        seed: node.seed ?? "",
      };
      const path = opts.dist.replace(/\{(\w+)\}/g, (_, k: string) => String(fields[k] ?? ""));
      await mkdir(dirname(path) || ".", { recursive: true });
      if (download) await downloadFile(art.url, path);
      paths.push(path);
    }
    return paths;
  }

  // --- internals ---
  private single(): Node {
    if (this.nodes.length !== 1)
      throw new Error("expected a single artifact, got a fan-out collection");
    return this.nodes[0]!;
  }

  private apply(
    op: string,
    params: Record<string, unknown>,
    slots: Record<string, Slot>,
  ): Workflow {
    const sig = OPS[op];
    if (!sig) throw new Error(`unknown op '${op}'`);
    const accepted = PARAMS[op] ?? new Set<string>();
    const unknown = Object.keys(params).filter((k) => !accepted.has(k));
    if (unknown.length > 0) {
      const list = [...accepted].sort().join(", ") || "(none)";
      throw new Error(
        `${op}() got unexpected param(s) ${JSON.stringify(unknown)}. Accepted params: ${list}. ` +
          `(image/mask/video inputs are passed by chaining, not as params.)`,
      );
    }
    const newNodes = this.nodes.map((n) => {
      const bindings: Record<string, Node> = {};
      for (const [slot, src] of Object.entries(slots)) {
        const want = sig.inputs[slot]!;
        const parent = src === "self" ? n : src.single();
        const got = nodeKind(parent);
        if (got !== want.kind)
          throw new Error(`${op}.${slot} expects a '${want.kind}', got a '${got}'`);
        bindings[slot] = parent;
      }
      return { op, params: { ...params }, bindings };
    });
    return new Workflow(newNodes, this.driver);
  }
}

/** Combine independent workflows so a SINGLE run resolves them together (cross-branch dedupe). */
export function batch(...workflows: Workflow[]): Workflow {
  if (workflows.length === 0) throw new Error("batch() needs at least one workflow");
  const driver = workflows[0]!._driver;
  if (workflows.some((w) => w._driver !== driver))
    throw new Error("batch() workflows must share the same client");
  return new Workflow(
    workflows.flatMap((w) => w._nodes),
    driver,
  );
}

/** One summary of an op's required inputs and accepted params. */
export function describe(op: string): string {
  const sig = OPS[op];
  if (!sig) throw new Error(`unknown op '${op}'`);
  const inputs = Object.entries(sig.inputs)
    .map(([slot, s]) => `${slot} (${s.kind})`)
    .join(", ");
  const params = [...(PARAMS[op] ?? [])].sort().join(", ");
  return `${op}  →  ${sig.out}\n    inputs: ${inputs || "(none)"}\n    params: ${params || "(none)"}`;
}

function countOps(nodes: Node[]): number {
  const seen = new Set<string>();
  let ops = 0;
  const walk = (n: Node) => {
    const k = nodeKey(n);
    if (seen.has(k)) return;
    seen.add(k);
    if (n.op !== "source") ops++;
    for (const slot of Object.keys(n.bindings)) walk(n.bindings[slot]!);
  };
  for (const n of nodes) walk(n);
  return ops;
}

function shortUrl(url: string, limit = 54): string {
  return url.length <= limit ? url : "…" + url.slice(-(limit - 1));
}

function nodeDetail(n: Node): string {
  const bits: string[] = [];
  if (n.op === "source") {
    if (typeof n.params.url === "string") bits.push(shortUrl(n.params.url));
  } else {
    for (const [k, v] of Object.entries(n.params)) {
      let text = typeof v === "string" ? v : JSON.stringify(v);
      if (typeof v === "string" && text.length > 40) text = text.slice(0, 37) + "…";
      bits.push(`${k}=${text}`);
    }
  }
  if (n.seed != null) bits.push(`seed=${n.seed}`);
  if ((n.drop ?? []).includes("seed")) bits.push("seed=fresh");
  if (n.nonce != null) bits.push(`#${n.nonce}`);
  return bits.join("  ");
}

async function downloadFile(url: string, path: string): Promise<void> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`download failed (${res.status}) for ${url}`);
  const buf = Buffer.from(await res.arrayBuffer());
  await writeFile(path, buf);
}
