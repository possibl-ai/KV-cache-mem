"""
L18 Orthogonal Array Viewpoint Generation

Produces 18 diverse viewpoints in embedding space by modulating the
4 factor weights (query, goal, task, conversation) across the Taguchi
L18(2^1 x 3^7) orthogonal array rows. Each viewpoint represents a
different weighting of what "relevant" means.

A node only needs to be close to ONE of the 18 viewpoints to be
considered relevant. This prevents semantic tunnel vision where only
query-similar nodes survive -- goal-relevant, task-relevant, and
conversation-relevant nodes get found by their respective viewpoints.
"""

from __future__ import annotations

from typing import Optional

import numpy as np

from .player_position import compute_player_position

# Taguchi L18 orthogonal array (18 runs x 8 columns).
# Column 0 is binary (2 levels), columns 1-7 are three-level.
L18_ARRAY: list[list[int]] = [
    [0, 0, 0, 0, 0, 0, 0, 0],
    [0, 0, 1, 1, 1, 1, 1, 1],
    [0, 0, 2, 2, 2, 2, 2, 2],
    [0, 1, 0, 0, 1, 1, 2, 2],
    [0, 1, 1, 1, 2, 2, 0, 0],
    [0, 1, 2, 2, 0, 0, 1, 1],
    [0, 2, 0, 1, 0, 2, 1, 2],
    [0, 2, 1, 2, 1, 0, 2, 0],
    [0, 2, 2, 0, 2, 1, 0, 1],
    [1, 0, 0, 2, 1, 2, 0, 1],
    [1, 0, 1, 0, 2, 0, 1, 2],
    [1, 0, 2, 1, 0, 1, 2, 0],
    [1, 1, 0, 1, 2, 0, 2, 1],
    [1, 1, 1, 2, 0, 1, 0, 2],
    [1, 1, 2, 0, 1, 2, 1, 0],
    [1, 2, 0, 2, 2, 1, 1, 0],
    [1, 2, 1, 0, 0, 2, 2, 1],
    [1, 2, 2, 1, 1, 0, 0, 2],
]

LEVEL_MULTIPLIERS = [0.1, 1.0, 2.0]

# 4 semantic factors mapped to L18 columns 1-4.
# Columns 0, 5, 6, 7 are unused (were metadata factors in the original design).
FACTOR_COLUMNS = {
    "conversation": 1,
    "task": 2,
    "goal": 3,
    "query": 4,
}


def generate_viewpoints(
    player_position: list[float],
    query_embedding: list[float],
    goal_embeddings: Optional[list[list[float]]] = None,
    task_embeddings: Optional[list[list[float]]] = None,
    conversation_centroid: Optional[list[float]] = None,
    previous_position: Optional[list[float]] = None,
    base_weights: Optional[dict[str, float]] = None,
    effective_momentum: float = 0.0,
) -> list[list[float]]:
    """Generate 18 L18-modulated viewpoints in embedding space.

    Each L18 row produces a different weighting of the 4 factors.
    A row with conversation=high, task=low pulls the viewpoint toward
    conversation-relevant nodes. Another row with goal=high, query=low
    pulls toward goal-relevant nodes regardless of query similarity.
    """
    if base_weights is None:
        base_weights = {
            "query": 0.45,
            "goal": 0.20,
            "task": 0.15,
            "conversation": 0.20,
        }

    viewpoints: list[list[float]] = []

    for row in L18_ARRAY:
        modulated = {}
        for factor_name, col_idx in FACTOR_COLUMNS.items():
            level = row[col_idx]
            base_w = base_weights.get(factor_name, 0.2)
            modulated[factor_name] = base_w * LEVEL_MULTIPLIERS[level]

        vp = compute_player_position(
            query_embedding=query_embedding,
            goal_embeddings=goal_embeddings,
            task_embeddings=task_embeddings,
            conversation_centroid=conversation_centroid,
            previous_position=previous_position,
            weights=modulated,
            effective_momentum=effective_momentum,
        )
        viewpoints.append(vp)

    return viewpoints
