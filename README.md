# Bria Workflow

A lazy, chainable **graph (DAG)** over the Bria.ai Python SDK
([`bria-client`](https://github.com/Bria-AI/bria-client)). Describe an image/video
pipeline as a fluent chain; it builds an immutable graph and runs it — concurrent,
de-duplicated, type-checked, and with the seed flowing through — all over the existing
client, which it wraps without changing.

```python
from bria_workflow import connect

wf = connect()                              # async submit+poll over bria-client
await (wf.source(product_url)
         .remove_background()
         .generate_background(prompt="on marble, soft studio light")
         .increase_resolution()
         .aexport("out/hero_{f_id}.png", progress=True))
```

## Packages

```
python/            → bria-workflow (Python package)
```

See [`python/README.md`](python/README.md) for the full guide, recipes, and design.

## Quick start

```bash
cd python
uv sync
uv run pytest
```

## License

[MIT](LICENSE)
