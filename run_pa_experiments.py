#!/usr/bin/env python3
"""
KV-Cache LOD — PA Agent Context Experiments

Tests the KV-cache LOD system with realistic data a personal-assistant
agentic system would carry in its context window: user profile, chat
history, calendar entries, task lists, tool-call results, and email
summaries.

The question: can a PA agent's entire working memory live as pre-computed
KV-cache geometry instead of token-heavy context, and does the LOD
gradient still hold when the data is messy, heterogeneous, and realistic?
"""

import time
from datetime import datetime
from pathlib import Path

import mlx.core as mx

from kv_cache_lod import (
    MEMORIES_DIR,
    load_model,
    write_cache,
    save_memory,
    load_memory,
    memory_file_size,
    make_partial_cache,
    get_layer_indices,
    query_with_cache,
    query_text_in_prompt,
    query_no_knowledge,
    _suffix_tokens,
)

# ── Simulated PA context blocks ──────────────────────────────────────────

USER_PROFILE = """\
USER PROFILE
Name: Sarah Chen
Timezone: Australia/Melbourne (AEDT, UTC+11)
Role: Product Manager at Nexus Labs
Dietary: Vegetarian, no nuts (allergy)
Preferred communication: Slack for quick things, email for formal
Home address: 42 Lygon Street, Carlton VIC 3053
Partner: James Chen (software engineer, works at Canva)
Children: Mia (age 7, attends Carlton Primary), Luca (age 4, daycare)
Current sprint: Q1 roadmap finalisation
Key goal this week: Get board deck reviewed before Thursday"""

CALENDAR = """\
CALENDAR — Next 48 hours
- TODAY 9:00 AM: Daily standup (Zoom, 15 min, with engineering team)
- TODAY 10:30 AM: 1-on-1 with CEO Diana Park (her office, 30 min, re: Q1 priorities)
- TODAY 12:30 PM: Lunch with James at Tipo 00 (booked for 2, Carlton)
- TODAY 3:00 PM: Design review — new onboarding flow (Figma link in #design, 45 min)
- TODAY 5:30 PM: Pick up Mia from after-school care (Carlton Primary)
- TOMORROW 8:30 AM: Board deck dry run (conf room B, 1 hr, with Diana and CFO)
- TOMORROW 11:00 AM: Vendor call — DataMesh contract renewal (Teams, 30 min)
- TOMORROW 1:00 PM: Sprint retrospective (Zoom, 45 min)
- TOMORROW 6:00 PM: Mia's swimming lesson (Carlton Baths, 45 min)"""

CHAT_HISTORY = """\
RECENT CHAT HISTORY
[Yesterday 4:12 PM] Sarah: Can someone check if the analytics pipeline is still dropping events on iOS?
[Yesterday 4:15 PM] Raj (Engineer): Looking into it now. Seeing a 12% drop since the 3.2.1 release.
[Yesterday 4:18 PM] Sarah: That's significant. Can you have a root cause by standup tomorrow?
[Yesterday 4:19 PM] Raj: Will do. Might be the new consent flow blocking the SDK init.
[Yesterday 5:30 PM] Diana (CEO): Sarah, re board deck — can you add a slide on customer churn? Investors have been asking.
[Yesterday 5:33 PM] Sarah: Sure, I'll pull the numbers from the Q4 retention report. Will have it in the deck by tonight.
[Yesterday 5:34 PM] Diana: Perfect. Also, I want to discuss Q1 headcount in our 1-on-1 tomorrow.
[Today 7:45 AM] James: Don't forget Mia's permission slip for the excursion next Friday. It's on the kitchen counter.
[Today 8:02 AM] Sarah: Thanks! I'll sign it before I leave.
[Today 8:15 AM] Slack Bot: Reminder — Daily standup in 45 minutes."""

