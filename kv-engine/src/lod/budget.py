"""
LOD Budget Fitting

Hard cutoff by distance: fill the budget with the closest nodes first.
When the budget runs out, distant nodes get zero — they disappear.
That's LOD. Far things don't get smaller, they vanish.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from .allocator import LODAllocation

log = structlog.get_logger(__name__)

MIN_POSITIONS = 5


def fit_budget(
    allocations: list[LODAllocation],
    position_budget: int,
    max_positions_per_node: int = 500,
) -> list[LODAllocation]:
    """Fill the position budget with closest nodes first. Hard cutoff.

    1. Sort by distance (closest first)
    2. Walk through, accumulating positions
    3. Each node gets min(its_allocation, remaining_budget)
    4. Once budget hits zero, everything else is dropped
    """
    if not allocations:
        return allocations

    sorted_allocs = sorted(allocations, key=lambda a: a.distance)

    result: list[LODAllocation] = []
    remaining = position_budget

    for alloc in sorted_allocs:
        if remaining <= 0:
            break

        positions = min(alloc.positions, alloc.seed_tokens, max_positions_per_node, remaining)

        if positions < MIN_POSITIONS:
            continue

        alloc.positions = positions
        result.append(alloc)
        remaining -= positions

    dropped = len(allocations) - len(result)
    if dropped > 0:
        log.info(
            "lod_budget_cutoff",
            kept=len(result),
            dropped=dropped,
            budget=position_budget,
            used=position_budget - remaining,
        )

    return result
