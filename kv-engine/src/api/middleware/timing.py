"""
Per-stage timing instrumentation for KV-Engine pipelines.

Usage:
    timer = StageTimer()
    with timer.stage("redis_load"):
        nodes = store.list_by_scope(...)
    with timer.stage("vertex_embed"):
        embedding = await client.embed(...)
    # timer.stages -> {"redis_load": 2.3, "vertex_embed": 245.1}
    # timer.total_ms -> 247.8
"""

from __future__ import annotations

import time
from contextlib import contextmanager
from dataclasses import dataclass, field


class StageTimer:
    """Records wall-clock milliseconds for named pipeline stages."""

    def __init__(self) -> None:
        self.stages: dict[str, float] = {}
        self._t0 = time.perf_counter()

    @contextmanager
    def stage(self, name: str):
        t = time.perf_counter()
        try:
            yield
        finally:
            self.stages[name] = (time.perf_counter() - t) * 1000

    @property
    def total_ms(self) -> float:
        return (time.perf_counter() - self._t0) * 1000

    def summary(self) -> dict:
        """Return a dict suitable for JSON serialization."""
        return {
            "stages_ms": {k: round(v, 1) for k, v in self.stages.items()},
            "total_ms": round(self.total_ms, 1),
        }
