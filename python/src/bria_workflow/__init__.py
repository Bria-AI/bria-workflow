"""bria-workflow -- a lazy, chainable graph over the Bria v2 API.

    from bria_workflow import WorkflowClient

    wf = WorkflowClient(bria_client)          # wraps your existing client
    wf.source("https://.../shoe.jpg") \\
      .remove_background() \\
      .generate_background(prompt="studio") \\
      .times(4) \\
      .export(dist="/out/{f_id}.png")

Building a chain constructs an immutable DAG; ``.export()`` runs it -- concurrent,
de-duplicated, and type-checked at build time. See README.md for the design.
"""

from __future__ import annotations

from .artifact import Artifact
from .client import WorkflowClient, WorkflowMixin
from .graph import Node, Workflow, batch, describe
from .ops import OPS, Op


def connect(*args, **kwargs) -> WorkflowClient:
    """Build a WorkflowClient wired to the real Bria API (async submit+poll).

    Thin re-export of ``bria_workflow.adapters.connect`` (imported lazily so the
    core package has no hard import of bria-client until you use it).
    """
    from .adapters import connect as _connect

    return _connect(*args, **kwargs)


__all__ = [
    "Artifact",
    "Node",
    "OPS",
    "Op",
    "Workflow",
    "WorkflowClient",
    "WorkflowMixin",
    "batch",
    "connect",
    "describe",
]
