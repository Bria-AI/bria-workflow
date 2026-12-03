"""Bind the generic workflow executor to the real ``bria-client``.

The bria-client is a *generic* client -- ``submit(endpoint, payload)`` +
``poll(...)`` -- not one method per op. This adapter presents the per-op
interface the executor expects (``getattr(client, op)(**payload)``) on top of it,
so ALL bria-client specifics live here in one file.

Policy (per request): this adapter ALWAYS uses async submit + poll via
``BriaAsyncClient``. Each op is an async callable, so the executor awaits it
directly -- real concurrency, async polling.

All endpoint paths below are verified against the v2 OpenAPI specs
(docs.bria.ai/_bundle/{image-editing,image-generation,video-editing,
product-shot-editing}.yaml).
"""

from __future__ import annotations

from .._compat import model_to_dict

# op -> v2 endpoint path passed to client.submit(endpoint=...)
ENDPOINTS: dict[str, str] = {
    "text_to_image": "image/generate",
    "remove_background": "image/edit/remove_background",
    "expand_image": "image/edit/expand",
    "blur_background": "image/edit/blur_background",
    "increase_resolution": "image/edit/increase_resolution",
    "generate_background": "image/edit/replace_background",  # "generate background" == replace_background
    "erase_from_image": "image/edit/erase",
    "virtual_tryon": "image/edit/product/virtual-tryon",
    "remove_video_background": "video/edit/remove_background",
    "erase_from_video": "video/edit/erase",
}


class BriaAsyncAdapter:
    """Wraps a ``BriaAsyncClient`` and exposes one async method per op.

    Each op call -> ``submit(endpoint, payload)`` then ``poll(...)`` until the job
    reaches a terminal state, returning the result as a plain dict for the
    executor's ``_normalize`` to read.
    """

    def __init__(self, client=None, *, interval: float = 1.0, timeout: int = 300, api_token: str | None = None):
        if client is None:
            from bria_client import BriaAsyncClient

            client = BriaAsyncClient(api_token=api_token)
        self._c = client
        self._interval = interval
        self._timeout = timeout

    def __getattr__(self, op: str):
        endpoint = ENDPOINTS.get(op)
        if endpoint is None:
            raise AttributeError(f"no Bria endpoint mapped for op {op!r}")

        async def call(**payload) -> dict:
            submitted = await self._c.submit(endpoint=endpoint, payload=payload, raise_for_status=True)
            final = await self._c.poll(
                request_id=submitted.request_id,
                interval=self._interval,
                timeout=self._timeout,
                raise_for_status=True,
            )
            return model_to_dict(final.result)

        return call

    async def aclose(self) -> None:
        aclose = getattr(self._c, "aclose", None)
        if aclose is not None:
            await aclose()


def connect(client=None, *, api_token: str | None = None, interval: float = 1.0, timeout: int = 300):
    """Build a ``WorkflowClient`` wired to the real Bria API (async submit+poll).

    from bria_workflow.adapters import connect

    wf = connect(api_token="...")          # or rely on BRIA_API_TOKEN env var
    await (wf.source("https://.../shoe.jpg")
             .remove_background()
             .aexport("out/{f_id}.png"))
    """
    from ..client import WorkflowClient

    adapter = BriaAsyncAdapter(client, interval=interval, timeout=timeout, api_token=api_token)
    return WorkflowClient(adapter)