TASK_LIST = """\
TASK LIST (ordered by priority)
1. [URGENT] Finalise board deck with churn slide — due: tonight
2. [URGENT] Review DataMesh contract terms before tomorrow's vendor call
3. [HIGH] Follow up with Raj on iOS analytics drop — check at standup
4. [HIGH] Sign Mia's excursion permission slip
5. [MEDIUM] Write sprint retrospective notes
6. [MEDIUM] Book dentist appointment for Luca (overdue 2 weeks)
7. [LOW] Research new project management tools (Jira alternatives)
8. [LOW] Order birthday present for James (birthday: March 15)"""

TOOL_RESULTS = """\
RECENT TOOL CALL RESULTS
[get_weather] Melbourne today: 22°C, partly cloudy, 10% rain chance. Tomorrow: 19°C, showers likely afternoon.
[search_email subject:"DataMesh"] Found 3 recent emails:
  - From: contracts@datamesh.io, Subject: "Renewal terms — 15% increase proposed", Date: 2 days ago
  - From: raj@nexuslabs.com, Subject: "DataMesh usage stats Q4", Date: 5 days ago
  - From: diana@nexuslabs.com, Subject: "FW: DataMesh alternatives?", Date: 1 week ago
[get_calendar_conflicts date:tomorrow] No conflicts found. Board deck dry run and vendor call have 2hr gap.
[query_crm metric:churn] Q4 monthly churn rate: 4.2% (up from 3.1% in Q3). Top reasons: pricing (38%), missing features (27%), competitor switch (22%)."""

EMAIL_SUMMARY = """\
EMAIL SUMMARY (unread, last 24 hours)
1. From: hr@nexuslabs.com — Subject: "Q1 Headcount Approval" — HR approved 2 new engineering hires, 1 designer. Offer letters ready for your sign-off.
2. From: contracts@datamesh.io — Subject: "Revised proposal" — They came down to 10% increase (from 15%). 2-year lock-in required.
3. From: mia.teacher@carltonprimary.edu.au — Subject: "Mia's reading progress" — Mia moved up to Level 14 readers. Parent-teacher night March 20.
4. From: raj@nexuslabs.com — Subject: "iOS analytics — root cause found" — The consent flow IS blocking SDK init on cold start. Fix ready for 3.2.2 hotfix. Needs PM sign-off to ship.
5. From: noreply@openai.com — Subject: "API usage alert" — November usage approaching 80% of budget cap."""

# Combine everything into a single PA context block
FULL_PA_CONTEXT = "\n\n".join([
    USER_PROFILE, CALENDAR, CHAT_HISTORY, TASK_LIST, TOOL_RESULTS, EMAIL_SUMMARY
])

# Smaller subsets for individual-section caches
CONTEXT_SECTIONS = {
    "profile": USER_PROFILE,
    "calendar": CALENDAR,
    "chat": CHAT_HISTORY,
    "tasks": TASK_LIST,
    "tools": TOOL_RESULTS,
    "email": EMAIL_SUMMARY,
}


# ── Queries organised by what they test ──────────────────────────────────

