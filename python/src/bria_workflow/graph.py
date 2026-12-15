"""The lazy graph: immutable ``Node``s and the fluent ``Workflow`` builder.

Building a chain does NOT call the API -- it constructs a content-addressed DAG.
``.export()`` / ``.aexport()`` are the only things that execute.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import random
import sys
from collections.abc import Mapping
from dataclasses import dataclass, replace

from .ops import OPS, PARAMS
from .params import (
    BlurBackgroundParams,
    EraseParams,
    EraseVideoParams,
    ExpandParams,
    IncreaseResolutionParams,
    RemoveBackgroundParams,
    RemoveVideoBackgroundParams,
    ReplaceBackgroundParams,
    VirtualTryonParams,
)

if sys.version_info >= (3, 11):  # Unpack is in typing on 3.11+, typing_extensions on 3.10
    from typing import Unpack
else:
    from typing_extensions import Unpack


@dataclass(frozen=True)
class Node:
    op: str
    params: tuple = ()  # sorted (k, v) -- hashable, content-addressable
    bindings: tuple = ()  # sorted ((slot, parent Node), ...)
    seed: int | None = None  # sent on the wire when set (overrides carry)
    nonce: int | None = None  # per-branch variant: distinguishes identical
    # fan-out nodes for dedupe; NEVER sent on the wire
    drop: frozenset = frozenset()  # carried params to suppress (e.g. {"seed"})

    @property
    def kind(self) -> str:
        if self.op == "source":  # a source carries its own kind
            return dict(self.params).get("kind", "image")
        return OPS[self.op].out

    @property
    def key(self) -> str:
        """Content hash -- identical sub-pipelines share a key and run once."""
        h = hashlib.sha256()
        h.update(self.op.encode())
        h.update(json.dumps(self.params, sort_keys=True, default=str).encode())
        h.update(str(self.seed).encode())
        h.update(str(self.nonce).encode())  # keeps fan-out branches distinct
        h.update(str(sorted(self.drop)).encode())
        for slot, parent in self.bindings:
            h.update(slot.encode())
            h.update(parent.key.encode())
        return h.hexdigest()[:16]


def _params(**kw) -> tuple:
    return tuple(sorted(kw.items()))


def _short_url(url: str, limit: int = 54) -> str:
    return url if len(url) <= limit else "…" + url[-(limit - 1) :]


def _node_detail(node: Node) -> str:
    """One-line, noise-free detail for a node in plan() output."""
    params = dict(node.params)
    bits: list[str] = []
    if node.op == "source":
        if "url" in params:
            bits.append(_short_url(str(params["url"])))
    else:
        for k, v in params.items():
            text = v if isinstance(v, str) else repr(v)
            if isinstance(v, str) and len(text) > 40:
                text = text[:37] + "…"
            bits.append(f"{k}={text}")
    if node.seed is not None:
        bits.append(f"seed={node.seed}")
    if "seed" in node.drop:
        bits.append("seed=fresh")
    if node.nonce is not None:
        bits.append(f"#{node.nonce}")  # fan-out branch
    return "  ".join(bits)


def _count_ops(nodes: list[Node]) -> int:
    """Number of unique op nodes that will execute (sources excluded, dedupe counted once)."""
    seen: set[str] = set()
    ops = 0

    def walk(n: Node):
        nonlocal ops
        if n.key in seen:
            return
        seen.add(n.key)
        if n.op != "source":
            ops += 1
        for _, p in n.bindings:
            walk(p)

    for n in nodes:
        walk(n)
    return ops


def _make_progress(progress, total: int):
    """Return (on_event, closer) for the `progress` arg.

    progress=True   -> a tqdm bar whose description is the running step.
    progress=callable -> that callback (state, node); no bar.
    progress None/False -> nothing.
    """
    if progress is None or progress is False:
        return None, None
    if callable(progress):
        return progress, None
    try:
        from tqdm.auto import tqdm
    except ImportError:  # graceful fallback to plain lines
        mark = {"start": "▸", "done": "✓", "error": "✗"}
        return (lambda state, node: print(f"  {mark.get(state, state)} {node.op}")), None

    # Compact, fixed-width bar (don't stretch to the whole terminal).
    bar = tqdm(
        total=total,
        unit="step",
        leave=True,
        bar_format="{desc:<22} {percentage:3.0f}%|{bar:18}| {n}/{total} [{elapsed}<{remaining}]",
    )

    def on_event(state, node):
        if state == "start":
            bar.set_description(node.op)
        elif state == "done":
            bar.update(1)
        elif state == "error":
            bar.set_description(f"✗ {node.op}")

    return on_event, bar.close


def describe(op: str) -> str:
    """One-line-per-op summary of required inputs and accepted params."""
    sig = OPS[op]
    inputs = [f"{slot} ({spec[1]})" for slot, spec in sig.inputs.items()]
    inputs_s = ", ".join(inputs) if inputs else "(none)"
    params_s = ", ".join(sorted(PARAMS.get(op, frozenset()))) or "(none)"
    out = f"{op}  →  {sig.out}\n    inputs: {inputs_s}\n    params: {params_s}"
    return out


def batch(*workflows: Workflow) -> Workflow:
    """Combine independent workflows into one collection so a SINGLE run resolves
    them together -- shared sub-pipelines then run exactly once (cross-branch dedupe).

        studio = cut.replace_background(prompt="studio")
        street = cut.replace_background(prompt="street")
        batch(studio, street).export("out/{f_id}.png")   # `cut` runs once

    Without batch, exporting each separately gives each its own executor, so the
    shared prefix runs once per branch.
    """
    if not workflows:
        raise ValueError("batch() needs at least one workflow")
    clients = {id(w._client): w._client for w in workflows}
    if len(clients) > 1:
        raise ValueError("batch() workflows must share the same client")
    nodes = [n for w in workflows for n in w._nodes]
    return Workflow(nodes, workflows[0]._client)


class Workflow:
    """Handle to the current frontier of the graph (one node, or a fan-out collection)."""

    def __init__(self, nodes: list[Node], client=None):
        self._nodes = nodes  # len > 1 == a fan-out collection
        self._client = client  # existing v2 client, carried down the chain

    # --- entry points ---------------------------------------------------
    @classmethod
    def from_url(cls, url: str, client=None, kind: str = "image") -> Workflow:
        return cls([Node("source", (("url", url), ("kind", kind)))], client)

    @classmethod
    def generate(cls, prompt: str, client=None, **kw) -> Workflow:
        return cls([Node("text_to_image", _params(prompt=prompt, **kw))], client)

    # --- single-input ops: fill the one declared slot with the frontier ---
    def remove_background(self, **kw: Unpack[RemoveBackgroundParams]) -> Workflow:
        return self._op("remove_background", kw, image=self)

    def expand(self, **kw: Unpack[ExpandParams]) -> Workflow:
        return self._op("expand_image", kw, image=self)

    def blur_background(self, **kw: Unpack[BlurBackgroundParams]) -> Workflow:
        return self._op("blur_background", kw, image=self)

    def increase_resolution(self, **kw: Unpack[IncreaseResolutionParams]) -> Workflow:
        return self._op("increase_resolution", kw, image=self)

    def replace_background(self, **kw: Unpack[ReplaceBackgroundParams]) -> Workflow:
        return self._op("replace_background", kw, image=self)

    def generate_background(self, **kw: Unpack[ReplaceBackgroundParams]) -> Workflow:
        """Deprecated: the 0.1.0 name of ``replace_background()``; builds the same node."""
        return self.replace_background(**kw)

    # --- multi-input ops: each image input is a NAMED slot, bound explicitly ---
    def virtual_tryon(self, garment: Workflow, **kw: Unpack[VirtualTryonParams]) -> Workflow:
        return self._op("virtual_tryon", kw, model=self, garment=garment)

    def erase(self, mask: Workflow, **kw: Unpack[EraseParams]) -> Workflow:
        return self._op("erase_from_image", kw, image=self, mask=mask)

    # --- video ops (kind "video" -> reject image producers at build time) ---
    def remove_video_background(self, **kw: Unpack[RemoveVideoBackgroundParams]) -> Workflow:
        return self._op("remove_video_background", kw, video=self)

    def erase_video(self, mask: Workflow, **kw: Unpack[EraseVideoParams]) -> Workflow:
        # v2 video erase requires a mask video (e.g. from video_mask_by_prompt).
        return self._op("erase_from_video", kw, video=self, mask=mask)

    # --- seed control -----------------------------------------------------
    # By default, passable params (currently `seed`) carry from the input step's
    # result into this op when the op accepts them -- just like the image URL does.
    def with_seed(self, seed: int) -> Workflow:
        """Pin an explicit seed on this step (overrides the carried one)."""
        return Workflow([replace(n, seed=seed) for n in self._nodes], self._client)

    def fresh_seed(self) -> Workflow:
        """Opt out of carrying the input's seed -- send none so the API picks a new one."""
        return Workflow([replace(n, seed=None, drop=n.drop | {"seed"}) for n in self._nodes], self._client)

    # --- fan-out --------------------------------------------------------
    def times(self, n: int, *, seed: str | list[int] = "default") -> Workflow:
        """Fan out into n independent branches -> a collection of n.

        Branches are kept distinct by an internal nonce (so dedupe doesn't collapse
        them), which means they really run n times. How the seed is handled:

        - seed="default" (the default): send NO seed. The API picks its own each
          call, so you get n *different* results. Not reproducible.
        - seed="random": send a distinct random seed per branch. Varied AND
          reproducible -- each seed comes back in the result's meta.
        - seed=[s0, s1, ...]: send these explicit seeds (len must be n).
        """
        if isinstance(seed, (list, tuple)):
            if len(seed) != n:
                raise ValueError(f"times(n={n}) needs {n} seeds, got {len(seed)}")
            seeds: list[int | None] = list(seed)
        elif seed == "random":
            seeds = [random.randrange(2**31 - 1) for _ in range(n)]
        elif seed == "default":
            seeds = [None] * n  # no seed on the wire; API decides
        else:
            raise ValueError("seed must be 'default', 'random', or a list of ints")

        out = [replace(b, seed=seeds[i], nonce=i) for b in self._nodes for i in range(n)]
        return Workflow(out, self._client)

    # --- inspection -----------------------------------------------------
    def plan(self) -> str:
        """Pretty-print the DAG as a vertical flow, without running it.

        Reads top-down in execution order: sources at the top, outputs at the
        bottom. Linear steps form a spine (``│``/``▼``); a step whose result feeds
        several next steps fans out with ``├──▼``/``└──▼``; a step with two inputs
        (a merge) is annotated ``[slot ← op, ...]`` and shown once.
        """
        # topological order (sources first) -- also fixes a deterministic layout
        order: list[Node] = []
        seen: set[str] = set()

        def walk(n: Node):
            if n.key in seen:
                return
            seen.add(n.key)
            for _, p in n.bindings:
                walk(p)
            order.append(n)

        for out in self._nodes:
            walk(out)

        children: dict[str, list[tuple[str, Node]]] = {}
        for n in order:
            for slot, p in n.bindings:
                children.setdefault(p.key, []).append((slot, n))

        out_keys = {n.key for n in self._nodes}
        ops = sum(1 for n in order if n.op != "source")
        outs = len(self._nodes)
        lines = [
            f"Workflow · {outs} output{'' if outs == 1 else 's'} · {ops} op{'' if ops == 1 else 's'}",
            "",
        ]
        printed: set[str] = set()

        def glyph(n: Node) -> str:
            return "◉" if n.key in out_keys else "●"

        def label(n: Node) -> str:
            parts = [n.op]
            detail = _node_detail(n)
            if detail:
                parts.append(detail)
            if len(n.bindings) > 1:  # a merge: name every input
                parts.append("[" + ", ".join(f"{s} ← {p.op}" for s, p in n.bindings) + "]")
            if n.key in out_keys:
                parts.append("→ output")
            return "   ".join(parts)

        def ready(n: Node) -> list[tuple[str, Node]]:
            out = []
            for slot, c in children.get(n.key, []):
                if c.key not in printed and all(pp.key in printed for _, pp in c.bindings):
                    out.append((slot, c))
            return out

        def subtree(n: Node, prefix: str):
            kids = ready(n)
            if not kids:
                return
            if len(kids) == 1:
                c = kids[0][1]
                lines.append(f"{prefix}│")
                lines.append(f"{prefix}▼")
                lines.append(f"{prefix}{glyph(c)} {label(c)}")
                printed.add(c.key)
                subtree(c, prefix)
            else:
                for i, (_, c) in enumerate(kids):
                    last = i == len(kids) - 1
                    branch = "└──▼ " if last else "├──▼ "
                    lines.append(f"{prefix}{branch}{glyph(c)} {label(c)}")
                    printed.add(c.key)
                    subtree(c, prefix + ("     " if last else "│    "))

        for root in order:
            if root.bindings or root.key in printed:
                continue  # only true sources start a flow; the rest hang off them
            lines.append(f"{glyph(root)} {label(root)}")
            printed.add(root.key)
            subtree(root, "")
        text = "\n".join(lines)
        print(text)
        return text

    # --- terminals: sync (default) + async, same graph underneath -------
    def export(self, dist: str, download: bool = True, progress=None) -> list[str]:
        """Blocking -- for scripts/notebooks. Raises if already inside an event loop.

        progress: True to print each step's status, or a callback (state, node).
        """
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.aexport(dist, download=download, progress=progress))
        raise RuntimeError("export() cannot run inside a running event loop -- use `await wf.aexport(...)`")

    async def aexport(self, dist: str, download: bool = True, progress=None) -> list[str]:
        from .executor import Executor, download_file  # local import avoids a cycle

        hook, close = _make_progress(progress, _count_ops(self._nodes))
        try:
            arts = await Executor(self._client, on_event=hook).run(self._nodes)
        finally:
            if close:
                close()
        paths = []
        for i, (node, art) in enumerate(zip(self._nodes, arts)):
            f_id = os.path.splitext(os.path.basename(art.url))[0] or node.key
            fields = {**dict(art.meta), "f_id": f_id, "index": i, "op": node.op, "seed": node.seed}  # explicit keys win over meta
            path = dist.format(**fields)
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            if download:
                await download_file(art.url, path)
            paths.append(path)
        return paths

    async def collect(self, progress=None):
        """Run the graph and return the typed Artifacts without writing files.

        progress: True to print each step's status, or a callback (state, node).
        """
        from .executor import Executor

        hook, close = _make_progress(progress, _count_ops(self._nodes))
        try:
            return await Executor(self._client, on_event=hook).run(self._nodes)
        finally:
            if close:
                close()

    # --- introspection --------------------------------------------------
    def help(self) -> str:
        """Show what each frontier op accepts -- call before running to see your options."""
        uniq = {node.op: node for node in self._nodes}.values()
        text = "\n".join(describe(n.op) for n in uniq)
        print(text)
        return text

    # --- internals ------------------------------------------------------
    def _op(self, op: str, kw: Mapping[str, object], **slots: Workflow) -> Workflow:
        sig = OPS[op]
        unknown = set(kw) - PARAMS.get(op, frozenset())
        if unknown:
            accepted = ", ".join(sorted(PARAMS.get(op, frozenset()))) or "(none)"
            raise TypeError(
                f"{op}() got unexpected param(s) {sorted(unknown)}. "
                f"Accepted params: {accepted}. "
                f"(image/mask/video inputs are passed by chaining, not as kwargs.)"
            )
        for slot, src in slots.items():
            want = sig.inputs[slot][1]
            got = src._single().kind
            if want != got:
                raise TypeError(f"{op}.{slot} expects a {want!r}, got a {got!r}")
        new = []
        for n in self._nodes:
            bind = tuple(sorted((s, (src._single() if src is not self else n)) for s, src in slots.items()))
            new.append(Node(op, _params(**kw), bindings=bind))
        return Workflow(new, self._client)

    def _single(self) -> Node:
        if len(self._nodes) != 1:
            raise ValueError("expected a single artifact, got a fan-out collection")
        return self._nodes[0]
