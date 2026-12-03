# Bria Workflow

A lazy, chainable **graph (DAG)** over the Bria.ai SDKs. Describe an image/video pipeline as
a fluent chain; it builds an immutable graph and runs it — concurrent, de-duplicated,
type-checked, and with the seed flowing through — all over the existing Bria client
([`bria-client`](https://github.com/Bria-AI/bria-client)), which it wraps without changing.

```python
# Python
from bria_workflow import connect
wf = connect()
await (wf.source(product_url)
         .remove_background()
         .generate_background(prompt="on marble, soft studio light")
         .increase_resolution()
         .aexport("out/hero_{f_id}.png", progress=True))
```

```ts
// TypeScript
import { connect } from "@bria-ai/workflow";
const wf = connect();
await wf
  .source(productUrl)
  .removeBackground()
  .generateBackground({ prompt: "on marble, soft studio light" })
  .increaseResolution()
  .export({ dist: "out/hero_{f_id}.png", progress: true });
```

## Packages

```
python/            → bria-workflow        (Python package)
typescript/        → @bria-ai/workflow    (TypeScript package)
```

The two SDKs are hand-written and deliberately mirror each other (same graph semantics, edge
contract, op/endpoint tables, and behavior). See each package's README for the full guide:
[`python/README.md`](python/README.md), [`typescript/README.md`](typescript/README.md).

## Quick start

```bash
# Python
cd python && uv sync && uv run pytest

# TypeScript
cd typescript && npm ci && npm test
```

## License

[MIT](LICENSE)