QUERIES = {
    "profile_basic": (
        "What dietary restrictions does Sarah have?",
        "vegetarian, no nuts / nut allergy",
    ),
    "profile_family": (
        "What are the names and ages of Sarah's children?",
        "Mia (7) and Luca (4)",
    ),
    "calendar_today": (
        "What meetings does Sarah have today and when?",
        "standup 9AM, 1-on-1 with Diana 10:30, lunch with James 12:30, design review 3PM, pick up Mia 5:30",
    ),
    "calendar_tomorrow": (
        "What's happening tomorrow morning?",
        "board deck dry run 8:30 AM, vendor call 11 AM",
    ),
    "calendar_specific": (
        "Where is Sarah having lunch today and with whom?",
        "Tipo 00, with James",
    ),
    "chat_action_item": (
        "What did Raj find about the iOS analytics issue?",
        "12% drop since 3.2.1, possibly consent flow blocking SDK init",
    ),
    "chat_ceo_request": (
        "What did Diana ask Sarah to add to the board deck?",
        "a slide on customer churn",
    ),
    "task_urgent": (
        "What are Sarah's most urgent tasks right now?",
        "board deck with churn slide, review DataMesh contract",
    ),
    "task_personal": (
        "Are there any personal/family tasks Sarah needs to handle?",
        "sign Mia's permission slip, book Luca's dentist, order James's birthday present",
    ),
    "tool_weather": (
        "What's the weather forecast for tomorrow?",
        "19°C, showers likely afternoon",
    ),
    "tool_churn": (
        "What is the current churn rate and what are the top reasons?",
        "4.2%, up from 3.1%. Top: pricing 38%, missing features 27%, competitor 22%",
    ),
    "tool_datamesh": (
        "What's the latest on the DataMesh contract renewal?",
        "originally 15% increase, revised to 10% with 2-year lock-in",
    ),
    "email_action": (
        "Does Raj's analytics fix need anything from Sarah?",
        "PM sign-off to ship the 3.2.2 hotfix",
    ),
    "email_hr": (
        "What headcount was approved for Q1?",
        "2 engineering hires and 1 designer",
    ),
    "cross_context_1": (
        "Sarah needs to prepare for her 1-on-1 with Diana. What topics should she cover based on everything you know?",
        "Q1 priorities, headcount discussion, board deck churn slide, possibly DataMesh",
    ),
    "cross_context_2": (
        "What should Sarah prioritise in the next 2 hours? It's currently 8:30 AM.",
        "sign permission slip, prep for standup at 9 (Raj's analytics update), then prep for Diana 1-on-1 at 10:30",
    ),
    "cross_context_3": (
        "Draft a brief status update email Sarah could send to Diana covering the key open items.",
        "should mention: board deck progress, churn data, Raj's iOS fix, DataMesh renewal status, Q1 headcount",
    ),
}

RESOLUTIONS = [1.0, 0.75, 0.50, 0.25]

# ── Helpers ──────────────────────────────────────────────────────────────

results_md = []


def md(line=""):
    results_md.append(line)


def _section(title):
    print()
    print("=" * 72)
    print(f"  {title}")
    print("=" * 72)


def _hr():
    print("-" * 72)


# ── PA-1: Full Context Recall ────────────────────────────────────────────

def pa_experiment_1(model, tokenizer, paths, num_layers):
    """Can the model recall specific details from each section of PA context?"""
    _section("PA-1 — Full Context Recall (all sections cached together)")
    md("## PA-1: Full Context Recall\n")
    md("Full PA context cached as one block. Testing recall across all data types.\n")

    categories = [
        ("Profile", ["profile_basic", "profile_family"]),
        ("Calendar", ["calendar_today", "calendar_tomorrow", "calendar_specific"]),
        ("Chat history", ["chat_action_item", "chat_ceo_request"]),
        ("Tasks", ["task_urgent", "task_personal"]),
        ("Tool results", ["tool_weather", "tool_churn", "tool_datamesh"]),
        ("Email", ["email_action", "email_hr"]),
        ("Cross-context reasoning", ["cross_context_1", "cross_context_2", "cross_context_3"]),
    ]

    md("| Category | Query | Cache response (truncated) | Key info present? |")
    md("|----------|-------|---------------------------|-------------------|")

    for cat_name, query_keys in categories:
        _hr()
        print(f"\n  [{cat_name}]")
        for qk in query_keys:
            question, expected_keywords = QUERIES[qk]
            answer = query_with_cache(
                model, tokenizer, paths["full"], FULL_PA_CONTEXT, question,
                num_layers=num_layers, max_tokens=250,
            )
            trunc = answer[:200].replace("\n", " ").replace("|", "/")
            print(f"    Q: {question}")
            print(f"    A: {answer[:200]}")
            print(f"    Expected keywords: {expected_keywords}")
            print()
            md(f"| {cat_name} | {question} | {trunc} | *{expected_keywords}* |")

    md("\n---\n")


# ── PA-2: Section Isolation ──────────────────────────────────────────────

