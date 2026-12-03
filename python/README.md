# bria-workflow

A lazy, chainable **graph (DAG)** over the Bria v2 API client. You describe a
pipeline; it builds an immutable graph; `.export()` runs it — concurrent,
de-duplicated, and type-checked before a single credit is spent.

```python
from bria_workflow import WorkflowClient

wf = WorkflowClient(bria_client)  # wraps your EXISTING client, unchanged

wf.source("https://.../shoe.jpg").remove_background().expand(aspect_ratio="16:9").blur_background().times(4).export(dist="/out/{f_id}.png")
```

## Recipes

**Product photo pipeline** — cut out, drop on a studio background, upscale, in one chain:

```python
await (
    wf.source(product_url)
    .remove_background()
    .generate_background(prompt="on marble, soft studio light")
    .increase_resolution()
    .aexport("out/hero_{f_id}.png", progress=True)
)
```

**A/B backgrounds, cutout computed once** — `batch` runs them in one pass, so
`remove_background` is shared (one credit) and the two scenes run concurrently:

```python
from bria_workflow import batch

cut = wf.source(product_url).remove_background()
await batch(
    cut.generate_background(prompt="marble studio"),
    cut.generate_background(prompt="city sidewalk at golden hour"),
).aexport("out/{f_id}.png")
```

**N variations of a generation** — `.times(4)` fans out; by default each gets a fresh
API seed, so you get four *different* results (all four in flight at once):

```python
await wf.generate(prompt="a red leather sneaker, product shot").times(4).aexport("out/sneaker_{index}.png")
```

**Reproducible run** — the seed the API chose flows to the next step automatically,
and you can capture it to reproduce later:

```python
arts = await wf.generate(prompt="hero shot").expand(aspect_ratio="16:9").collect()
#  generate's seed auto-carries into expand; grab it to pin a rerun:
seed = arts[0].get("seed")
```

**Virtual try-on** — a two-input merge; each image goes to its own API field:

```python
garment = wf.source(dress_url).remove_background()
await wf.source(model_url).virtual_tryon(garment=garment).aexport("out/look.png")
```

**Masked erase** — remove an object using a mask (its own slot / API field):

```python
mask = wf.source(mask_url)
await wf.source(photo_url).erase(mask=mask).aexport("out/clean.png")
```

**Video** — remove a video's background (async submit + poll, same chain):

```python
await wf.source(video_url, kind="video").remove_video_background().aexport("out/{f_id}.mp4")
```

**Dry-run first** — see the whole DAG and catch mistakes before spending anything:

```python
wf.source(url).remove_background().expand(aspect_ratio="16:9").times(3).plan()
# Workflow · 3 outputs · 4 ops
# ● source   …/url
# │
# ▼
# ● remove_background
# ├──▼ ◉ expand_image   aspect_ratio=16:9  #0   → output
# ├──▼ ◉ expand_image   aspect_ratio=16:9  #1   → output
# └──▼ ◉ expand_image   aspect_ratio=16:9  #2   → output
```

All of the above are runnable in [`examples/recipes.py`](examples/recipes.py)
(`uv run python examples/recipes.py` plans them all for free; add `--run` to execute).

## Why a graph

The Bria op set forces it — a linear pipe cannot express:

