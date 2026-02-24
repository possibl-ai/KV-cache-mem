"""
Compression Quality — writes each knowledge node, reads back the
compressed seed, and checks how many key facts survived compression.
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from tests.fixtures import (
    KNOWLEDGE,
    SCOPE_CONFIG,
    write_test_memories,
    delete_test_memories,
    read_memory,
)


async def _run(api_url: str) -> dict[str, Any]:
    async with httpx.AsyncClient() as client:
        results_table: list[dict[str, Any]] = []
        all_memory_ids: list[str] = []

        try:
            for node in KNOWLEDGE:
                ids = await write_test_memories(client, api_url, [node])
                all_memory_ids.extend(ids)
                memory_id = ids[0]

                mem = await read_memory(client, api_url, memory_id)
                seed: str = mem.get("seed", "")
                seed_lower = seed.lower()
                seed_tokens = mem.get("seed_tokens", len(seed.split()))

                first_q = node["questions"][0]
                expected = first_q["expected_keywords"]
                hits = sum(1 for kw in expected if kw.lower() in seed_lower)

                results_table.append({
                    "topic": node["topic_label"],
                    "seed_tokens": seed_tokens,
                    "facts_retained": hits,
                    "facts_total": len(expected),
                    "retention_rate": round(hits / len(expected), 4) if expected else 1.0,
                    "seed_preview": seed[:120] + ("…" if len(seed) > 120 else ""),
                })

        finally:
            await delete_test_memories(client, api_url, all_memory_ids)

    avg_retention = (
        sum(r["retention_rate"] for r in results_table) / len(results_table)
        if results_table
        else 0.0
    )

    return {
        "suite": "compression",
        "nodes_tested": len(results_table),
        "avg_retention_rate": round(avg_retention, 4),
        "results": results_table,
    }


def run(api_url: str) -> dict[str, Any]:
    """Synchronous entry point."""
    return asyncio.run(_run(api_url))


if __name__ == "__main__":
    import argparse, json

    parser = argparse.ArgumentParser(description="Compression Quality")
    parser.add_argument("--api-url", default="http://localhost:9090")
    args = parser.parse_args()
    result = run(args.api_url)
    print(json.dumps(result, indent=2))