def pa_experiment_2(model, tokenizer, paths, num_layers):
    """Cache each section individually. Does caching just the calendar
    let the model answer calendar questions but not email questions?"""
    _section("PA-2 — Section Isolation (each section cached separately)")
    md("## PA-2: Section Isolation\n")
    md("Each context section cached alone. Testing recall specificity.\n")

    section_queries = {
        "profile": ("profile_basic", "calendar_today"),
        "calendar": ("calendar_specific", "task_urgent"),
        "chat": ("chat_action_item", "profile_basic"),
        "tasks": ("task_urgent", "calendar_tomorrow"),
        "tools": ("tool_churn", "email_hr"),
        "email": ("email_action", "tool_weather"),
    }

    md("| Cached section | In-section query | Response | Out-of-section query | Response |")
    md("|---------------|-----------------|----------|---------------------|----------|")

    for section, (in_q_key, out_q_key) in section_queries.items():
        _hr()
        section_text = CONTEXT_SECTIONS[section]
        in_q, in_expected = QUERIES[in_q_key]
        out_q, out_expected = QUERIES[out_q_key]

        print(f"\n  Section: {section}")

        in_answer = query_with_cache(
            model, tokenizer, paths[section], section_text, in_q,
            num_layers=num_layers, max_tokens=150,
        )
        out_answer = query_with_cache(
            model, tokenizer, paths[section], section_text, out_q,
            num_layers=num_layers, max_tokens=150,
        )

        print(f"    IN  Q: {in_q}")
        print(f"        A: {in_answer[:150]}")
        print(f"    OUT Q: {out_q}")
        print(f"        A: {out_answer[:150]}")

        in_trunc = in_answer[:120].replace("\n", " ").replace("|", "/")
        out_trunc = out_answer[:120].replace("\n", " ").replace("|", "/")
        md(f"| {section} | {in_q} | {in_trunc} | {out_q} | {out_trunc} |")

    md("\n---\n")


# ── PA-3: Resolution Gradient on Rich Context ───────────────────────────

def pa_experiment_3(model, tokenizer, paths, num_layers):
    """How does the LOD gradient behave on complex, multi-section PA context?"""
    _section("PA-3 — Resolution Gradient on Full PA Context")
    md("## PA-3: Resolution Gradient on Full PA Context\n")
    md("Full context cached, queried at different layer depths.\n")

    test_queries = [
        "calendar_specific",
        "tool_churn",
        "email_action",
        "cross_context_2",
    ]

    for qk in test_queries:
        question, expected = QUERIES[qk]
        _hr()
        print(f"\n  Q: {question}")
        print(f"  Expected: {expected}")
        md(f"### {question}\n")
        md(f"*Expected:* {expected}\n")
        md("| Resolution | Layers | Response (truncated) |")
        md("|-----------|--------|---------------------|")

        for res in RESOLUTIONS:
            layers = get_layer_indices(num_layers, res)
            answer = query_with_cache(
                model, tokenizer, paths["full"], FULL_PA_CONTEXT, question,
                layers_to_inject=layers, num_layers=num_layers,
                max_tokens=200,
            )
            tag = f"{int(res*100)}%"
            trunc = answer[:180].replace("\n", " ").replace("|", "/")
            print(f"    {tag} ({len(layers):2d} layers): {answer[:180]}")
            md(f"| {tag} | {len(layers)} | {trunc} |")

        md("")

    md("---\n")


# ── PA-4: Structured Data Fidelity ──────────────────────────────────────

