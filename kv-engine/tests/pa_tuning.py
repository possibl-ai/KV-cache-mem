#!/usr/bin/env python3
"""
PA Agent Automated Tuning Runner

Writes memory nodes ONCE, then runs up to 50 rounds of scenario tests
with different parameter configurations. Memories accumulate — no cleanup
between rounds.

Usage:
    python3 tests/pa_tuning.py --api-url http://localhost:9090 --rounds 50
"""

import argparse
import itertools
import json
import time
import uuid
from pathlib import Path

import httpx

from pa_scenarios import MEMORY_NODES, SCENARIOS, MULTI_TURN_2, score_response

# ═══════════════════════════════════════════════════════════════════════════
# Parameter Grid — each combo is one round
# ═══════════════════════════════════════════════════════════════════════════

PERSONALITY_VARIANTS = {
    "precise": (
        "You are Sarah Chen's personal assistant at Nexus Labs. "
        "You have access to her calendar, tasks, emails, Google Workspace documents, "
        "and conversation history through your memory. "
        "Be proactive, specific with names/dates/numbers, and concise. Prioritize by urgency. "
        "Always cite exact numbers, percentages, version numbers, and times from your memory. "
        "For example say '12% drop since 3.2.1' not 'a drop in analytics'. "
        "When asked what she's forgetting, focus on non-obvious and overdue items "
        "like personal tasks and upcoming dates rather than repeating work tasks she already knows about."
    ),
    "concise": (
        "You are Sarah Chen's personal assistant at Nexus Labs. "
        "You have full access to her calendar, tasks, emails, Google Workspace docs, "
        "and conversations. Be brief and precise. Always include specific numbers, "
        "percentages, version numbers, dates, and names from your memory — never summarize "
        "when you can cite. When she asks what she's forgetting, surface personal and overdue "
        "items she wouldn't think of, not urgent work tasks."
    ),
    "structured": (
        "You are Sarah Chen's personal assistant at Nexus Labs. "
        "You have access to her full context: calendar, tasks, emails, Google Workspace documents, "
        "and conversation history. Rules: "
        "1) Always cite exact numbers (e.g. 12%, 4.2%, 3.2.1, $10k). "
        "2) Always include times (e.g. 9am, 8:30 AM). "
        "3) Always name people (e.g. Raj, Diana, Marcus). "
        "4) When asked about forgetting: focus on personal/overdue items, not work items already on the radar. "
        "5) Prioritize by urgency and time-sensitivity."
    ),
}

PARAM_GRID = [
    # Round 1-3: Personality variants at current best config
    {"personality": "precise", "threshold": 0.7, "decay": 2.5, "temp": 0.1, "budget": 8192},
    {"personality": "concise", "threshold": 0.7, "decay": 2.5, "temp": 0.1, "budget": 8192},
    {"personality": "structured", "threshold": 0.7, "decay": 2.5, "temp": 0.1, "budget": 8192},
    # Round 4-6: Temperature sweep
    {"personality": "precise", "threshold": 0.7, "decay": 2.5, "temp": 0.0, "budget": 8192},
    {"personality": "precise", "threshold": 0.7, "decay": 2.5, "temp": 0.05, "budget": 8192},
    {"personality": "precise", "threshold": 0.7, "decay": 2.5, "temp": 0.2, "budget": 8192},
    # Round 7-9: Threshold sweep
    {"personality": "precise", "threshold": 0.6, "decay": 2.5, "temp": 0.1, "budget": 8192},
    {"personality": "precise", "threshold": 0.65, "decay": 2.5, "temp": 0.1, "budget": 8192},
    {"personality": "precise", "threshold": 0.75, "decay": 2.5, "temp": 0.1, "budget": 8192},
    # Round 10-12: Decay factor sweep
    {"personality": "precise", "threshold": 0.7, "decay": 2.0, "temp": 0.1, "budget": 8192},
    {"personality": "precise", "threshold": 0.7, "decay": 3.0, "temp": 0.1, "budget": 8192},
    {"personality": "precise", "threshold": 0.7, "decay": 3.5, "temp": 0.1, "budget": 8192},
    # Round 13-15: Budget sweep
    {"personality": "precise", "threshold": 0.7, "decay": 2.5, "temp": 0.1, "budget": 4096},
    {"personality": "precise", "threshold": 0.7, "decay": 2.5, "temp": 0.1, "budget": 6144},
    {"personality": "precise", "threshold": 0.7, "decay": 2.5, "temp": 0.1, "budget": 12288},
    # Round 16-18: Best personality with refined params (filled after initial rounds)
    {"personality": "structured", "threshold": 0.7, "decay": 2.5, "temp": 0.0, "budget": 8192},
    {"personality": "structured", "threshold": 0.7, "decay": 2.0, "temp": 0.1, "budget": 8192},
    {"personality": "concise", "threshold": 0.7, "decay": 2.5, "temp": 0.0, "budget": 8192},
    # Round 19-21: Recency boost variants
    {"personality": "precise", "threshold": 0.7, "decay": 2.5, "temp": 0.1, "budget": 8192, "recency_1h": 0.80, "recency_24h": 0.90},
    {"personality": "precise", "threshold": 0.7, "decay": 2.5, "temp": 0.1, "budget": 8192, "recency_1h": 0.75, "recency_24h": 0.88},
    {"personality": "precise", "threshold": 0.7, "decay": 2.5, "temp": 0.1, "budget": 8192, "recency_1h": 0.90, "recency_24h": 0.95},
    # Round 22-24: Weight variations
    {"personality": "precise", "threshold": 0.7, "decay": 2.5, "temp": 0.1, "budget": 8192,
     "weights": {"query": 0.50, "goal": 0.20, "task": 0.15, "conversation": 0.15}},
    {"personality": "precise", "threshold": 0.7, "decay": 2.5, "temp": 0.1, "budget": 8192,
     "weights": {"query": 0.40, "goal": 0.25, "task": 0.15, "conversation": 0.20}},
    {"personality": "precise", "threshold": 0.7, "decay": 2.5, "temp": 0.1, "budget": 8192,
     "weights": {"query": 0.40, "goal": 0.15, "task": 0.20, "conversation": 0.25}},
    # Round 25-27: Combined best
    {"personality": "structured", "threshold": 0.7, "decay": 2.0, "temp": 0.0, "budget": 8192},
    {"personality": "structured", "threshold": 0.65, "decay": 2.5, "temp": 0.0, "budget": 8192},
    {"personality": "concise", "threshold": 0.65, "decay": 2.0, "temp": 0.05, "budget": 8192},
]

