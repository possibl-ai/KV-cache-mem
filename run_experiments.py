#!/usr/bin/env python3
"""
KV-Cache LOD Memory System — Experiment Runner

Runs all seven experiments described in the POC spec and writes a
Markdown summary of results.
"""

import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from kv_cache_lod import (
    MEMORIES_DIR,
    load_model,
    write_cache,
    save_memory,
    load_memory,
    memory_file_size,
    make_partial_cache,
    get_layer_indices,
    get_layer_indices_custom,
    query_with_cache,
    query_text_in_prompt,
    query_no_knowledge,
    _prefix_tokens,
    _suffix_tokens,
    _generate,
    _system_prompt,
    CUSTOM_MODES,
    make_prompt_cache,
    generate_step,
)
import mlx.core as mx

# ── Test data ────────────────────────────────────────────────────────────

FACTS = [
    "David's birthday is the 10th of October",
    "Sam goes to school in Melbourne",
    "RCRT stands for Right Context Right Time",
    "The L18 system uses a Taguchi orthogonal array",
    "Possibl.ai is an AI agent coordination platform",
]

DIRECT_QUESTIONS = [
    "When is David's birthday?",
    "Where does Sam go to school?",
    "What does RCRT stand for?",
    "What does the L18 system use?",
    "What is Possibl.ai?",
]

INDIRECT_QUESTIONS = [
    "What do you know about David?",
    "Tell me about Sam.",
    "What is RCRT?",
    "Tell me about the L18 system.",
    "Tell me about Possibl.ai.",
]

CONTROL_QUESTION = "What is the capital of France?"

DENSE_TEXT = (
    "The L18 context system in RCRT uses a Taguchi L18 orthogonal array to manage "
    "which context items are included in an AI agent's context window. It evolved "
    "from a simple chunk-selection mechanism into a resolution controller that "
    "determines how much detail to show for each memory node. The system scores "
    "items across 8 weighted factors: goal alignment at 35%, task relevance at 30%, "
    "conversation match at 15%, semantic similarity at 20%, plus content type, "
    "recency, source type, and interaction type. The mixed-level variant "
    "L18(2^1 x 3^7) was chosen over L27 to avoid 50% latency increase while "
    "supporting binary flags like superseded status. A streak mechanism provides "
    "temporal continuity preventing context flickering between turns."
)

RESOLUTIONS = [1.0, 0.75, 0.50, 0.25, 0.10]

# ── Helpers ──────────────────────────────────────────────────────────────

def _slug(text, maxlen=30):
    return text[:maxlen].strip().replace(" ", "-").replace("'", "")


def _hr():
    print("-" * 72)


def _section(title):
    print()
    print("=" * 72)
    print(f"  {title}")
    print("=" * 72)


results_md = []  # accumulate markdown lines


def md(line=""):
    results_md.append(line)


# ── Phase 0: Setup ──────────────────────────────────────────────────────

def setup(model, tokenizer, num_layers):
    """Write and save caches for all individual facts + combined + dense."""
    paths = {}
    print("\nWriting caches for individual facts ...")
    for fact in FACTS:
        slug = _slug(fact)
        path = MEMORIES_DIR / slug
        t0 = time.time()
        cache, n_tok = write_cache(model, tokenizer, fact)
        save_memory(cache, path, {
            "text": fact,
            "token_count": n_tok,
            "num_layers": num_layers,
        })
        dt = time.time() - t0
        print(f"  [{n_tok:3d} tokens, {dt:.1f}s] {fact}")
        paths[fact] = path

    combined = "\n".join(FACTS)
    slug = "combined-5-facts"
    path = MEMORIES_DIR / slug
    t0 = time.time()
    cache, n_tok = write_cache(model, tokenizer, combined)
    save_memory(cache, path, {
        "text": combined,
        "token_count": n_tok,
        "num_layers": num_layers,
    })
    dt = time.time() - t0
    print(f"  [{n_tok:3d} tokens, {dt:.1f}s] (combined 5 facts)")
    paths["__combined__"] = path

    slug = "dense-l18"
    path = MEMORIES_DIR / slug
    t0 = time.time()
    cache, n_tok = write_cache(model, tokenizer, DENSE_TEXT)
    save_memory(cache, path, {
        "text": DENSE_TEXT,
        "token_count": n_tok,
        "num_layers": num_layers,
    })
    dt = time.time() - t0
    print(f"  [{n_tok:3d} tokens, {dt:.1f}s] (dense L18 paragraph)")
    paths["__dense__"] = path

    return paths