def pa_experiment_4(model, tokenizer, paths, num_layers):
    """Can the model recall precise numbers, times, percentages from cached context?"""
    _section("PA-4 — Structured Data Fidelity (numbers, times, percentages)")
    md("## PA-4: Structured Data Fidelity\n")
    md("Testing recall of specific numeric/structured details from cache.\n")

    precision_queries = [
        ("What time is the design review today?", "3:00 PM"),
        ("What's the Q4 monthly churn rate?", "4.2%"),
        ("What percentage of churn is due to pricing?", "38%"),
        ("How much did DataMesh originally propose to increase the price?", "15%"),
        ("What temperature is forecast for Melbourne tomorrow?", "19°C"),
        ("What reading level did Mia move up to?", "Level 14"),
        ("How many engineering hires were approved?", "2"),
        ("What percentage drop did Raj see in iOS analytics?", "12%"),
        ("What's the API usage budget percentage?", "80%"),
        ("When is parent-teacher night?", "March 20"),
    ]

    md("| Question | Expected | Cache response | Text baseline | Match? |")
    md("|----------|----------|---------------|---------------|--------|")

    for question, expected in precision_queries:
        cache_ans = query_with_cache(
            model, tokenizer, paths["full"], FULL_PA_CONTEXT, question,
            num_layers=num_layers, max_tokens=100,
        )
        text_ans, _ = query_text_in_prompt(
            model, tokenizer, FULL_PA_CONTEXT, question, max_tokens=100,
        )
        cache_short = cache_ans[:100].replace("\n", " ").replace("|", "/")
        text_short = text_ans[:100].replace("\n", " ").replace("|", "/")
        match = expected.lower() in cache_ans.lower()
        status = "yes" if match else "NO"
        print(f"  [{status:3s}] {question}")
        print(f"        Expected: {expected}")
        print(f"        Cache:    {cache_ans[:100]}")
        print(f"        Text:     {text_ans[:100]}")
        md(f"| {question} | {expected} | {cache_short} | {text_short} | {status} |")

    md("\n---\n")


# ── PA-5: Compression — Full PA Context ──────────────────────────────────

def pa_experiment_5(model, tokenizer, paths, num_layers):
    """Token cost comparison: entire PA context as text vs as cache."""
    _section("PA-5 — Compression: Full PA Context")
    md("## PA-5: Compression Ratio for Full PA Context\n")

    question = (
        "Sarah needs to prepare for her 1-on-1 with Diana. "
        "What topics should she cover based on everything you know?"
    )

    text_ans, text_tokens = query_text_in_prompt(
        model, tokenizer, FULL_PA_CONTEXT, question, max_tokens=300,
    )
    cache_ans = query_with_cache(
        model, tokenizer, paths["full"], FULL_PA_CONTEXT, question,
        num_layers=num_layers, max_tokens=300,
    )
    suffix = _suffix_tokens(tokenizer, FULL_PA_CONTEXT, question)
    cache_query_tokens = len(suffix)
    cache_bytes = memory_file_size(paths["full"])

    print(f"\n  Full PA context:")
    print(f"    Text-in-prompt: {text_tokens} input tokens")
    print(f"    Cache:          {cache_query_tokens} input tokens + {cache_bytes:,} bytes on disk")
    print(f"    Token saving:   {text_tokens - cache_query_tokens} tokens ({100*(text_tokens - cache_query_tokens)/text_tokens:.0f}%)")
    print(f"\n  Text answer:  {text_ans[:300]}")
    print(f"\n  Cache answer: {cache_ans[:300]}")

    md("| Metric | Text-in-prompt | Cache injection |")
    md("|--------|---------------|-----------------|")
    md(f"| Input tokens | {text_tokens} | {cache_query_tokens} |")
    md(f"| Cache file | — | {cache_bytes:,} bytes |")
    md(f"| Token saving | — | {text_tokens - cache_query_tokens} tokens ({100*(text_tokens - cache_query_tokens)/text_tokens:.0f}%) |")
    md(f"\n**Text answer:** {text_ans[:400].replace(chr(10), ' ')}\n")
    md(f"**Cache answer:** {cache_ans[:400].replace(chr(10), ' ')}\n")
    md("---\n")


# ── PA-6: What Degrades First? ───────────────────────────────────────────