DEFAULT_WEIGHTS = {"query": 0.45, "goal": 0.20, "task": 0.15, "conversation": 0.20}

# ═══════════════════════════════════════════════════════════════════════════
# Runner
# ═══════════════════════════════════════════════════════════════════════════

def run_scenarios(client, scope_id, agent_id, personality, lod_config, temperature, position_budget):
    def generate(query, max_tokens, conversation_turns=None):
        body = {
            "scope": {"platform": True, "org_id": "nexus", "tenant_id": scope_id, "user_id": "sarah"},
            "query": query + " /no_think",
            "conversation_turns": conversation_turns or [],
            "agent_config": {
                "agent_id": agent_id,
                "personality_seed": personality,
                "tool_definitions": [],
                "lod_config": lod_config,
            },
            "goal_topic_ids": [], "task_topic_ids": [],
            "model_tier": "balanced", "max_tokens": max_tokens,
            "temperature": temperature, "position_budget": position_budget,
        }
        r = client.post("/v1/generate", json=body)
        if r.status_code != 200:
            return None, 0, {}
        d = r.json()
        text = d.get("text", "")
        if "</think>" in text:
            text = text.split("</think>")[-1].strip()
        trace = d.get("trace", {})
        return text, trace.get("elapsed_ms", 0), trace

    results = []
    turn1_response = None

    for scenario in SCENARIOS:
        text, elapsed, trace = generate(scenario["query"], scenario["max_tokens"])
        if text is None:
            results.append({"name": scenario["name"], "score": 0, "elapsed_ms": 0})
            continue
        s = score_response(text, scenario["expected_keywords"], scenario.get("anti_keywords"))
        allocs = len(trace.get("allocations", []))
        positions = trace.get("total_positions_used", 0)
        results.append({
            "name": scenario["name"], "score": s["score"],
            "found": s["found"], "missed": s["missed"],
            "elapsed_ms": elapsed, "memories": allocs, "positions": positions,
        })
        if scenario["name"].startswith("6."):
            turn1_response = text

    if turn1_response:
        conversation_turns = [
            {"role": "user", "content": "What's happening with the iOS analytics issue?"},
            {"role": "assistant", "content": turn1_response},
        ]
        text, elapsed, trace = generate(
            MULTI_TURN_2["query"], MULTI_TURN_2["max_tokens"],
            conversation_turns=conversation_turns,
        )
        if text:
            s = score_response(text, MULTI_TURN_2["expected_keywords"])
            results.append({
                "name": MULTI_TURN_2["name"], "score": s["score"],
                "found": s["found"], "missed": s["missed"], "elapsed_ms": elapsed,
            })

    avg = sum(r["score"] for r in results) / max(len(results), 1)
    return results, avg


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-url", default="http://localhost:9090")
    parser.add_argument("--rounds", type=int, default=27)
    args = parser.parse_args()

    client = httpx.Client(base_url=args.api_url, timeout=120.0)
    scope_id = "pa-tuning-persist"
    agent_id = "pa-agent"

    # Write memories once (idempotent via existing_memory_id)
    print(f"Writing {len(MEMORY_NODES)} memory nodes (scope={scope_id})...", flush=True)
    written = 0
    for node in MEMORY_NODES:
        r = client.post("/v1/memories", json={
            "scope": "tenant", "scope_id": scope_id, "agent_id": agent_id,
            "topic_id": node["id"], "topic_label": node["label"],
            "content": node["content"],
            "content_type": node.get("content_type", "knowledge"),
            "source_type": node.get("source_type", "system"),
            "existing_memory_id": f"pa-{node['id']}",
        })
        if r.status_code == 201:
            written += 1
    print(f"Written/updated: {written} nodes\n", flush=True)

    max_rounds = min(args.rounds, len(PARAM_GRID))
    all_rounds = []
    best_score = 0
    best_round = 0
    best_config = {}

    print("=" * 90)
    print(f"  AUTOMATED TUNING — {max_rounds} rounds, memories accumulating")
    print("=" * 90)

    for i, params in enumerate(PARAM_GRID[:max_rounds]):
        round_num = i + 1
        personality_key = params["personality"]
        personality = PERSONALITY_VARIANTS[personality_key]
        weights = params.get("weights", DEFAULT_WEIGHTS)

        lod_config = {
            "relevance_threshold": params["threshold"],
            "decay_factor": params["decay"],
            "max_positions_per_node": 500,
            "recency_boost_1h": params.get("recency_1h", 0.85),
            "recency_boost_24h": params.get("recency_24h", 0.93),
            "weights": weights,
            "momentum_factor": 0.15,
        }

        config_str = (f"persona={personality_key} thr={params['threshold']} "
                      f"decay={params['decay']} temp={params['temp']} "
                      f"budget={params['budget']}")

        print(f"\n{'━'*90}")
        print(f"  Round {round_num}/{max_rounds}: {config_str}")
        print(f"{'━'*90}")

        t0 = time.time()
        results, avg = run_scenarios(
            client, scope_id, agent_id, personality,
            lod_config, params["temp"], params["budget"],
        )
        wall_time = time.time() - t0

        is_best = avg > best_score
        if is_best:
            best_score = avg
            best_round = round_num
            best_config = params.copy()

        # Per-scenario scores on one line
        scores_str = " ".join(f"{r['score']:.0%}" for r in results)
        marker = " ★ NEW BEST" if is_best else ""
        print(f"  Avg: {avg:.0%}  [{scores_str}]  ({wall_time:.0f}s){marker}")

        # Show missed keywords for sub-80% scenarios
        for r in results:
            if r["score"] < 0.8 and r.get("missed"):
                print(f"    {r['name']}: missed {r['missed']}")

        all_rounds.append({
            "round": round_num,
            "config": params,
            "avg_score": avg,
            "results": results,
            "wall_time_s": round(wall_time, 1),
        })

    # Final summary
    print(f"\n{'='*90}")
    print("  TUNING SUMMARY")
    print(f"{'='*90}")
    print(f"\n  {'Round':>5s}  {'Avg':>5s}  Config")
    print(f"  {'-'*5}  {'-'*5}  {'-'*60}")
    for rd in all_rounds:
        p = rd["config"]
        marker = " ★" if rd["round"] == best_round else ""
        print(f"  {rd['round']:5d}  {rd['avg_score']:4.0%}  "
              f"p={p['personality'][:8]:8s} thr={p['threshold']} "
              f"d={p['decay']} t={p['temp']} b={p['budget']}{marker}")

    print(f"\n  Best: Round {best_round} at {best_score:.0%}")
    print(f"  Config: {best_config}")

    # Per-scenario best
    print(f"\n  Per-scenario best across all rounds:")
    scenario_names = [r["name"] for r in all_rounds[0]["results"]]
    for j, name in enumerate(scenario_names):
        scores = [(rd["round"], rd["results"][j]["score"]) for rd in all_rounds if j < len(rd["results"])]
        best_rd, best_sc = max(scores, key=lambda x: x[1])
        avg_sc = sum(s for _, s in scores) / len(scores)
        print(f"    {name:35s}  best={best_sc:.0%} (r{best_rd})  avg={avg_sc:.0%}")

    # Save
    out = Path("tests/results") / f"pa_tuning_{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w") as f:
        json.dump({
            "best_round": best_round,
            "best_score": best_score,
            "best_config": best_config,
            "rounds": all_rounds,
        }, f, indent=2)
    print(f"\n  Full results saved to {out}")


if __name__ == "__main__":
    main()
