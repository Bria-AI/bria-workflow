"""Adapters binding bria-workflow's generic executor to a concrete API client."""

from __future__ import annotations

from .bria import ENDPOINTS, BriaAsyncAdapter, connect

__all__ = ["ENDPOINTS", "BriaAsyncAdapter", "connect"]