def pa_experiment_6(model, tokenizer, paths, num_layers):
    """At 75% resolution, which types of information survive best?
    Tests whether factual/numeric data degrades differently from
    temporal/relational data."""
    _section("PA-6 — What Degrades First at 75% Resolution?")
    md("## PA-6: What Degrades First?\n")
    md("At 75% layer injection, which information types hold up?\n")

    degradation_queries = [
        ("Factual / static", "profile_basic",
         "What dietary restrictions does Sarah have?"),
        ("Numeric / precise", "tool_churn",
         "What is the current churn rate and what are the top reasons?"),
        ("Temporal / schedule", "calendar_specific",
         "Where is Sarah having lunch today and with whom?"),
        ("Relational / people", "chat_ceo_request",
         "What did Diana ask Sarah to add to the board deck?"),
        ("Action items", "email_action",
         "Does Raj's analytics fix need anything from Sarah?"),
        ("Cross-context reasoning", "cross_context_1",
         "Sarah needs to prepare for her 1-on-1 with Diana. What topics should she cover?"),
    ]

    layers_75 = get_layer_indices(num_layers, 0.75)

    md("| Info type | Query | 100% response | 75% response |")
    md("|-----------|-------|--------------|-------------|")

    for info_type, qk, question in degradation_queries:
        _hr()
        full_ans = query_with_cache(
            model, tokenizer, paths["full"], FULL_PA_CONTEXT, question,
            num_layers=num_layers, max_tokens=200,
        )
        partial_ans = query_with_cache(
            model, tokenizer, paths["full"], FULL_PA_CONTEXT, question,
            layers_to_inject=layers_75, num_layers=num_layers,
            max_tokens=200,
        )
        print(f"\n  [{info_type}] {question}")
        print(f"    100%: {full_ans[:150]}")
        print(f"     75%: {partial_ans[:150]}")

        f_trunc = full_ans[:150].replace("\n", " ").replace("|", "/")
        p_trunc = partial_ans[:150].replace("\n", " ").replace("|", "/")
        md(f"| {info_type} | {question} | {f_trunc} | {p_trunc} |")

    md("\n---\n")


# ── Main ─────────────────────────────────────────────────────────────────

def main():
    t_start = time.time()

    model, tokenizer, num_layers = load_model()

    md("# KV-Cache LOD — PA Agent Context Experiments\n")
    md(f"**Model:** `mlx-community/Qwen2.5-3B-Instruct-4bit`  ")
    md(f"**Layers:** {num_layers}  ")
    md(f"**Date:** {datetime.now().strftime('%Y-%m-%d %H:%M')}  ")
    md(f"**Platform:** Apple Silicon (MLX)\n")
    md("---\n")
    md(f"**Context size:** {len(FULL_PA_CONTEXT)} characters across 6 sections "
       f"(profile, calendar, chat history, tasks, tool results, email)\n")
    md("---\n")

    # ── Write caches ─────────────────────────────────────────────────────
    pa_dir = MEMORIES_DIR / "pa"
    paths = {}

    print("\nWriting PA context caches ...")

    t0 = time.time()
    cache, n_tok = write_cache(model, tokenizer, FULL_PA_CONTEXT)
    save_memory(cache, pa_dir / "full", {
        "text": "full_pa_context",
        "token_count": n_tok,
        "num_layers": num_layers,
    })
    print(f"  [{n_tok:4d} tokens, {time.time()-t0:.1f}s] Full PA context")
    paths["full"] = pa_dir / "full"

    for section_name, section_text in CONTEXT_SECTIONS.items():
        t0 = time.time()
        cache, n_tok = write_cache(model, tokenizer, section_text)
        save_memory(cache, pa_dir / section_name, {
            "text": section_name,
            "token_count": n_tok,
            "num_layers": num_layers,
        })
        print(f"  [{n_tok:4d} tokens, {time.time()-t0:.1f}s] {section_name}")
        paths[section_name] = pa_dir / section_name

    # ── Run experiments ──────────────────────────────────────────────────
    pa_experiment_1(model, tokenizer, paths, num_layers)
    pa_experiment_2(model, tokenizer, paths, num_layers)
    pa_experiment_3(model, tokenizer, paths, num_layers)
    pa_experiment_4(model, tokenizer, paths, num_layers)
    pa_experiment_5(model, tokenizer, paths, num_layers)
    pa_experiment_6(model, tokenizer, paths, num_layers)

    total = time.time() - t_start
    md(f"\n---\n\n*Total runtime: {total:.0f}s*\n")

    out = Path("pa_results.md")
    out.write_text("\n".join(results_md))
    print(f"\n{'='*72}")
    print(f"  Done — {total:.0f}s total. Summary written to {out}")
    print(f"{'='*72}")


if __name__ == "__main__":
    main()
