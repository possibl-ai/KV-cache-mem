#!/usr/bin/env python3
"""
Scale test: Load SQuAD passages into the KV-Engine memory field,
then query and measure recall accuracy + latency.

Usage:
    python -m tests.scale_test --api-url http://localhost:9090 --num-passages 50 --num-queries 20
"""

import argparse
import json
import random
import time
import uuid
from pathlib import Path

import httpx

SQUAD_PATH = Path(__file__).parent / "datasets" / "squad-dev.json"
SCOPE_ID = f"scale-{uuid.uuid4().hex[:8]}"
AGENT_ID = "scale-test"


def load_squad_passages(n: int) -> list[dict]:
    """Load n SQuAD passages with answerable questions."""
    with open(SQUAD_PATH) as f:
        data = json.load(f)

    passages = []
    for article in data["data"]:
        for para in article["paragraphs"]:
            answerable = [
                qa for qa in para["qas"]
                if not qa.get("is_impossible", False)
            ]
            if not answerable:
                continue
            passages.append({
                "title": article["title"],
                "context": para["context"],
                "questions": [
                    {"q": qa["question"], "answer": qa["answers"][0]["text"]}
                    for qa in answerable[:3]
                ],
            })
            if len(passages) >= n:
                return passages
    return passages


def write_memory(client: httpx.Client, passage: dict, idx: int) -> dict:
    """Write a SQuAD passage as a memory node."""
    t0 = time.time()
    resp = client.post("/v1/memories", json={
        "scope": "tenant",
        "scope_id": SCOPE_ID,
        "agent_id": AGENT_ID,
        "topic_id": f"squad-{idx}",
        "topic_label": passage["title"],
        "content": passage["context"],
    })
    dt = time.time() - t0

    if resp.status_code != 201:
        return {"ok": False, "error": resp.text[:200], "time_s": dt}

    d = resp.json()
    return {
        "ok": True,
        "memory_id": d["memory_id"],
        "seed_tokens": d["seed_tokens"],
        "seed_preview": d["seed"][:100],
        "time_s": dt,
    }


def generate_query(client: httpx.Client, question: str, max_tokens: int = 40, relevance_threshold: float = 0.6) -> dict:
    """Query the memory field."""
    t0 = time.time()
    resp = client.post("/v1/generate", json={
        "scope": {"platform": True, "org_id": "test", "tenant_id": SCOPE_ID, "user_id": "test"},
        "agent_id": AGENT_ID,
        "query": question + " /no_think",
        "conversation_turns": [],
        "agent_config": {
            "agent_id": AGENT_ID,
            "personality_seed": "Answer based ONLY on the memory context provided. Be specific. Quote exact facts, dates, names, and numbers from the context.",
            "tool_definitions_json": "[]",
            "lod_config": {"relevance_threshold": relevance_threshold, "decay_factor": 3.0, "max_positions_per_node": 500},
        },
        "goal_topic_ids": [],
        "task_topic_ids": [],
        "model_tier": "balanced",
        "max_tokens": max_tokens,
        "temperature": 0,
        "position_budget": 8192,
    })
    dt = time.time() - t0

    if resp.status_code != 200:
        return {"ok": False, "error": resp.text[:200], "time_s": dt}

    d = resp.json()
    text = d.get("text", "")
    if "</think>" in text:
        text = text.split("</think>")[-1].strip()

    trace = d.get("trace", {})
    return {
        "ok": True,
        "text": text,
        "time_s": dt,
        "memories_searched": trace.get("memories_searched", 0),
        "positions_used": trace.get("total_positions_used", 0),
        "prompt_tokens": trace.get("prompt_tokens", 0),
        "completion_tokens": trace.get("completion_tokens", 0),
        "stage_timings": trace.get("stage_timings_ms", {}),
    }


def score_answer(response_text: str, expected_answer: str) -> dict:
    """Check if the expected answer appears in the response."""
    resp_lower = response_text.lower()
    ans_lower = expected_answer.lower()

    exact_match = ans_lower in resp_lower

    # Partial match: check if key words from answer appear
    answer_words = set(ans_lower.split())
    matched_words = {w for w in answer_words if w in resp_lower}
    word_overlap = len(matched_words) / max(len(answer_words), 1)

    return {
        "exact_match": exact_match,
        "word_overlap": round(word_overlap, 2),
        "expected": expected_answer,
    }