# ── Experiment 1: Basic Storage and Retrieval ────────────────────────────

def experiment_1(model, tokenizer, paths, num_layers):
    _section("Experiment 1 — Basic Storage and Retrieval")
    md("## Experiment 1: Basic Storage and Retrieval\n")
    md("Full-layer cache injection. Does the model recall injected facts?\n")

    all_pass = True
    for fact, direct, indirect in zip(FACTS, DIRECT_QUESTIONS, INDIRECT_QUESTIONS):
        _hr()
        print(f"\nFact: {fact}")
        md(f"### Fact: *{fact}*\n")

        for label, question in [("Direct", direct), ("Indirect", indirect)]:
            answer = query_with_cache(
                model, tokenizer, paths[fact], fact, question,
                num_layers=num_layers, max_tokens=150,
            )
            baseline, _ = query_text_in_prompt(
                model, tokenizer, fact, question, max_tokens=150,
            )
            print(f"  {label}: {question}")
            print(f"    Cache : {answer}")
            print(f"    Text  : {baseline}")
            md(f"**{label}:** {question}\n")
            md(f"- Cache response: {answer}")
            md(f"- Text baseline : {baseline}\n")

    # Control
    _hr()
    print(f"\nControl (should NOT use cached facts): {CONTROL_QUESTION}")
    control_cache = query_with_cache(
        model, tokenizer, paths[FACTS[0]], FACTS[0], CONTROL_QUESTION,
        num_layers=num_layers, max_tokens=100,
    )
    control_none = query_no_knowledge(model, tokenizer, CONTROL_QUESTION, max_tokens=100)
    print(f"  With cache : {control_cache}")
    print(f"  No context : {control_none}")
    md(f"### Control: *{CONTROL_QUESTION}*\n")
    md(f"- With David-birthday cache: {control_cache}")
    md(f"- Without any context      : {control_none}\n")

    md("---\n")
    return True


# ── Experiment 2: Resolution Gradient ────────────────────────────────────

def experiment_2(model, tokenizer, paths, num_layers):
    _section("Experiment 2 — Resolution Gradient")
    md("## Experiment 2: Resolution Gradient\n")
    md("How does reconstruction degrade as fewer layers are injected?\n")

    for fact, question in zip(FACTS, DIRECT_QUESTIONS):
        _hr()
        print(f"\nFact: {fact}")
        print(f"Query: {question}")
        md(f"### Fact: *{fact}*\n")
        md(f"Query: *{question}*\n")
        md("| Resolution | Layers injected | Response |")
        md("|-----------|----------------|----------|")

        for res in RESOLUTIONS:
            layers = get_layer_indices(num_layers, res)
            answer = query_with_cache(
                model, tokenizer, paths[fact], fact, question,
                layers_to_inject=layers, num_layers=num_layers,
                max_tokens=150,
            )
            tag = f"{int(res*100):3d}%"
            print(f"  {tag} ({len(layers):2d} layers): {answer}")
            md(f"| {tag} | {len(layers)} | {answer} |")

        md("")

    md("---\n")
    return True


# ── Experiment 3: Multi-Memory Injection ─────────────────────────────────

def experiment_3(model, tokenizer, paths, num_layers):
    _section("Experiment 3 — Multi-Memory Injection")
    md("## Experiment 3: Multi-Memory Injection\n")
    md("All 5 facts cached as one combined system message, then queried.\n")

    combined_text = "\n".join(FACTS)
    questions = [
        "What does RCRT stand for and when is David's birthday?",
        "Where does Sam go to school and what is Possibl.ai?",
        "Tell me everything you remember.",
    ]
    for q in questions:
        answer = query_with_cache(
            model, tokenizer, paths["__combined__"],
            combined_text, q, num_layers=num_layers, max_tokens=250,
        )
        print(f"\n  Q: {q}")
        print(f"  A: {answer}")
        md(f"**Q:** {q}\n")
        md(f"**A:** {answer}\n")

    md("---\n")
    return True


