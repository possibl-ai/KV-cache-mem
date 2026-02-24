"""
Baseline vs Memory suite — compares generate quality with and without memory.

For each knowledge node:
  1. Ask every associated question WITHOUT memory (using an isolated scope
     that has no memories written to it).
  2. Write the knowledge node to memory.

After all nodes are written, ask every question again WITH memory.
Score each answer and return a side-by-side comparison table.
"""

from __future__ import annotations

from uuid import uuid4

import httpx

from tests import fixtures


def _generate(
    client: httpx.Client,
    scope_id: str,
    query: str,
    position_budget: int = 4096,
) -> dict:
    resp = client.post("/v1/generate", json={
        "scope": {
            "platform": False,
            "org_id": "",
            "tenant_id": "",
            "user_id": scope_id,
        },
        "query": query,
        "conversation_turns": [],
        "agent_config": fixtures.AGENT_CONFIG,
        "goal_topic_ids": [],
        "task_topic_ids": [],
        "model_tier": "balanced",
        "max_tokens": 300,
        "temperature": 0.2,
        "position_budget": position_budget,
    })
    resp.raise_for_status()
    return resp.json()


def run(api_url: str) -> dict:
    base = api_url.rstrip("/")
    memory_scope_id = f"test-{uuid4().hex[:8]}"
    baseline_scope_id = f"test-baseline-{uuid4().hex[:8]}"
    agent_id = fixtures.AGENT_ID
    created_memory_ids: list[str] = []

    client = httpx.Client(base_url=base, timeout=120.0)

    try:
        # -- Phase 1: Baseline answers (no memory) -----------------------
        baseline_answers: dict[str, dict] = {}
        for q in fixtures.ALL_QUESTIONS:
            key = f"{q['topic_id']}::{q['query']}"
            data = _generate(client, baseline_scope_id, q["query"])
            answer = data.get("text") or ""
            score = fixtures.score_answer(answer, q["expected_keywords"])
            baseline_answers[key] = {
                "answer": answer,
                "score": score,
            }

        # -- Phase 2: Write all knowledge nodes to memory -----------------
        for node in fixtures.KNOWLEDGE:
            resp = client.post("/v1/memories", json={
                "scope": "user",
                "scope_id": memory_scope_id,
                "agent_id": agent_id,
                "topic_id": node["topic_id"],
                "topic_label": node["topic_label"],
                "content": node["content"],
            })
            resp.raise_for_status()
            created_memory_ids.append(resp.json()["memory_id"])

        # -- Phase 3: Memory-augmented answers ----------------------------
        memory_answers: dict[str, dict] = {}
        for q in fixtures.ALL_QUESTIONS:
            key = f"{q['topic_id']}::{q['query']}"
            data = _generate(client, memory_scope_id, q["query"])
            answer = data.get("text") or ""
            score = fixtures.score_answer(answer, q["expected_keywords"])
            memory_answers[key] = {
                "answer": answer,
                "score": score,
                "memories_searched": data["trace"]["memories_searched"],
                "positions_used": data["trace"]["total_positions_used"],
            }

        # -- Build comparison table ----------------------------------------
        comparisons: list[dict] = []
        for q in fixtures.ALL_QUESTIONS:
            key = f"{q['topic_id']}::{q['query']}"
            bl = baseline_answers[key]
            mem = memory_answers[key]
            comparisons.append({
                "topic_id": q["topic_id"],
                "question": q["query"],
                "expected_keywords": q["expected_keywords"],
                "baseline_answer": bl["answer"],
                "baseline_score": bl["score"],
                "memory_answer": mem["answer"],
                "memory_score": mem["score"],
                "improvement": round(mem["score"] - bl["score"], 3),
                "memories_searched": mem["memories_searched"],
                "positions_used": mem["positions_used"],
            })

        baseline_avg = _avg([c["baseline_score"] for c in comparisons])
        memory_avg = _avg([c["memory_score"] for c in comparisons])

        return {
            "suite": "baseline",
            "memory_scope_id": memory_scope_id,
            "baseline_scope_id": baseline_scope_id,
            "total_questions": len(comparisons),
            "baseline_avg_score": baseline_avg,
            "memory_avg_score": memory_avg,
            "improvement_avg": round(memory_avg - baseline_avg, 3),
            "comparisons": comparisons,
        }

    finally:
        for mid in created_memory_ids:
            try:
                client.delete(f"/v1/memories/{mid}")
            except httpx.HTTPError:
                pass
        client.close()


def _avg(values: list[float]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 3)
