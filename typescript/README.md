# @bria-ai/workflow

A lazy, chainable **graph (DAG)** over the Bria.ai TypeScript SDK
([`@bria-ai/client`](https://www.npmjs.com/package/@bria-ai/client)). Describe an
image/video pipeline as a fluent chain; it builds an immutable graph and runs it —
concurrent, de-duplicated, type-checked, with the seed flowing through — all over the
existing client, which it wraps without changing.

```ts
import { connect } from "@bria-ai/workflow";

const wf = connect(); // async submit+poll over @bria-ai/client

await wf
  .source(productUrl)
  .removeBackground()
  .generateBackground({ prompt: "on marble, soft studio light" })
  .increaseResolution()
  .export({ dist: "out/hero_{f_id}.png", progress: true });
```

## Install

```bash
npm install @bria-ai/workflow @bria-ai/client
export BRIA_API_TOKEN=...
```

## Recipes

```ts
// Shared work runs once — one cutout, two backgrounds, in a single concurrent run.
import { batch } from "@bria-ai/workflow";
const cut = wf.source(productUrl).removeBackground();
await batch(
  cut.generateBackground({ prompt: "marble studio" }),
  cut.generateBackground({ prompt: "city sidewalk at golden hour" }),
).export({ dist: "out/{f_id}.png" });

// Fan-out with variety — four different generations, all in flight at once.
await wf
  .generate({ prompt: "a red leather sneaker" })
  .times(4)
  .export({ dist: "out/sneaker_{index}.png" });

// Dry-run — print the DAG with no API call.
wf.source(url).removeBackground().expand({ aspect_ratio: "16:9" }).times(3).plan();
```

## API

- `connect(options?)` → `WorkflowClient` (wraps a `BriaClient`; always submit + poll).
- `wf.source(url, kind?)` / `wf.generate(params?)` → `Workflow`.
- Chain verbs: `removeBackground`, `expand`, `blurBackground`, `increaseResolution`,
  `generateBackground`, `virtualTryon(garment)`, `erase(mask)`, `removeVideoBackground`,
  `eraseVideo(mask)`. Params are typed per op (autocomplete for names and values).
- Seed: carried from the input by default; `withSeed(n)` to pin, `freshSeed()` to opt out.
- Fan-out: `times(n, { seed: "default" | "random" | number[] })`.
- Combine: `batch(...workflows)` for cross-branch dedupe.
- Inspect: `plan()`, `help()`, `describe(op)`.
- Run: `await collect({ progress? })` (returns `Artifact[]`) or
  `await export({ dist, download?, progress? })` (writes files).

## Design

Each op yields a typed `Artifact { kind, url, meta }`; only the URL is piped forward, into a
named declared slot. Wire field names + accepted params live in `ops.ts` / `params.ts`,
verified against the v2 OpenAPI specs. The real client is bound in one adapter
(`adapters/bria.ts`). Mirrors the Python [`bria-workflow`](../python) package.

## Dev

```bash
npm ci
npm run build
npm run typecheck
npm run lint
npm test
```
