"""Two ways to get a ``Workflow``, for the two phases of this feature's life.

``WorkflowMixin``  -- the END STATE. Inherit it in the real client class so
    ``client.workflow(...)`` is native. Purely additive: adds one method, changes
    no existing method or return shape.

``WorkflowClient`` -- the INCUBATION form. Wraps an existing client WITHOUT
    touching it, so the feature can live outside the client repo during private
    development. Drop it once ``.workflow()`` is native.
"""

from __future__ import annotations

from .graph import Workflow


class WorkflowMixin:
    """Inherit in the client class so ``.workflow(...)`` ships natively.

    class BriaClient(WorkflowMixin, _HttpBase):
        def remove_background(self, ...): ...   # unchanged imperative API

    client.workflow("https://.../shoe.jpg").remove_background()....export(...)
    """

    def workflow(self, source: str | None = None, *, prompt: str | None = None) -> Workflow:
        if prompt is not None:
            return Workflow.generate(prompt, client=self)
        if source is None:
            raise ValueError("workflow() needs a source URL or prompt=...")
        return Workflow.from_url(source, client=self)


class WorkflowClient:
    """Wrap an existing client without modifying it -- current users are unaffected.

        wf = WorkflowClient(existing_bria_client)
        await wf.source("https://.../shoe.jpg").remove_background().aexport(...)
        wf.generate(prompt="a red sneaker").generate_background().export(...)

    The underlying client's imperative API is untouched; the executor calls it as-is.
    """

    def __init__(self, client):
        self._client = client

    def source(self, url: str, kind: str = "image") -> Workflow:
        return Workflow.from_url(url, client=self._client, kind=kind)

    def generate(self, prompt: str, **kw) -> Workflow:
        return Workflow.generate(prompt, client=self._client, **kw)

    def __getattr__(self, name):
        # Anything that isn't a workflow verb falls through to the real client,
        # so WorkflowClient is a drop-in superset -- it never shadows existing behavior.
        return getattr(self._client, name)
