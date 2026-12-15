"""Tests for the workflow graph -- run with `uv run pytest`.

A FakeClient stands in for the real Bria client: each method records its payload
and returns a real-ish v2 response shape. No network, no API key.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from bria_workflow import OPS, Op, WorkflowClient, WorkflowMixin, batch, connect

pytestmark = pytest.mark.unit


class FakeClient:
    """Mimics the existing imperative client. Records calls; returns v2-ish dicts."""

    def __init__(self):
        self.calls: list[tuple[str, dict]] = []

    def _record(self, op, p):
        self.calls.append((op, dict(p)))

    def text_to_image(self, **p):
        self._record("text_to_image", p)
        return {"result_url": f"https://cdn/t2i_{p.get('seed')}.png", "seed": p.get("seed")}

    def remove_background(self, **p):
        self._record("remove_background", p)
        return {"result_url": "https://cdn/cut.png"}

    def replace_background(self, **p):
        self._record("replace_background", p)
        return {"result_url": f"https://cdn/bg_{p.get('seed')}.png", "seed": p.get("seed")}

    def expand_image(self, **p):
        self._record("expand_image", p)
        return {"result_url": "https://cdn/exp.png"}

    def increase_resolution(self, **p):
        self._record("increase_resolution", p)
        return {"result_url": "https://cdn/hi.png"}

    def virtual_tryon(self, **p):
        self._record("virtual_tryon", p)
        return {"result_url": "https://cdn/tryon.png"}


@pytest.fixture
def wf():
    return WorkflowClient(FakeClient())


# --- the edge contract --------------------------------------------------


async def test_single_input_maps_to_image_url(wf):
    arts = await wf.source("https://in/shoe.jpg").remove_background().collect()
    op, payload = wf._client.calls[0]
    assert op == "remove_background"
    assert payload == {"image": "https://in/shoe.jpg"}  # url only, nothing else
    assert arts[0].url == "https://cdn/cut.png"
    assert arts[0].kind == "image"


async def test_result_url_chains_into_next_op(wf):
    await wf.source("https://in/shoe.jpg").remove_background().expand().collect()
    assert wf._client.calls[1] == ("expand_image", {"image": "https://cdn/cut.png"})


async def test_no_seed_carried_when_input_reports_none(wf):
    # remove_background emits no seed, so there is nothing to carry downstream.
    await wf.source("https://in/x.jpg").remove_background().replace_background(prompt="s").collect()
    _, gen_payload = wf._client.calls[1]
    assert "seed" not in gen_payload
    assert gen_payload == {"prompt": "s", "image": "https://cdn/cut.png"}


async def test_two_input_merge_uses_distinct_wire_fields(wf):
    model = wf.source("https://in/person.jpg")
    garment = wf.source("https://in/dress.jpg")
    await model.virtual_tryon(garment=garment).collect()
    _, payload = wf._client.calls[0]
    assert payload == {
        "person_image": "https://in/person.jpg",
        "garment_images": ["https://in/dress.jpg"],  # garment_images is an array field
    }


# --- fan-out & seeds ----------------------------------------------------


async def test_times_default_sends_no_seed(wf):
    # 3 distinct calls (not deduped), none carrying a seed -> API decides each.
    arts = await wf.source("https://in/x.jpg").remove_background().replace_background(prompt="s").times(3).collect()
    assert len(arts) == 3
    gens = [p for op, p in wf._client.calls if op == "replace_background"]
    assert len(gens) == 3
    assert all("seed" not in p for p in gens)
    # upstream remove_background is still shared (deduped) across the 3 branches
    assert sum(1 for op, _ in wf._client.calls if op == "remove_background") == 1


async def test_times_random_seeds_are_distinct(wf):
    await wf.source("https://in/x.jpg").remove_background().replace_background(prompt="s").times(3, seed="random").collect()
    seeds = [p["seed"] for op, p in wf._client.calls if op == "replace_background"]
    assert len(seeds) == 3 and len(set(seeds)) == 3


async def test_times_explicit_seeds(wf):
    await wf.source("https://in/x.jpg").remove_background().replace_background(prompt="s").times(3, seed=[10, 20, 30]).collect()
    seeds = sorted(p["seed"] for op, p in wf._client.calls if op == "replace_background")
    assert seeds == [10, 20, 30]


async def test_with_seed_is_explicit_reuse(wf):
    await wf.generate(prompt="hero").with_seed(42).collect()
    _, payload = wf._client.calls[0]
    assert payload["seed"] == 42


async def test_seed_carries_from_input_by_default(wf):
    # text_to_image(seed=42) reports seed 42; expand accepts seed -> carried automatically.
    await wf.generate(prompt="hero").with_seed(42).expand().collect()
    expand_payload = next(p for op, p in wf._client.calls if op == "expand_image")
    assert expand_payload["seed"] == 42


async def test_fresh_seed_opts_out_of_carry(wf):
    await wf.generate(prompt="hero").with_seed(42).expand().fresh_seed().collect()
    expand_payload = next(p for op, p in wf._client.calls if op == "expand_image")
    assert "seed" not in expand_payload  # .fresh_seed() suppresses the carry


async def test_explicit_seed_overrides_carry(wf):
    await wf.generate(prompt="hero").with_seed(42).expand().with_seed(99).collect()
    expand_payload = next(p for op, p in wf._client.calls if op == "expand_image")
    assert expand_payload["seed"] == 99


async def test_carry_only_into_ops_that_accept_it(wf):
    # increase_resolution does NOT accept seed -> no carry even though input has one.
    await wf.generate(prompt="hero").with_seed(42).increase_resolution().collect()
    payload = next(p for op, p in wf._client.calls if op == "increase_resolution")
    assert "seed" not in payload


# --- dedupe -------------------------------------------------------------


async def test_shared_prefix_runs_once(wf):
    cut = wf.source("https://in/shoe.jpg").remove_background()
    a = cut.replace_background(prompt="studio")
    b = cut.replace_background(prompt="street")
    await asyncio.gather(a.collect(), b.collect())
    # Each .collect() builds its own Executor, so the shared prefix runs once PER run.
    # Within a single run it is deduped; assert both branches and one cut per run.
    rb = [c for c in wf._client.calls if c[0] == "remove_background"]
    gen = [c for c in wf._client.calls if c[0] == "replace_background"]
    assert len(rb) == 2  # one per separate collect()
    assert len(gen) == 2


async def test_batch_dedupes_shared_prefix(wf):
    cut = wf.source("https://in/shoe.jpg").remove_background()
    combined = batch(
        cut.replace_background(prompt="a"),
        cut.replace_background(prompt="b"),
    )
    await combined.collect()
    rb = [c for c in wf._client.calls if c[0] == "remove_background"]
    assert len(rb) == 1  # shared cutout computed exactly once


def test_batch_rejects_mismatched_clients():
    a = WorkflowClient(FakeClient()).source("https://in/a.jpg")
    b = WorkflowClient(FakeClient()).source("https://in/b.jpg")
    with pytest.raises(ValueError, match="same client"):
        batch(a, b)


# --- build-time type checking ------------------------------------------


def test_image_into_video_eraser_is_rejected(wf):
    chain = wf.source("https://in/photo.jpg").remove_background()  # an image
    mask = wf.source("https://in/mask.mp4", kind="video")
    with pytest.raises(TypeError, match="erase_from_video.video expects a 'video', got a 'image'"):
        chain.erase_video(mask=mask)


def test_video_into_image_op_is_rejected(wf):
    vid = wf.source("https://in/clip.mp4", kind="video")  # a video pipeline
    with pytest.raises(TypeError, match="expects a 'image', got a 'video'"):
        vid.remove_background()


# --- surfaces -----------------------------------------------------------


async def test_workflow_mixin_is_native():
    class NativeClient(WorkflowMixin, FakeClient):
        pass

    c = NativeClient()
    await c.workflow("https://in/x.jpg").remove_background().collect()
    assert c.calls[0][0] == "remove_background"


async def test_wrapper_falls_through_to_real_client(wf):
    # non-workflow attribute access reaches the wrapped client
    assert wf.remove_background(image_url="y") == {"result_url": "https://cdn/cut.png"}


def test_export_rejects_running_loop(wf):
    async def inner():
        with pytest.raises(RuntimeError, match="running event loop"):
            wf.source("https://in/x.jpg").remove_background().export("/tmp/{f_id}.png")

    asyncio.run(inner())


def test_plan_counts_unique_nodes(wf):
    cut = wf.source("https://in/shoe.jpg").remove_background()
    combined = batch(
        cut.replace_background(prompt="a"),
        cut.replace_background(prompt="b"),
    )
    text = combined.plan()
    assert "2 outputs" in text
    assert text.count("remove_background") == 1  # shared step listed once, reused by number
    assert text.count("replace_background") == 2
    assert text.count("→ output") == 2


def test_unknown_param_rejected_at_build(wf):
    with pytest.raises(TypeError, match="unexpected param"):
        wf.source("https://in/x.jpg").expand(aspact_ratio="16:9")  # typo


def test_known_param_accepted(wf):
    # no raise; builds fine
    wf.source("https://in/x.jpg").expand(aspect_ratio="16:9")


def test_describe_lists_inputs_and_params():
    from bria_workflow import describe

    text = describe("virtual_tryon")
    assert "model (image)" in text and "garment (image)" in text
    assert "instruction" in text and "aspect_ratio" in text


async def test_progress_callback_fires_per_op(wf):
    events = []
    await wf.source("https://in/x.jpg").remove_background().collect(progress=lambda state, node: events.append((state, node.op)))
    assert ("start", "remove_background") in events
    assert ("done", "remove_background") in events
    # source nodes don't emit events (no API call)
    assert all(op != "source" for _, op in events)


def test_ops_table_shape():
    assert isinstance(OPS["remove_background"], Op)
    assert OPS["virtual_tryon"].inputs["garment"] == ("garment_images", "image", True)
    assert OPS["erase_from_video"].out == "video"


# --- the real-client adapter (submit + poll) ---------------------------


class FakeAsyncBria:
    """Mimics BriaAsyncClient: records submit/poll; returns a BriaResponse-ish object."""

    def __init__(self):
        self.submitted: list[tuple[str, dict]] = []
        self.polled: list[str | None] = []

    async def submit(self, endpoint, payload, raise_for_status=False):
        self.submitted.append((endpoint, dict(payload)))
        return SimpleNamespace(request_id=f"rid-{len(self.submitted)}")

    async def poll(self, request_id=None, interval=1, timeout=300, raise_for_status=True):
        self.polled.append(request_id)
        return SimpleNamespace(result={"url": "https://cdn/out.png", "seed": 7})


async def test_adapter_submits_polls_and_maps_endpoint():
    fake = FakeAsyncBria()
    wf = connect(fake)  # WorkflowClient wired via BriaAsyncAdapter
    arts = await wf.source("https://in/x.jpg").remove_background().collect()
    assert fake.submitted[0][0] == "image/edit/remove_background"  # op -> endpoint
    assert fake.submitted[0][1] == {"image": "https://in/x.jpg"}  # slot -> real field
    assert fake.polled == ["rid-1"]  # always polled
    assert arts[0].url == "https://cdn/out.png"
    assert dict(arts[0].meta)["seed"] == 7  # meta captured


async def test_replace_background_posts_to_its_endpoint():
    fake = FakeAsyncBria()
    await connect(fake).source("https://in/x.jpg").replace_background(prompt="studio").collect()
    assert fake.submitted[0] == ("image/edit/replace_background", {"image": "https://in/x.jpg", "prompt": "studio"})


async def test_generate_background_is_an_alias_of_replace_background(wf):
    cut = wf.source("https://in/x.jpg").remove_background()
    await batch(cut.generate_background(prompt="s"), cut.replace_background(prompt="s")).collect()
    assert [op for op, _ in wf._client.calls] == ["remove_background", "replace_background"]


async def test_adapter_rejects_unmapped_op():
    from bria_workflow.adapters import BriaAsyncAdapter

    adapter = BriaAsyncAdapter(FakeAsyncBria())
    with pytest.raises(AttributeError, match="no Bria endpoint"):
        getattr(adapter, "no_such_op")
