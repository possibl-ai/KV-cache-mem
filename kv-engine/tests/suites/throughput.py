"""
Throughput Test — fires concurrent generate requests at increasing
concurrency levels and measures RPS, percentile latencies, and error rate.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

from tests.fixtures import (
    KNOWLEDGE,
    make_generate_body,
    write_test_memories,
    delete_test_memories,
)

CONCURRENCY_LEVELS = [1, 2, 5, 10]
QUERY = "Tell me about the Transformer architecture and its key components."


async def _fire_one(
    client: httpx.AsyncClient,
    api_url: str,
    body: dict,
) -> dict[str, Any]:
    """Send a single generate request and return timing + status."""
    t0 = time.perf_counter()
    try:
        resp = await client.post(
            f"{api_url}/v1/generate",
            json=body,
            timeout=120.0,
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000
        return {
            "status": resp.status_code,
            "elapsed_ms": elapsed_ms,
            "error": None if resp.is_success else resp.text[:200],
        }
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - t0) * 1000
        return {
            "status": 0,
            "elapsed_ms": elapsed_ms,
            "error": str(exc)[:200],
        }


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    values = sorted(values)
    idx = (p / 100.0) * (len(values) - 1)
    lo = int(idx)
    hi = min(lo + 1, len(values) - 1)
    frac = idx - lo
    return values[lo] + frac * (values[hi] - values[lo])


async def _run(api_url: str) -> dict[str, Any]:
    async with httpx.AsyncClient() as client:
        memory_ids = await write_test_memories(client, api_url, KNOWLEDGE[:3])

        try:
            body = make_generate_body(QUERY)
            results_table: list[dict[str, Any]] = []

            for n in CONCURRENCY_LEVELS:
                t_start = time.perf_counter()
                tasks = [_fire_one(client, api_url, body) for _ in range(n)]
                outcomes = await asyncio.gather(*tasks)
                total_time_s = time.perf_counter() - t_start

                latencies = [o["elapsed_ms"] for o in outcomes]
                errors = sum(1 for o in outcomes if o["error"] is not None)

                results_table.append({
                    "concurrency": n,
                    "rps": round(n / total_time_s, 2) if total_time_s > 0 else 0,
                    "p50_ms": round(_percentile(latencies, 50), 1),
                    "p95_ms": round(_percentile(latencies, 95), 1),
                    "error_rate": round(errors / n, 4),
                    "total_time_s": round(total_time_s, 2),
                })

        finally:
            await delete_test_memories(client, api_url, memory_ids)

    return {
        "suite": "throughput",
        "concurrency_levels": CONCURRENCY_LEVELS,
        "query": QUERY,
        "results": results_table,
    }


def run(api_url: str) -> dict[str, Any]:
    """Synchronous entry point."""
    return asyncio.run(_run(api_url))


if __name__ == "__main__":
    import argparse, json

    parser = argparse.ArgumentParser(description="Throughput Test")
    parser.add_argument("--api-url", default="http://localhost:9090")
    args = parser.parse_args()
    result = run(args.api_url)
    print(json.dumps(result, indent=2))
