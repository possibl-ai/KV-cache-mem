"""
Parameter Optimizer — runs targeted sweeps and recommends optimal
decay_factor and position_budget settings.

CLI:
    python -m tests.tuner --api-url http://localhost:9090
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path
from typing import Any

import httpx

from tests.fixtures import (
    KNOWLEDGE,
    SCOPE_CONFIG,
    make_generate_body,
    score_answer,
    write_test_memories,
    delete_test_memories,
)
from tests.suites.lod_sweep import DECAY_FACTORS

RESULTS_DIR = Path(__file__).resolve().parent / "results"

# ---------------------------------------------------------------------------
# LOD Tuner
# ---------------------------------------------------------------------------

LATENCY_THRESHOLD_MS = 10_000


async def _lod_tuner(api_url: str, latency_threshold_ms: float = LATENCY_THRESHOLD_MS) -> dict[str, Any]:
    """Run the LOD sweep and find the best decay_factor.

    Best = highest accuracy among candidates whose avg latency < threshold.
    """
    from tests.suites.lod_sweep import _run as run_lod_sweep

    sweep = await run_lod_sweep(api_url)
    results = sweep["results"]

    eligible = [r for r in results if r["avg_latency_ms"] < latency_threshold_ms]
    if not eligible:
        eligible = results

    best = max(eligible, key=lambda r: r["avg_accuracy"])

    return {
        "tuner": "lod_decay_factor",
        "latency_threshold_ms": latency_threshold_ms,
        "sweep_results": results,
        "recommendation": {
            "decay_factor": best["decay_factor"],
            "avg_accuracy": best["avg_accuracy"],
            "avg_latency_ms": best["avg_latency_ms"],
            "avg_positions_used": best["avg_positions_used"],
        },
    }


def run_lod_tuner(api_url: str) -> dict[str, Any]:
    """Synchronous entry point for LOD tuner."""
    return asyncio.run(_lod_tuner(api_url))


# ---------------------------------------------------------------------------
# Position Budget Tuner
# ---------------------------------------------------------------------------

BUDGET_SIZES = [5, 10, 20, 50]
ACCURACY_TARGET = 0.80
BUDGET_QUESTIONS_COUNT = 3


def _pick_questions(n: int) -> list[dict]:
    out: list[dict] = []
    for node in KNOWLEDGE:
        for q in node["questions"]:
            out.append(q)
            if len(out) >= n:
                return out
    return out


async def _position_budget_tuner(api_url: str) -> dict[str, Any]:
    questions = _pick_questions(BUDGET_QUESTIONS_COUNT)

    async with httpx.AsyncClient() as client:
        memory_ids = await write_test_memories(client, api_url, KNOWLEDGE[:5])

        try:
            budget_results: list[dict[str, Any]] = []

            for budget in BUDGET_SIZES:
                accuracies: list[float] = []

                for q in questions:
                    body = make_generate_body(
                        q["query"],
                        position_budget=budget,
                    )
                    resp = await client.post(
                        f"{api_url}/v1/generate",
                        json=body,
                        timeout=60.0,
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    answer = data.get("text", "") or ""
                    accuracies.append(score_answer(answer, q["expected_keywords"]))

                avg_acc = sum(accuracies) / len(accuracies) if accuracies else 0.0
                budget_results.append({
                    "position_budget": budget,
                    "avg_accuracy": round(avg_acc, 4),
                    "meets_target": avg_acc >= ACCURACY_TARGET,
                })

        finally:
            await delete_test_memories(client, api_url, memory_ids)

    passing = [r for r in budget_results if r["meets_target"]]
    recommended = min(passing, key=lambda r: r["position_budget"]) if passing else None

    return {
        "tuner": "position_budget",
        "accuracy_target": ACCURACY_TARGET,
        "budget_sizes_tested": BUDGET_SIZES,
        "results": budget_results,
        "recommendation": (
            {
                "min_position_budget": recommended["position_budget"],
                "avg_accuracy": recommended["avg_accuracy"],
            }
            if recommended
            else {"message": f"No budget achieved >{ACCURACY_TARGET:.0%} accuracy"}
        ),
    }


def run_position_budget_tuner(api_url: str) -> dict[str, Any]:
    """Synchronous entry point for position budget tuner."""
    return asyncio.run(_position_budget_tuner(api_url))


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _save(name: str, data: dict) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / f"{name}.json"
    path.write_text(json.dumps(data, indent=2))
    return path


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="KV-Engine Parameter Optimizer")
    parser.add_argument("--api-url", default="http://localhost:9090")
    parser.add_argument(
        "--suite",
        choices=["lod", "budget", "all"],
        default="all",
        help="Which tuner to run",
    )
    args = parser.parse_args()

    if args.suite in ("lod", "all"):
        print("=" * 60)
        print("  LOD Decay-Factor Tuner")
        print("=" * 60)
        lod_result = run_lod_tuner(args.api_url)
        path = _save("tuner_lod", lod_result)
        rec = lod_result["recommendation"]
        print(f"\n  Recommended decay_factor: {rec['decay_factor']}")
        print(f"  Avg accuracy:            {rec['avg_accuracy']:.2%}")
        print(f"  Avg latency:             {rec['avg_latency_ms']:.0f} ms")
        print(f"  Avg positions used:      {rec['avg_positions_used']:.0f}")
        print(f"\n  Saved → {path}\n")

    if args.suite in ("budget", "all"):
        print("=" * 60)
        print("  Position Budget Tuner")
        print("=" * 60)
        budget_result = run_position_budget_tuner(args.api_url)
        path = _save("tuner_budget", budget_result)
        rec = budget_result["recommendation"]
        if "min_position_budget" in rec:
            print(f"\n  Min budget for >{ACCURACY_TARGET:.0%}: {rec['min_position_budget']}")
            print(f"  Avg accuracy at min:     {rec['avg_accuracy']:.2%}")
        else:
            print(f"\n  {rec['message']}")
        print(f"\n  Saved → {path}\n")


if __name__ == "__main__":
    main()