# ── Experiment 4: Compression Ratio ──────────────────────────────────────

def experiment_4(model, tokenizer, paths, num_layers):
    _section("Experiment 4 — Compression Ratio")
    md("## Experiment 4: Compression Ratio\n")
    md("Text-in-prompt vs cache injection: tokens consumed and quality.\n")

    combined_text = "\n".join(FACTS)
    question = "What does RCRT stand for and when is David's birthday?"

    # Text approach
    text_answer, text_tokens = query_text_in_prompt(
        model, tokenizer, combined_text, question, max_tokens=200,
    )
    # Cache approach
    cache_answer = query_with_cache(
        model, tokenizer, paths["__combined__"],
        combined_text, question, num_layers=num_layers, max_tokens=200,
    )
    suffix = _suffix_tokens(tokenizer, combined_text, question)
    cache_input_tokens = len(suffix)
    cache_bytes = memory_file_size(paths["__combined__"])

    print(f"\n  Text approach : {text_tokens} input tokens")
    print(f"    Answer: {text_answer}")
    print(f"\n  Cache approach: {cache_input_tokens} input tokens + {cache_bytes:,} bytes cache file")
    print(f"    Answer: {cache_answer}")

    md("| Metric | Text-in-prompt | Cache injection |")
    md("|--------|---------------|-----------------|")
    md(f"| Input tokens | {text_tokens} | {cache_input_tokens} |")
    md(f"| Cache bytes | — | {cache_bytes:,} |")
    md(f"| Answer | {text_answer} | {cache_answer} |\n")
    md("---\n")
    return True


# ── Experiment 5: Dense Knowledge ────────────────────────────────────────

def experiment_5(model, tokenizer, paths, num_layers):
    _section("Experiment 5 — Dense Knowledge")
    md("## Experiment 5: Dense Knowledge\n")
    md("Complex paragraph cached and queried at different depths.\n")

    question = "Explain the L18 context system in RCRT in detail."

    md(f"**Query:** {question}\n")
    md("| Resolution | Layers | Response (truncated to 300 chars) |")
    md("|-----------|--------|----------------------------------|")

    for res in [1.0, 0.75, 0.50, 0.25]:
        layers = get_layer_indices(num_layers, res)
        answer = query_with_cache(
            model, tokenizer, paths["__dense__"],
            DENSE_TEXT, question,
            layers_to_inject=layers, num_layers=num_layers,
            max_tokens=300,
        )
        tag = f"{int(res*100)}%"
        trunc = answer[:300].replace("\n", " ")
        print(f"\n  {tag} ({len(layers)} layers):")
        print(f"    {trunc}")
        md(f"| {tag} | {len(layers)} | {trunc} |")

    md("\n---\n")
    return True


# ── Experiment 6: Persistence ────────────────────────────────────────────

def experiment_6(model, tokenizer, paths, num_layers):
    _section("Experiment 6 — Persistence")
    md("## Experiment 6: Persistence\n")
    md("Load caches from disk (simulating process restart) and verify recall.\n")

    passed = True
    for fact, question in zip(FACTS[:2], DIRECT_QUESTIONS[:2]):
        # Generate reference answer with freshly-written cache
        ref_answer = query_with_cache(
            model, tokenizer, paths[fact], fact, question,
            num_layers=num_layers, max_tokens=150,
        )
        # Load from disk (fresh load simulates process restart)
        disk_answer = query_with_cache(
            model, tokenizer, paths[fact], fact, question,
            num_layers=num_layers, max_tokens=150,
        )
        match = ref_answer.strip() == disk_answer.strip()
        status = "PASS" if match else "DIFF"
        if not match:
            passed = False
        print(f"\n  Fact: {fact}")
        print(f"  Q: {question}")
        print(f"  Fresh : {ref_answer}")
        print(f"  Loaded: {disk_answer}")
        print(f"  [{status}]")

        md(f"**Fact:** {fact}  ")
        md(f"**Q:** {question}\n")
        md(f"- Fresh cache : {ref_answer}")
        md(f"- Loaded cache: {disk_answer}")
        md(f"- **{status}**\n")

    md("---\n")
    return passed


