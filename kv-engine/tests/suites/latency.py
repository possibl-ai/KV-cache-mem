"""
Latency Profile suite — measures per-stage timing across multiple generate requests.

Writes a small set of test memories, fires generate requests, and collects
stage_timings_ms from each trace to compute p50 / p95 / max percentiles.
"""

from __future__ import annotations

import statistics
from uuid import uuid4

import httpx

from tests import fixtures


def _percentile(data: list[float], pct: float) -> float:
    """Return the pct-th percentile (0–100) of a sorted dataset."""
    if not data:
        return 0.0
    s = sorted(data)
    k = (pct / 100) * (len(s) - 1)
    f = int(k)
    c = f + 1
    if c >= len(s):
        return s[f]
    return s[f] + (k - f) * (s[c] - s[f])


def run(api_url: str, num_requests: int = 5) -> dict:
    base = api_url.rstrip("/")
    scope_id = f"test-{uuid4().hex[:8]}"
    agent_id = fixtures.AGENT_ID
    created_memory_ids: list[str] = []

    client = httpx.Client(base_url=base, timeout=120.0)

    try:
        # -- Write 3 test memories ----------------------------------------
        for node in fixtures.KNOWLEDGE[:3]:
            resp = client.post("/v1/memories", json={
                "scope": "tenant",
                "scope_id": scope_id,
                "agent_id": agent_id,
                "topic_id": node["topic_id"],
                "topic_label": node["topic_label"],
                "content": node["content"],
            })
            resp.raise_for_status()
            created_memory_ids.append(resp.json()["memory_id"])

        # -- Fire generate requests and collect timings --------------------
        all_timings: dict[str, list[float]] = {}
        raw_traces: list[dict] = []

        query = "Summarize the key details about Project Aurora and its migration plan."

        for i in range(num_requests):
            resp = client.post("/v1/generate", json={
                "scope": {
                    "platform": True,
                    "org_id": "test-org",
                    "tenant_id": scope_id,
                    "user_id": "test-user",
                },
                "agent_id": agent_id,
                "query": query,
                "conversation_turns": [],
                "agent_config": fixtures.AGENT_CONFIG,
                "goal_topic_ids": [],
                "task_topic_ids": [],
                "model_tier": "balanced",
                "max_tokens": 300,
                "temperature": 0.3,
                "position_budget": 4096,
            })
            resp.raise_for_status()
            data = resp.json()
            trace = data["trace"]
            raw_traces.append(trace)

            for stage, ms in trace["stage_timings_ms"].items():
                all_timings.setdefault(stage, []).append(ms)

        # -- Compute percentiles ------------------------------------------
        stage_stats: dict[str, dict[str, float]] = {}
        for stage, values in all_timings.items():
            stage_stats[stage] = {
                "p50": round(_percentile(values, 50), 1),
                "p95": round(_percentile(values, 95), 1),
                "max": round(max(values), 1),
                "mean": round(statistics.mean(values), 1),
            }

        total_elapsed = [t["elapsed_ms"] for t in raw_traces]

        return {
            "suite": "latency",
            "scope_id": scope_id,
            "num_requests": num_requests,
            "memories_written": len(created_memory_ids),
            "stage_stats": stage_stats,
            "total_elapsed": {
                "p50": round(_percentile(total_elapsed, 50), 1),
                "p95": round(_percentile(total_elapsed, 95), 1),
                "max": round(max(total_elapsed), 1),
                "mean": round(statistics.mean(total_elapsed), 1),
            },
            "raw_traces": raw_traces,
        }

    finally:
        # -- Cleanup ------------------------------------------------------
        for mid in created_memory_ids:
            try:
                client.delete(f"/v1/memories/{mid}")
            except httpx.HTTPError:
                pass
        client.close()
