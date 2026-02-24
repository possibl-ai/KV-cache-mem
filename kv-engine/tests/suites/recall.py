"""
Memory Recall Quality suite — tests accuracy across position budgets.

Writes all knowledge nodes, then for each question tests recall at different
position_budget values. Scores each answer and builds an accuracy curve.
Also checks for hallucination (the model inventing facts not in any seed).
"""

from __future__ import annotations

from uuid import uuid4

import httpx

from tests import fixtures

POSITION_BUDGETS = [100, 500, 2000, 8000, 32000]


def _generate(
    client: httpx.Client,
    scope_id: str,
    query: str,
    position_budget: int,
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
    scope_id = f"test-{uuid4().hex[:8]}"
    agent_id = fixtures.AGENT_ID
    created_memory_ids: list[str] = []

    all_seed_content = " ".join(node["content"] for node in fixtures.KNOWLEDGE)

    client = httpx.Client(base_url=base, timeout=120.0)

    try:
        # -- Write all knowledge nodes ------------------------------------
        for node in fixtures.KNOWLEDGE:
            resp = client.post("/v1/memories", json={
                "scope": "user",
                "scope_id": scope_id,
                "agent_id": agent_id,
                "topic_id": node["topic_id"],
                "topic_label": node["topic_label"],
                "content": node["content"],
            })
            resp.raise_for_status()
            created_memory_ids.append(resp.json()["memory_id"])

        # -- Test each question at each position budget -------------------
        per_question: list[dict] = []

        for q in fixtures.ALL_QUESTIONS:
            budget_results: list[dict] = []

            for budget in POSITION_BUDGETS:
                data = _generate(client, scope_id, q["query"], budget)
                answer = data.get("text") or ""
                score = fixtures.score_answer(answer, q["expected_keywords"])
                hallucinations = fixtures.check_hallucination(answer, all_seed_content)

                budget_results.append({
                    "position_budget": budget,
                    "answer": answer,
                    "score": score,
                    "positions_used": data["trace"]["total_positions_used"],
                    "memories_searched": data["trace"]["memories_searched"],
                    "hallucinations": hallucinations,
                })

            per_question.append({
                "topic_id": q["topic_id"],
                "question": q["query"],
                "expected_keywords": q["expected_keywords"],
                "results_by_budget": budget_results,
            })

        # -- Build accuracy curve -----------------------------------------
        accuracy_curve: dict[int, dict] = {}
        for budget in POSITION_BUDGETS:
            scores_at_budget = []
            hallucination_count = 0
            for pq in per_question:
                for br in pq["results_by_budget"]:
                    if br["position_budget"] == budget:
                        scores_at_budget.append(br["score"])
                        hallucination_count += len(br["hallucinations"])
                        break

            accuracy_curve[budget] = {
                "avg_score": _avg(scores_at_budget),
                "perfect_recall": sum(1 for s in scores_at_budget if s >= 1.0),
                "total_questions": len(scores_at_budget),
                "hallucination_count": hallucination_count,
            }

        return {
            "suite": "recall",
            "scope_id": scope_id,
            "position_budgets": POSITION_BUDGETS,
            "total_questions": len(per_question),
            "accuracy_curve": accuracy_curve,
            "per_question": per_question,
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
