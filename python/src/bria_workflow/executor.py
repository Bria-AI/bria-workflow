"""Runs the DAG by calling the existing client's methods in dependency order.

The workflow layer adds nothing to the wire: for each node it calls the client's
own per-op method (``getattr(client, op)``). Independent branches run
concurrently; identical sub-pipelines run exactly once.
"""

from __future__ import annotations

import asyncio
import inspect
import os
import urllib.request

from .artifact import Artifact
from .graph import Node
from .ops import OPS

# If the real client's method names differ from the op names, map them here.
# e.g. {"remove_background": "cutout"}. Empty == names match op keys.
OP_TO_METHOD: dict[str, str] = {}


class Executor:
    def __init__(self, client, concurrency: int = 8, on_event=None):
        self._client = client
        self._sem = asyncio.Semaphore(concurrency)
        self._cache: dict[str, asyncio.Task] = {}  # key -> task (dedupe)
        self._on_event = on_event  # optional progress hook

    async def run(self, frontier: list[Node]) -> list[Artifact]:
        return await asyncio.gather(*(self._resolve(n) for n in frontier))

    async def _resolve(self, node: Node) -> Artifact:
        if node.key in self._cache:  # shared sub-pipeline -> once
            return await self._cache[node.key]
        task = asyncio.ensure_future(self._run_node(node))
        self._cache[node.key] = task
        return await task

    async def _run_node(self, node: Node) -> Artifact:
        slots = dict(node.bindings)
        resolved = dict(
            zip(
                slots,
                await asyncio.gather(*(self._resolve(p) for p in slots.values())),
            )
        )
        if node.op == "source":
            return Artifact(node.kind, dict(node.params)["url"])
        async with self._sem:
            self._emit("start", node)
            try:
                payload = self._build_payload(node, resolved)
                method_name = OP_TO_METHOD.get(node.op, node.op)
                result = await _invoke(getattr(self._client, method_name), payload)
                art = _normalize(node, result)
            except Exception:
                self._emit("error", node)
                raise
            self._emit("done", node)
            return art

    def _emit(self, state: str, node: Node) -> None:
        if self._on_event is not None:
            self._on_event(state, node)

    def _build_payload(self, node: Node, resolved: dict[str, Artifact]) -> dict:
        sig = OPS[node.op]
        p = dict(node.params)
        if node.seed is not None:
            p["seed"] = node.seed  # explicit pin wins
        # Carry passable params (e.g. seed) from the input's result by default --
        # like the image, metadata the next op accepts flows forward unless pinned,
        # already set, or dropped via .fresh_seed().
        for field in sig.carry:
            if field in p or field in node.drop:
                continue
            for art in resolved.values():
                v = art.get(field)
                if v is not None:
                    p[field] = v
                    break
        for slot, art in resolved.items():
            spec = sig.inputs[slot]  # (wire_field, kind[, as_list])
            wire_field = spec[0]  # slot -> the field THIS op wants
            as_list = len(spec) > 2 and spec[2]
            p[wire_field] = [art.url] if as_list else art.url  # URL only; meta does not ride along
        return p


async def _invoke(method, payload: dict):
    """Call the client's method, async or sync, without blocking the loop.

    Async client -> awaited directly (true concurrency).
    Sync client  -> run in a thread, so .times(N) actually fans out in parallel.
    """
    if inspect.iscoroutinefunction(method):
        return await method(**payload)
    return await asyncio.to_thread(method, **payload)


def _normalize(node: Node, result) -> Artifact:
    """Adapt the client's return into a typed Artifact. Tune to the real client.

    Captures metadata (seed, dims, ...) into ``meta`` -- kept, never auto-forwarded.
    """
    if isinstance(result, str):
        return Artifact(node.kind, result)
    if isinstance(result, dict):
        d = result
    else:
        d = getattr(result, "__dict__", {}) or {}
    # Result URL field varies by endpoint: remove_background -> image_url,
    # others -> result_url / url / video_url / urls[].
    url = None
    for key in ("result_url", "url", "image_url", "video_url", "result"):
        val = d.get(key)
        if isinstance(val, str) and val.startswith("http"):
            url = val
            break
    if not url and isinstance(d.get("urls"), (list, tuple)) and d["urls"]:
        url = d["urls"][0]
    if not url:  # last resort: first http-looking string value
        url = next((v for v in d.values() if isinstance(v, str) and v.startswith("http")), None)
    if not url:
        raise ValueError(f"{node.op}: could not find a result URL in {result!r}")
    meta = tuple((k, d[k]) for k in ("seed", "width", "height", "model_version") if k in d)
    return Artifact(node.kind, url, meta)


async def download_file(url: str, path: str) -> None:
    """Fetch a result URL to a local path. Stdlib only; offloaded to a thread."""

    def _get():
        with urllib.request.urlopen(url) as r, open(path, "wb") as f:  # noqa: S310
            f.write(r.read())

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    await asyncio.to_thread(_get)
