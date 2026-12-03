"""Small, dependency-free helpers for talking to a client's response objects."""

from __future__ import annotations

from typing import Any


def model_to_dict(obj) -> dict:
    """Best-effort convert a result object (pydantic model, dict, or plain) to a dict.

    bria-client's ``BriaResult`` is a pydantic model with ``extra="allow"``, so the
    output URL and any extra fields (seed, dims) come out via ``model_dump()``.
    """
    if obj is None:
        return {}
    model_dump: Any = getattr(obj, "model_dump", None)
    if callable(model_dump):
        try:
            dumped = model_dump()
            if isinstance(dumped, dict):
                return dumped
        except Exception:  # noqa: BLE001 -- fall through to the generic paths
            pass
    if isinstance(obj, dict):
        return dict(obj)
    return dict(getattr(obj, "__dict__", {}) or {})