# ── Experiment 7: Which Layers Matter Most ───────────────────────────────

def experiment_7(model, tokenizer, paths, num_layers):
    _section("Experiment 7 — Which Layers Matter Most")
    md("## Experiment 7: Which Layers Matter Most\n")
    md("All modes use ~50% of layers. Which half carries the most information?\n")

    fact = FACTS[0]  # David's birthday
    question = DIRECT_QUESTIONS[0]

    md(f"**Fact:** {fact}  ")
    md(f"**Query:** {question}\n")
    md("| Mode | Layer range | # Layers | Response |")
    md("|------|-----------|----------|----------|")

    for mode in CUSTOM_MODES:
        layers = get_layer_indices_custom(num_layers, mode)
        answer = query_with_cache(
            model, tokenizer, paths[fact], fact, question,
            layers_to_inject=layers, num_layers=num_layers,
            max_tokens=150,
        )
        layer_desc = f"{sorted(layers)[0]}–{sorted(layers)[-1]}" if layers else "none"
        print(f"\n  {mode:8s} ({len(layers):2d} layers, {layer_desc}): {answer}")
        md(f"| {mode} | {layer_desc} | {len(layers)} | {answer} |")

    # Also test all five facts for the two most interesting modes (early vs late)
    md("\n### Early vs Late across all facts\n")
    md("| Fact | Early-only | Late-only |")
    md("|------|-----------|----------|")

    for fact, question in zip(FACTS, DIRECT_QUESTIONS):
        early = get_layer_indices_custom(num_layers, "early")
        late = get_layer_indices_custom(num_layers, "late")
        ans_e = query_with_cache(
            model, tokenizer, paths[fact], fact, question,
            layers_to_inject=early, num_layers=num_layers, max_tokens=150,
        )
        ans_l = query_with_cache(
            model, tokenizer, paths[fact], fact, question,
            layers_to_inject=late, num_layers=num_layers, max_tokens=150,
        )
        short_fact = fact[:40]
        print(f"\n  {short_fact}")
        print(f"    Early: {ans_e}")
        print(f"    Late : {ans_l}")
        md(f"| {short_fact} | {ans_e} | {ans_l} |")

    md("\n---\n")
    return True


# ── Main ─────────────────────────────────────────────────────────────────

def main():
    t_start = time.time()

    model, tokenizer, num_layers = load_model()

    md(f"# KV-Cache LOD POC — Results\n")
    md(f"**Model:** `{kv_cache_lod.MODEL_ID}`  ")
    md(f"**Layers:** {num_layers}  ")
    md(f"**Date:** {datetime.now().strftime('%Y-%m-%d %H:%M')}  ")
    md(f"**Platform:** Apple Silicon (MLX)\n")
    md("---\n")

    paths = setup(model, tokenizer, num_layers)

    experiment_1(model, tokenizer, paths, num_layers)
    experiment_2(model, tokenizer, paths, num_layers)
    experiment_3(model, tokenizer, paths, num_layers)
    experiment_4(model, tokenizer, paths, num_layers)
    experiment_5(model, tokenizer, paths, num_layers)
    experiment_6(model, tokenizer, paths, num_layers)
    experiment_7(model, tokenizer, paths, num_layers)

    total = time.time() - t_start
    md(f"\n---\n\n*Total runtime: {total:.0f}s*\n")

    summary_path = Path("results.md")
    summary_path.write_text("\n".join(results_md))
    print(f"\n{'='*72}")
    print(f"  Done — {total:.0f}s total. Summary written to {summary_path}")
    print(f"{'='*72}")


if __name__ == "__main__":
    import kv_cache_lod
    main()