def cleanup(client: httpx.Client, memory_ids: list[str]):
    for mid in memory_ids:
        try:
            client.delete(f"/v1/memories/{mid}")
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(description="KV-Engine Scale Test")
    parser.add_argument("--api-url", required=True)
    parser.add_argument("--num-passages", type=int, default=50)
    parser.add_argument("--num-queries", type=int, default=20)
    args = parser.parse_args()

    client = httpx.Client(base_url=args.api_url, timeout=120.0)
    passages = load_squad_passages(args.num_passages)
    print(f"Loaded {len(passages)} SQuAD passages")
    print(f"Scope: {SCOPE_ID}")
    print()

    # Phase 1: Write memories
    print(f"=== Phase 1: Writing {len(passages)} memories ===")
    memory_ids = []
    write_times = []
    write_errors = 0

    for i, p in enumerate(passages):
        result = write_memory(client, p, i)
        if result["ok"]:
            memory_ids.append(result["memory_id"])
            write_times.append(result["time_s"])
            if (i + 1) % 10 == 0:
                avg = sum(write_times[-10:]) / min(10, len(write_times[-10:]))
                print(f"  Written {i+1}/{len(passages)} ({avg:.1f}s avg)")
        else:
            write_errors += 1
            print(f"  ERROR on {i}: {result['error'][:100]}")

    print(f"\nWrite complete: {len(memory_ids)} memories, {write_errors} errors")
    if write_times:
        print(f"  Avg write time: {sum(write_times)/len(write_times):.1f}s")
        print(f"  Total write time: {sum(write_times):.0f}s")
    print()

    # Phase 2: Query
    print(f"=== Phase 2: Querying {args.num_queries} questions ===")

    # Select random questions from passages we successfully wrote
    all_questions = []
    for i, p in enumerate(passages[:len(memory_ids)]):
        for qa in p["questions"]:
            all_questions.append({
                "topic": p["title"],
                "question": qa["q"],
                "expected": qa["answer"],
            })

    random.seed(42)
    selected = random.sample(all_questions, min(args.num_queries, len(all_questions)))

    results = []
    for j, sq in enumerate(selected):
        gen = generate_query(client, sq["question"])
        if gen["ok"]:
            score = score_answer(gen["text"], sq["expected"])
            results.append({
                "topic": sq["topic"],
                "question": sq["question"],
                "expected": sq["expected"],
                "response": gen["text"][:200],
                "exact_match": score["exact_match"],
                "word_overlap": score["word_overlap"],
                "time_s": gen["time_s"],
                "memories_searched": gen["memories_searched"],
                "positions_used": gen["positions_used"],
                "prompt_tokens": gen["prompt_tokens"],
                "stage_timings": gen["stage_timings"],
            })
            status = "HIT" if score["exact_match"] else f"PARTIAL({score['word_overlap']:.0%})"
            print(f"  [{j+1}/{len(selected)}] {gen['time_s']:.1f}s {status} | {sq['question'][:50]}... -> {gen['text'][:60]}...")
        else:
            print(f"  [{j+1}] ERROR: {gen['error'][:100]}")

    # Phase 3: Report
    print()
    print("=" * 70)
    print("  SCALE TEST RESULTS")
    print("=" * 70)

    if results:
        exact_matches = sum(1 for r in results if r["exact_match"])
        partial_matches = sum(1 for r in results if r["word_overlap"] >= 0.5)
        avg_time = sum(r["time_s"] for r in results) / len(results)
        avg_overlap = sum(r["word_overlap"] for r in results) / len(results)
        avg_memories = sum(r["memories_searched"] for r in results) / len(results)
        avg_positions = sum(r["positions_used"] for r in results) / len(results)
        avg_prompt = sum(r["prompt_tokens"] for r in results) / len(results)

        # Stage timing averages
        all_stages = {}
        for r in results:
            for k, v in r.get("stage_timings", {}).items():
                all_stages.setdefault(k, []).append(v)

        print(f"\n  Memories written: {len(memory_ids)}")
        print(f"  Questions tested: {len(results)}")
        print(f"  Exact match rate: {exact_matches}/{len(results)} ({100*exact_matches/len(results):.0f}%)")
        print(f"  Partial match (>50% words): {partial_matches}/{len(results)} ({100*partial_matches/len(results):.0f}%)")
        print(f"  Avg word overlap: {avg_overlap:.0%}")
        print(f"  Avg response time: {avg_time:.1f}s")
        print(f"  Avg memories searched: {avg_memories:.0f}")
        print(f"  Avg positions used: {avg_positions:.0f}")
        print(f"  Avg prompt tokens: {avg_prompt:.0f}")
        print(f"\n  Stage timing averages:")
        for stage, vals in sorted(all_stages.items()):
            print(f"    {stage:20s}  {sum(vals)/len(vals):8.1f}ms")
        print(f"    {'TOTAL':20s}  {avg_time*1000:8.1f}ms")

    # Save results
    output_dir = Path(__file__).parent / "results"
    output_dir.mkdir(exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S")
    output_file = output_dir / f"scale_test_{ts}.json"
    with open(output_file, "w") as f:
        json.dump({
            "config": {"passages": len(memory_ids), "queries": len(results), "scope_id": SCOPE_ID},
            "write_stats": {
                "count": len(memory_ids),
                "errors": write_errors,
                "avg_time_s": sum(write_times) / len(write_times) if write_times else 0,
            },
            "query_results": results,
        }, f, indent=2)
    print(f"\n  Results saved to {output_file}")

    # Cleanup
    print(f"\n  Cleaning up {len(memory_ids)} test memories...")
    cleanup(client, memory_ids)
    print("  Done.")


if __name__ == "__main__":
    main()
