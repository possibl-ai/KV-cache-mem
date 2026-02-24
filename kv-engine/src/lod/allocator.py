"""
LOD Allocator with L18 Orthogonal Viewpoints

For each memory node, computes distance to all 18 L18-modulated viewpoints
and takes the minimum (best-case relevance across all factor weightings).

Filtering pipeline:
  1. Recency boost — recent nodes get a distance reduction.
  2. relevance_threshold — primary filter. Nodes beyond this distance are invisible.
  3. distance -> positions — continuous allocation via exponential decay.
  4. budget hard cutoff — closest nodes fill the budget first, rest dropped.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

import numpy as np
import structlog

from .player_position import compute_player_position
from .viewpoints import generate_viewpoints

log = structlog.get_logger(__name__)

DEFAULT_WEIGHTS = {
    "query": 0.45,
    "goal": 0.20,
    "task": 0.15,
    "conversation": 0.20,
}


@dataclass
class LODAllocation:
    memory_id: str
    positions: int
    distance: float
    topic_label: str
    scope: str
    seed_tokens: int

    @property
    def resolution_band(self) -> str:
        if self.positions >= 100:
            return "R3"
        if self.positions >= 30:
            return "R2"
        if self.positions >= 10:
            return "R1"
        if self.positions >= 5:
            return "R0"
        return "skipped"


class LODAllocator:
    def __init__(self, config: dict) -> None:
        self._weights = config.get("weights", DEFAULT_WEIGHTS)
        self._decay_factor = config.get("decay_factor", 3.0)
        self._max_positions = config.get("max_positions_per_node", 500)
        self._relevance_threshold = config.get("relevance_threshold", 0.8)
        self._recency_boost_1h = config.get("recency_boost_1h", 0.85)
        self._recency_boost_24h = config.get("recency_boost_24h", 0.93)

    def allocate(
        self,
        query_embedding: list[float],
        memory_nodes: list,
        goal_embeddings: Optional[list[list[float]]] = None,
        task_embeddings: Optional[list[list[float]]] = None,
        conversation_centroid: Optional[list[float]] = None,
        previous_position: Optional[list[float]] = None,
        momentum_factor: float = 0.0,
        position_budget: int = 4096,
    ) -> tuple[list[LODAllocation], list[float]]:

        player_pos = compute_player_position(
            query_embedding=query_embedding,
            goal_embeddings=goal_embeddings,
            task_embeddings=task_embeddings,
            conversation_centroid=conversation_centroid,
            previous_position=previous_position,
            weights=self._weights,
            effective_momentum=momentum_factor,
        )

        viewpoints = generate_viewpoints(
            player_position=player_pos,
            query_embedding=query_embedding,
            goal_embeddings=goal_embeddings,
            task_embeddings=task_embeddings,
            conversation_centroid=conversation_centroid,
            previous_position=previous_position,
            base_weights=self._weights,
            effective_momentum=momentum_factor,
        )

        vp_arrays = [np.array(vp, dtype=np.float64) for vp in viewpoints]
        now = datetime.now(timezone.utc)

        allocations: list[LODAllocation] = []
        filtered_by_threshold = 0

        for node in memory_nodes:
            emb = node.embedding
            if emb is None:
                continue
            node_vec = np.array(emb, dtype=np.float64)

            min_dist = min(self._cosine_distance(vp, node_vec) for vp in vp_arrays)

            min_dist = self._apply_recency_boost(min_dist, node, now)

            if min_dist > self._relevance_threshold:
                filtered_by_threshold += 1
                continue

            positions = self._distance_to_positions(min_dist)
            positions = min(positions, node.seed_tokens)

            if positions < 5:
                continue

            allocations.append(LODAllocation(
                memory_id=node.memory_id,
                positions=positions,
                distance=round(min_dist, 6),
                topic_label=node.topic_label,
                scope=node.scope,
                seed_tokens=node.seed_tokens,
            ))

        if filtered_by_threshold > 0:
            log.info(
                "lod_threshold_filter",
                threshold=self._relevance_threshold,
                passed=len(allocations),
                filtered=filtered_by_threshold,
                total_nodes=len(memory_nodes),
            )

        from .budget import fit_budget
        allocations = fit_budget(allocations, position_budget, self._max_positions)

        return allocations, player_pos

    def _apply_recency_boost(self, distance: float, node, now: datetime) -> float:
        created = getattr(node, "created_at", None)
        if not created:
            return distance
        try:
            dt = datetime.fromisoformat(created)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            age_hours = (now - dt).total_seconds() / 3600.0
        except (ValueError, TypeError):
            return distance

        if age_hours < 1.0:
            return distance * self._recency_boost_1h
        if age_hours < 24.0:
            return distance * self._recency_boost_24h
        return distance

    def _distance_to_positions(self, distance: float) -> int:
        raw = self._max_positions * math.exp(-distance * self._decay_factor)
        return max(0, int(round(raw)))

    @staticmethod
    def _cosine_distance(a: np.ndarray, b: np.ndarray) -> float:
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a == 0.0 or norm_b == 0.0:
            return 1.0
        return float(1.0 - np.dot(a, b) / (norm_a * norm_b))