- **Merges** — `virtual_tryon(model, garment)`, `erase(image, mask)` take two inputs.
- **Fan-out** — `.times(n)` produces N independent branches (kept distinct by an
  internal nonce so dedupe doesn't collapse them). Seed handling:
  `.times(3)` sends **no** seed (API randomizes → 3 different results);
  `.times(3, seed="random")` sends distinct random seeds (varied *and* reproducible);
  `.times(3, seed=[...])` sends explicit seeds.
- **Shared prefixes** — `cut = ...remove_background()` reused by two branches runs **once**.

The fluent chain is the ergonomic face; the DAG is what runs.

## The edge contract (the important part)

Every op produces one typed **`Artifact`** `{kind, url, meta}`. The rules:

1. **Only `url` is piped forward**, and only into a **named, declared slot**.
2. **Passable params carry forward by default** — like the image URL, a result field
   the next op accepts (currently `seed`) flows from the input step automatically.
   Override with `.with_seed(n)`, opt out with `.fresh_seed()` (API picks a new one),
   or read `art.get("seed")` after a run. Only fields the input actually reported flow,
   and only into ops that accept them.
3. **Each op declares its slots** in `ops.py`: `slot -> (wire_field, accepted_kind)`.
   That is the *only* place wire field names live.
4. **Type-checked at build time** — connecting an `image` producer to a `video`
   input raises `TypeError` immediately, before any API call:

   ```
   TypeError: erase_from_video.video expects a 'video', got a 'image'
   ```

## Inspecting a step

Params are validated at **build time**, so a typo raises before you run anything:

```python
wf.source(url).expand(aspact_ratio="16:9")  # TypeError: unexpected param ['aspact_ratio']
```

Your editor also autocompletes params and their values — the builder methods are typed
with `Unpack[TypedDict]`, so `.expand(` suggests `aspect_ratio=`, and `aspect_ratio=`
suggests `"16:9"`, `"4:5"`, … (types live in `params.py`, generated from the specs).

See what a step accepts without running it:

```python
wf.source(url).remove_background().expand().help()  # inputs + accepted params per frontier op
# or: from bria_workflow import describe; describe("virtual_tryon")
```

The accepted params come from `ops.PARAMS` (generated from the v2 specs —
`uv run python scripts/gen_ops_params.py` to refresh).

## Progress

Pass `progress=True` to any terminal for a single tqdm bar whose title is the running
step (advances as each op completes; concurrent fan-out steps share the one bar):

```python
await wf.source(url).remove_background().expand().aexport("out/{f_id}.png", progress=True)
# expand_image: 100%|██████████| 2/2 [00:03<00:00,  1.6s/step]
```

Or pass a `(state, node)` callback instead of `True` to drive your own UI:

```python
await wf...collect(progress=lambda state, node: print(state, node.op))
```

## Sync and async

One builder, two terminals:

- `.export(dist=...)` — **blocking**, for scripts/notebooks (raises if already in a loop).
- `await .aexport(dist=...)` — coroutine, for async apps.
- `await .collect()` — run and return the `Artifact`s without writing files.

A **sync** underlying client is run in a thread pool, so `.times(N)` truly fans
out in parallel instead of serializing on blocking calls.

## Backward compatibility

Purely additive. The executor only *calls* the existing client's methods; nothing
in the current imperative API (methods, return shapes) changes.

- **End state:** `WorkflowMixin` → `client.workflow(...)` native in the client package.
- **Incubation:** `WorkflowClient(client)` wraps any client without touching it.

## Using the real Bria client

Wired to [`bria-client`](https://github.com/Bria-AI/bria-client) (a runtime dependency).
That client is *generic* — `submit(endpoint, payload)` + `poll(...)` — so the
specifics live in one adapter (`bria_workflow/adapters/bria.py`): an op→endpoint
map and a result→dict reader. Per request, the adapter **always uses async
submit + poll** via `BriaAsyncClient`.

```python
from bria_workflow import connect

wf = connect()  # BRIA_API_TOKEN from env (or api_token=...)
paths = await (
    wf.source("https://.../shoe.jpg")
    .remove_background()
    .times(4)  # each branch submitted + polled concurrently
    .aexport("out/{f_id}.png")
)
```

```bash
export BRIA_API_TOKEN=...
uv run python examples/real_api.py
```

**Status of the mapping** — all endpoint paths and payload field names are verified
against the v2 OpenAPI specs (`docs.bria.ai/_bundle/*.yaml`):

| op | endpoint | notes |
|----|----------|-------|
| text_to_image | `image/generate` | single result |
| remove_background | `image/edit/remove_background` | live-verified |
| expand / blur_background / increase_resolution | `image/edit/{expand,blur_background,increase_resolution}` | live-verified |
| generate_background | `image/edit/replace_background` | live-verified (prompt param) |
| erase_from_image | `image/edit/erase` | `image` + `mask` |
| virtual_tryon | `image/edit/product/virtual-tryon` | `person_image` + `garment_images` (array) |
| remove_video_background | `video/edit/remove_background` | |
| erase_from_video | `video/edit/erase` | `video` + `mask` (required) |

Live-verified end-to-end against the API: text_to_image, remove_background, expand,
blur_background, increase_resolution, replace_background. The rest are verified by
spec (they need special inputs — a mask, a person+garment pair, or a video).

## Layout

```
src/bria_workflow/
  artifact.py   # Artifact {kind, url, meta}
  ops.py        # Op + OPS registry (the only place field names live)
  graph.py      # Node + Workflow builder, terminals, .plan()
  executor.py   # async DAG executor: dedupe, concurrency, _invoke, _normalize
  client.py     # WorkflowMixin (native) + WorkflowClient (wrapper)
  adapters/
    bria.py     # bria-client binding: op->endpoint map + submit/poll (connect())
  _compat.py    # result-object -> dict helper
tests/
  test_workflow.py
examples/
  recipes.py    # runnable usage recipes (plan all; --run executes the cheap ones)
  demo.py       # live showcase: plan + run + build-time type check
  real_api.py   # live, minimal single op
```

## Dev

```bash
uv sync
uv run pytest
uv run ruff check
```
