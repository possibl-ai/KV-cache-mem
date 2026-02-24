"""
LOD Parameter Sweep — measures how decay_factor affects recall accuracy,
latency, and position usage across a range of values.
"""

from __future__ import annotations

import asyncio
import time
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

DECAY_FACTORS = [0.5, 1.0, 2.0, 3.0, 5.0]
QUESTIONS_PER_FACTOR = 3


def _pick_questions(knowledge: list[dict], n: int) -> list[dict]:
    """Round-robin pick *n* question dicts from the knowledge fixtures."""
    questions: list[dict] = []
    for node in knowledge:
        for q in node["questions"]:
            questions.append(q)
    return questions[:n]


async def _run(api_url: str) -> dict[str, Any]:
    questions = _pick_questions(KNOWLEDGE, QUESTIONS_PER_FACTOR)

    async with httpx.AsyncClient() as client:
        memory_ids = await write_test_memories(client, api_url, KNOWLEDGE[:5])

        try:
            results_table: list[dict[str, Any]] = []

            for decay in DECAY_FACTORS:
                accuracies: list[float] = []
                latencies: list[float] = []
                positions_used: list[int] = []

                for q in questions:
                    body = make_generate_body(q["query"], decay_factor=decay)
                    t0 = time.perf_counter()
                    resp = await client.post(
                        f"{api_url}/v1/generate",
                        json=body,
                        timeout=60.0,
                    )
                    wall_ms = (time.perf_counter() - t0) * 1000
                    resp.raise_for_status()
                    data = resp.json()

                    answer = data.get("text", "") or ""
                    trace = data.get("trace", {})

                    acc = score_answer(answer, q["expected_keywords"])
                    accuracies.append(acc)

                    trace_elapsed = trace.get("elapsed_ms", wall_ms)
                    latencies.append(trace_elapsed)
                    positions_used.append(trace.get("total_positions_used", 0))

                results_table.append({
                    "decay_factor": decay,
                    "avg_accuracy": round(sum(accuracies) / len(accuracies), 4),
                    "avg_latency_ms": round(sum(latencies) / len(latencies), 1),
                    "avg_positions_used": round(
                        sum(positions_used) / len(positions_used), 1
                    ),
                })

        finally:
            await delete_test_memories(client, api_url, memory_ids)

    return {
        "suite": "lod_sweep",
        "decay_factors_tested": DECAY_FACTORS,
        "questions_per_factor": QUESTIONS_PER_FACTOR,
        "results": results_table,
    }


def run(api_url: str) -> dict[str, Any]:
    """Synchronous entry point."""
    return asyncio.run(_run(api_url))


if __name__ == "__main__":
    import argparse, json

    parser = argparse.ArgumentParser(description="LOD Parameter Sweep")
    parser.add_argument("--api-url", default="http://localhost:9090")
    args = parser.parse_args()
    result = run(args.api_url)
    print(json.dumps(result, indent=2))
