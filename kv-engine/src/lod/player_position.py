from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Optional

import numpy as np
import structlog

log = structlog.get_logger(__name__)


def compute_player_position(
    query_embedding: list[float],
    goal_embeddings: Optional[list[list[float]]],
    task_embeddings: Optional[list[list[float]]],
    conversation_centroid: Optional[list[float]],
    previous_position: Optional[list[float]],
    weights: dict[str, float],
    effective_momentum: float = 0.0,
) -> list[float]:
    """Weighted blend of embedding inputs, normalised to a unit vector.

    Each input may be None and is simply skipped. The remaining weights are
    re-normalised so they always sum to 1.
    """
    dim = len(query_embedding)
    components: list[tuple[str, np.ndarray]] = []

    _maybe_add(components, "query", query_embedding, dim)
    if goal_embeddings:
        goal_centroid = _centroid(goal_embeddings)
        _maybe_add(components, "goal", goal_centroid, dim)
    if task_embeddings:
        task_centroid = _centroid(task_embeddings)
        _maybe_add(components, "task", task_centroid, dim)
    _maybe_add(components, "conversation", conversation_centroid, dim)

    if not components:
        return [0.0] * dim

    total_w = sum(weights.get(name, 0.0) for name, _ in components)
    if total_w == 0.0:
        total_w = 1.0

    blended = np.zeros(dim, dtype=np.float64)
    for name, vec in components:
        w = weights.get(name, 0.0) / total_w
        blended += w * vec

    if previous_position is not None and effective_momentum > 0.0:
        prev = np.array(previous_position, dtype=np.float64)
        blended = (1.0 - effective_momentum) * blended + effective_momentum * prev

    norm = np.linalg.norm(blended)
    if norm > 0.0:
        blended = blended / norm

    return blended.tolist()


def compute_conversation_centroid(
    turn_embeddings: list[list[float]],
) -> Optional[list[float]]:
    if not turn_embeddings:
        return None
    return _centroid(turn_embeddings).tolist()


def compute_effective_momentum(
    momentum_factor: float,
    last_interaction_time: Optional[str],
) -> float:
    """Decay momentum with a half-life of 1 hour.

    Formula: momentum_factor * 2^(-inactivity_hours / 1.0)
    Returns 0.0 if last_interaction_time is None or inactivity exceeds 168 h.
    """
    if last_interaction_time is None:
        return 0.0

    try:
        last_dt = datetime.fromisoformat(last_interaction_time)
    except (ValueError, TypeError):
        return 0.0

    if last_dt.tzinfo is None:
        last_dt = last_dt.replace(tzinfo=timezone.utc)

    now = datetime.now(timezone.utc)
    inactivity_hours = (now - last_dt).total_seconds() / 3600.0

    if inactivity_hours > 168.0:
        return 0.0

    return momentum_factor * math.pow(2.0, -inactivity_hours / 1.0)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _centroid(vectors: list[list[float]]) -> np.ndarray:
    arr = np.array(vectors, dtype=np.float64)
    return arr.mean(axis=0)


def _maybe_add(
    components: list[tuple[str, np.ndarray]],
    name: str,
    vec: Optional[list[float] | np.ndarray],
    dim: int,
) -> None:
    if vec is None:
        return
    a = np.array(vec, dtype=np.float64) if not isinstance(vec, np.ndarray) else vec
    if a.shape != (dim,):
        return
    components.append((name, a))
