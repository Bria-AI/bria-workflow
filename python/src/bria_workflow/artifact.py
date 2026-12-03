"""What flows on an edge of the workflow graph.

An ``Artifact`` is the single typed value every op produces. Only its ``url`` is
ever piped into the next op, and only into a named, declared slot. Everything
else (``seed``, dimensions, model version, ...) lives in ``meta`` -- carried on
the node and queryable, but never auto-forwarded into the next request.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Artifact:
    kind: str  # "image" | "mask" | "video"
    url: str
    meta: tuple = ()  # (("seed", 123), ("width", 1024)) -- never auto-sent

    def get(self, key, default=None):
        """Read a parked metadata value, e.g. ``art.get("seed")``."""
        return dict(self.meta).get(key, default)
