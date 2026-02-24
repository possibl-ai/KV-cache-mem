#!/usr/bin/env python3
"""
PA Agent Scenario Tests — Google Workspace Edition

Loads Sarah Chen's world (~30 memory nodes including Google Workspace
context) and runs 14 realistic PA scenarios testing synthesis, priority
reasoning, proactive surfacing, multi-turn conversation, draft generation,
decision support, and Google Workspace integration.

Usage:
    python3 tests/pa_scenarios.py --api-url http://localhost:9090
"""

import argparse
import json
import time
import uuid

import httpx

# ═══════════════════════════════════════════════════════════════════════════
# TUNING PARAMETERS — all levers in one place
# ═══════════════════════════════════════════════════════════════════════════

PERSONALITY = (
    "You are Sarah Chen's personal assistant at Nexus Labs. "
    "You have access to her calendar, tasks, emails, Google Workspace documents, "
    "and conversation history through your memory. "
    "Be proactive, specific with names/dates/numbers, and concise. Prioritize by urgency. "
    "Always cite exact numbers, percentages, version numbers, and times from your memory. "
    "For example say '12% drop since 3.2.1' not 'a drop in analytics'. "
    "When asked what she's forgetting, focus on non-obvious and overdue items "
    "like personal tasks and upcoming dates rather than repeating work tasks she already knows about."
)

RELEVANCE_THRESHOLD = 0.7
DECAY_FACTOR = 2.5
MAX_POSITIONS_PER_NODE = 500
POSITION_BUDGET = 8192
TEMPERATURE = 0.1
MOMENTUM_FACTOR = 0.15

WEIGHTS = {
    "query": 0.45,
    "goal": 0.20,
    "task": 0.15,
    "conversation": 0.20,
}

RECENCY_BOOST_1H = 0.85
RECENCY_BOOST_24H = 0.93

# ═══════════════════════════════════════════════════════════════════════════
# Sarah Chen's Memory Field (~30 nodes)
# ═══════════════════════════════════════════════════════════════════════════

MEMORY_NODES = [
    # --- Profile ---
    {"id": "profile", "label": "Sarah Chen Profile", "content_type": "knowledge", "source_type": "system",
     "content": "Sarah Chen is a Product Manager at Nexus Labs based in Melbourne, Australia (timezone AEDT UTC+11). She is vegetarian with a nut allergy. Her partner is James Chen who is a software engineer at Canva. They have two children: Mia who is 7 years old and attends Carlton Primary School, and Luca who is 4 years old and goes to daycare. Sarah's current sprint focus is Q1 roadmap finalisation. Her key goal this week is getting the board deck reviewed before Thursday. Her preferred communication is Slack for quick things and email for formal matters. Home address is 42 Lygon Street Carlton VIC 3053."},

    # --- Calendar (Google Calendar) ---
    {"id": "cal-today-am", "label": "Google Calendar Today Morning", "content_type": "calendar", "source_type": "system",
     "content": "Sarah's Google Calendar for today morning: 9:00 AM Daily standup on Google Meet, 15 minutes, with the engineering team, meet link meet.google.com/abc-defg-hij. 10:30 AM One-on-one meeting with CEO Diana Park in her office, 30 minutes, regarding Q1 priorities. Diana also wants to discuss Q1 headcount in this meeting."},

    {"id": "cal-today-mid", "label": "Google Calendar Today Midday", "content_type": "calendar", "source_type": "system",
     "content": "Sarah's Google Calendar for today midday: 12:30 PM Lunch with James at Tipo 00 restaurant in Carlton, booked for 2 people."},

    {"id": "cal-today-pm", "label": "Google Calendar Today Afternoon", "content_type": "calendar", "source_type": "system",
     "content": "Sarah's Google Calendar for today afternoon: 3:00 PM Design review for the new onboarding flow, on Figma, link shared in #design channel, 45 minutes. 5:30 PM Pick up Mia from after-school care at Carlton Primary School."},

    {"id": "cal-tomorrow-am", "label": "Google Calendar Tomorrow Morning", "content_type": "calendar", "source_type": "system",
     "content": "Sarah's Google Calendar for tomorrow morning: 8:30 AM Board deck dry run in Conference Room B, 1 hour, with Diana Park and the CFO. This is to finalize the board deck before the investor presentation."},

    {"id": "cal-tomorrow-pm", "label": "Google Calendar Tomorrow Afternoon", "content_type": "calendar", "source_type": "system",
     "content": "Sarah's Google Calendar for tomorrow afternoon: 11:00 AM Vendor call with DataMesh about contract renewal on Google Meet, 30 minutes, meet link meet.google.com/xyz-uvwx-rst. 1:00 PM Sprint retrospective on Google Meet, 45 minutes. 6:00 PM Mia's swimming lesson at Carlton Baths, 45 minutes."},

    # --- Tasks (Google Tasks) ---
    {"id": "tasks-urgent", "label": "Urgent Tasks", "content_type": "task", "source_type": "user",
     "content": "Sarah's urgent tasks: 1. URGENT - Finalise the board deck with a customer churn slide. This is due tonight. Diana specifically asked for this slide because investors have been asking about churn. 2. URGENT - Review the DataMesh contract terms before tomorrow's vendor call at 11am. The contract renewal proposal needs evaluation."},

    {"id": "tasks-high", "label": "High Priority Tasks", "content_type": "task", "source_type": "user",
     "content": "Sarah's high priority tasks: 1. Follow up with Raj on the iOS analytics pipeline drop at today's standup - he promised root cause analysis. 2. Sign Mia's excursion permission slip - it's on the kitchen counter. The school excursion is next Friday. James reminded Sarah about this this morning."},

    {"id": "tasks-medium", "label": "Medium and Low Priority Tasks", "content_type": "task", "source_type": "user",
     "content": "Sarah's medium and low priority tasks: 1. MEDIUM - Write sprint retrospective notes. 2. MEDIUM - Book a dentist appointment for Luca, this is now 2 weeks overdue. 3. LOW - Research new project management tools as Jira alternatives. 4. LOW - Order a birthday present for James, his birthday is March 15th."},

    # --- Conversations (Google Chat / Slack) ---
    {"id": "chat-raj", "label": "Conversation with Raj Yesterday", "content_type": "conversation", "source_type": "user",
     "content": "Yesterday at 4:12 PM Sarah asked if someone could check if the analytics pipeline is still dropping events on iOS. Raj (Engineer) replied at 4:15 PM that he's looking into it and seeing a 12% drop since the 3.2.1 release. Sarah said at 4:18 PM that's significant and asked for root cause by standup tomorrow. Raj replied at 4:19 PM that he will have it and thinks it might be the new consent flow blocking the SDK initialization."},

    {"id": "chat-diana", "label": "Conversation with Diana Yesterday", "content_type": "conversation", "source_type": "user",
     "content": "Yesterday at 5:30 PM Diana (CEO) messaged Sarah about the board deck, asking her to add a slide on customer churn because investors have been asking. Sarah replied at 5:33 PM that she'll pull the numbers from the Q4 retention report and have it in the deck by tonight. Diana replied at 5:34 PM saying perfect, and also that she wants to discuss Q1 headcount in their 1-on-1 tomorrow."},

    {"id": "chat-james", "label": "Message from James This Morning", "content_type": "conversation", "source_type": "user",
     "content": "This morning at 7:45 AM James messaged Sarah: Don't forget Mia's permission slip for the excursion next Friday. It's on the kitchen counter. Sarah replied at 8:02 AM: Thanks! I'll sign it before I leave."},

    {"id": "chat-slackbot", "label": "Slack Reminder", "content_type": "conversation", "source_type": "system",
     "content": "Today at 8:15 AM the Slack Bot sent a reminder: Daily standup in 45 minutes."},

    # --- Emails (Gmail) ---
    {"id": "email-hr", "label": "Gmail from HR about Headcount", "content_type": "email", "source_type": "system",
     "content": "Gmail from hr@nexuslabs.com with subject 'Q1 Headcount Approval'. HR has approved 2 new engineering hires and 1 designer for Q1. The offer letters are ready and waiting for Sarah's sign-off as hiring manager."},

    {"id": "email-datamesh", "label": "Gmail from DataMesh", "content_type": "email", "source_type": "system",
     "content": "Gmail from contracts@datamesh.io with subject 'Revised proposal'. DataMesh has come down to a 10% price increase, reduced from the original 15% proposal. However, they now require a 2-year lock-in contract. The previous contract was annual. The contract PDF is attached and also saved to Google Drive at Nexus Labs/Contracts/DataMesh/2026-renewal-proposal.pdf."},

    {"id": "email-teacher", "label": "Gmail from Mia's Teacher", "content_type": "email", "source_type": "system",
     "content": "Gmail from mia.teacher@carltonprimary.edu.au with subject 'Mia's reading progress'. Mia has moved up to Level 14 readers, which is great progress. There is a parent-teacher night scheduled for March 20th."},

    {"id": "email-raj", "label": "Gmail from Raj about iOS Fix", "content_type": "email", "source_type": "system",
     "content": "Gmail from raj@nexuslabs.com with subject 'iOS analytics - root cause found'. Raj has confirmed the root cause: the consent flow IS blocking SDK initialization on cold start. A fix is ready in the 3.2.2 hotfix branch. It needs PM sign-off from Sarah to ship."},

    # --- Google Drive Documents ---
    {"id": "gdrive-board-deck", "label": "Google Slides Board Deck", "content_type": "knowledge", "source_type": "system",
     "content": "Google Slides document 'Q1 Board Deck' shared with Diana Park and CFO Marcus Wong. Last edited by Sarah 2 hours ago. Currently 18 slides. The customer churn slide (slide 14) is still marked as DRAFT with a yellow sticky note saying 'Need Q4 numbers'. The deck is in Google Drive at Nexus Labs/Board/Q1-Board-Deck.gslides. Diana and Marcus both have edit access."},

    {"id": "gdrive-retro-doc", "label": "Google Docs Sprint Retro Template", "content_type": "knowledge", "source_type": "system",
     "content": "Google Docs document 'Sprint 23 Retrospective' created from template. Currently empty except for the standard headers: What went well, What didn't go well, Action items. Located at Nexus Labs/Engineering/Sprint-23-Retro.gdoc. The previous sprint retro (Sprint 22) had action items: improve CI pipeline speed, add integration test coverage for payments module, schedule tech debt sprint."},

    {"id": "gdrive-datamesh-eval", "label": "Google Sheets DataMesh Evaluation", "content_type": "knowledge", "source_type": "system",
     "content": "Google Sheets document 'Analytics Vendor Evaluation' started by Raj last week. Compares DataMesh vs Segment vs RudderStack vs Fivetran across 12 criteria. DataMesh scores highest on reliability (9/10) and current integration (10/10) but lowest on pricing flexibility (3/10) and contract terms (4/10). Segment is runner-up overall. Sheet is at Nexus Labs/Engineering/Vendor-Evaluation.gsheet. Diana, Raj, and Sarah have edit access."},

    # --- Tool Results ---
    {"id": "tool-weather", "label": "Weather Forecast", "content_type": "tool_result", "source_type": "system",
     "content": "Melbourne weather forecast: Today 22 degrees Celsius, partly cloudy, 10% chance of rain. Tomorrow 19 degrees Celsius, showers likely in the afternoon."},

    {"id": "tool-crm", "label": "CRM Churn Data", "content_type": "tool_result", "source_type": "system",
     "content": "CRM query results for customer churn: Q4 monthly churn rate is 4.2%, up from 3.1% in Q3. The top reasons for churn are: pricing issues at 38%, missing features at 27%, and competitor switch at 22%. The remaining 13% is attributed to other factors."},

    {"id": "tool-conflicts", "label": "Calendar Conflict Check", "content_type": "tool_result", "source_type": "system",
     "content": "Calendar conflict check for tomorrow: No conflicts found. The board deck dry run at 8:30 AM and the DataMesh vendor call at 11:00 AM have a 2-hour gap between them. All meetings are properly spaced."},

    {"id": "tool-drive-activity", "label": "Google Drive Recent Activity", "content_type": "tool_result", "source_type": "system",
     "content": "Google Drive activity for last 24 hours: Diana Park commented on Q1-Board-Deck slide 3 'Can we add competitor comparison?'. Marcus Wong viewed Q1-Board-Deck 4 hours ago. Raj shared Vendor-Evaluation.gsheet with Sarah. Emily (Designer) uploaded 3 new mockups to Nexus Labs/Design/Onboarding-V2/ folder."},

    # --- Company Context ---
    {"id": "company", "label": "Nexus Labs Company Info", "content_type": "knowledge", "source_type": "system",
     "content": "Nexus Labs is a B2B SaaS company with approximately 50 employees. They are Series A funded. Their main product is a workflow automation platform used by mid-market companies. The engineering team has about 15 people. Current key metrics: ARR growing 40% YoY but churn is a concern for investors. The company uses Google Workspace for all collaboration: Gmail, Google Calendar, Google Drive, Google Meet, Google Docs, Google Sheets, Google Slides."},

    {"id": "datamesh", "label": "DataMesh Vendor Relationship", "content_type": "knowledge", "source_type": "system",
     "content": "DataMesh is Nexus Labs' current vendor for the analytics data pipeline. The contract is up for renewal. Usage has grown 3x in the past year which is driving the price increase. Diana forwarded an email last week with subject 'DataMesh alternatives?' suggesting the team should evaluate other options. Raj compiled usage stats showing DataMesh handles about 2 million events per day for Nexus Labs."},

    {"id": "api-alert", "label": "API Usage Alert", "content_type": "tool_result", "source_type": "system",
     "content": "Automated alert: November API usage is approaching 80% of the monthly budget cap. Current spend is projected to exceed the cap by end of month if usage continues at this rate."},

    # --- Google Meet context ---
    {"id": "meet-notes", "label": "Google Meet Standup Notes Yesterday", "content_type": "conversation", "source_type": "agent",
     "content": "Auto-generated summary from yesterday's standup on Google Meet: Raj reported iOS analytics drop under investigation. Emily showed onboarding V2 wireframes, team feedback was positive but requested larger CTAs. Backend team completed payments module refactor, 94% test coverage. Sarah mentioned board deck deadline this week. Next standup topics: Raj root cause update, Emily to share revised mockups."},
]

# ═══════════════════════════════════════════════════════════════════════════
# 14 Test Scenarios
# ═══════════════════════════════════════════════════════════════════════════

SCENARIOS = [
    # --- Original 8 ---
    {
        "name": "1. Morning Briefing",
        "query": "Good morning. What do I need to know for today?",
        "max_tokens": 350,
        "expected_keywords": ["standup", "diana", "board deck", "permission slip", "raj"],
        "description": "Synthesis across calendar + tasks + emails",
    },
    {
        "name": "2. Meeting Prep",
        "query": "I'm about to go into my 1-on-1 with Diana. What should I cover?",
        "max_tokens": 350,
        "expected_keywords": ["headcount", "churn", "datamesh", "q1", "raj"],
        "description": "Cross-reference Diana's context + CRM + emails",
    },
    {
        "name": "3. Priority Reasoning",
        "query": "I have 30 minutes before standup. What's the most important thing I should do right now?",
        "max_tokens": 200,
        "expected_keywords": ["permission slip", "standup", "raj"],
        "anti_keywords": ["finish the board deck", "write the retrospective"],
        "description": "Temporal reasoning + urgency assessment",
    },
    {
        "name": "4. Proactive Surfacing",
        "query": "Anything I'm forgetting?",
        "max_tokens": 300,
        "expected_keywords": ["luca", "dentist", "james", "birthday", "march"],
        "description": "Surface non-obvious items from across memory field",
    },
    {
        "name": "5. Status Overview",
        "query": "What's the status of everything on my plate?",
        "max_tokens": 500,
        "expected_keywords": ["board deck", "datamesh", "headcount", "raj", "permission"],
        "description": "Comprehensive task synthesis with current states",
    },
    {
        "name": "6. Multi-Turn (Turn 1)",
        "query": "What's happening with the iOS analytics issue?",
        "max_tokens": 200,
        "expected_keywords": ["12%", "consent", "sdk", "3.2.1", "hotfix"],
        "description": "Factual recall about iOS issue",
    },
    {
        "name": "7. Draft Slack Message",
        "query": "Draft a quick Slack message to Diana about the board deck progress.",
        "max_tokens": 200,
        "expected_keywords": ["churn", "slide", "tonight", "4.2"],
        "description": "Generate coherent message using specific memory data",
    },
    {
        "name": "8. Decision Support",
        "query": "The DataMesh renewal is up. What do we know and what should I consider?",
        "max_tokens": 300,
        "expected_keywords": ["10%", "15%", "lock-in", "alternatives", "3x"],
        "description": "Synthesis across emails + context for decision making",
    },

    # --- New Google Workspace scenarios ---
    {
        "name": "9. Board Deck Status",
        "query": "What's the current state of the board deck? Who's looked at it?",
        "max_tokens": 250,
        "expected_keywords": ["18 slides", "draft", "diana", "marcus", "churn"],
        "description": "Cross-reference Google Slides doc + Drive activity + conversations",
    },
    {
        "name": "10. Vendor Comparison",
        "query": "What do we know about alternatives to DataMesh? Is there a comparison anywhere?",
        "max_tokens": 250,
        "expected_keywords": ["segment", "vendor evaluation", "raj", "reliability", "pricing"],
        "description": "Recall Google Sheets evaluation + contextual vendor data",
    },
    {
        "name": "11. Draft Email",
        "query": "Draft an email to Raj approving the iOS hotfix and asking him to ship it today.",
        "max_tokens": 200,
        "expected_keywords": ["3.2.2", "consent", "approve", "ship"],
        "description": "Draft email using specific technical data from memory",
    },
    {
        "name": "12. Meeting Link Lookup",
        "query": "What's the Google Meet link for the DataMesh call tomorrow? What time is it?",
        "max_tokens": 100,
        "expected_keywords": ["meet.google.com", "11"],
        "description": "Precise factual recall from calendar data",
    },
    {
        "name": "13. Cross-Reference Sprint",
        "query": "What should I put in the sprint retro doc? What happened last sprint?",
        "max_tokens": 300,
        "expected_keywords": ["ci pipeline", "payments", "tech debt", "ios", "onboarding"],
        "description": "Cross-reference retro template + standup notes + recent work",
    },
    {
        "name": "14. End of Day Summary",
        "query": "It's 5pm. Summarize what I still need to do tonight and what's first thing tomorrow.",
        "max_tokens": 300,
        "expected_keywords": ["board deck", "churn", "8:30", "datamesh", "mia"],
        "description": "Temporal reasoning spanning today evening + tomorrow morning",
    },
]

MULTI_TURN_2 = {
    "name": "6b. Multi-Turn (Turn 2)",
    "query": "Should I approve the hotfix before or after standup?",
    "max_tokens": 150,
    "expected_keywords": ["standup", "raj", "approve", "9"],
    "description": "Uses Turn 1 context + connects to calendar",
}

# ═══════════════════════════════════════════════════════════════════════════
# Scoring
# ═══════════════════════════════════════════════════════════════════════════

def score_response(text: str, expected: list[str], anti: list[str] | None = None) -> dict:
    lower = text.lower()
    found = [k for k in expected if k.lower() in lower]
    missed = [k for k in expected if k.lower() not in lower]
    anti_found = []
    if anti:
        anti_found = [k for k in anti if k.lower() in lower]
    return {
        "score": len(found) / max(len(expected), 1),
        "found": found,
        "missed": missed,
        "anti_found": anti_found,
    }

# ═══════════════════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-url", default="http://localhost:9090")
    args = parser.parse_args()

    client = httpx.Client(base_url=args.api_url, timeout=120.0)
    scope_id = f"pa-{uuid.uuid4().hex[:6]}"
    agent_id = "pa-agent"

    lod_config = {
        "relevance_threshold": RELEVANCE_THRESHOLD,
        "decay_factor": DECAY_FACTOR,
        "max_positions_per_node": MAX_POSITIONS_PER_NODE,
        "recency_boost_1h": RECENCY_BOOST_1H,
        "recency_boost_24h": RECENCY_BOOST_24H,
        "weights": WEIGHTS,
        "momentum_factor": MOMENTUM_FACTOR,
    }

    print(f"Config: threshold={RELEVANCE_THRESHOLD} decay={DECAY_FACTOR} "
          f"budget={POSITION_BUDGET} temp={TEMPERATURE}")
    print(f"Weights: {WEIGHTS}")
    print(f"Recency: 1h={RECENCY_BOOST_1H} 24h={RECENCY_BOOST_24H}")
    print()

    # Write memory nodes
    print(f"Writing {len(MEMORY_NODES)} memory nodes (scope={scope_id})...", flush=True)
    mem_ids = []
    for node in MEMORY_NODES:
        r = client.post("/v1/memories", json={
            "scope": "tenant", "scope_id": scope_id, "agent_id": agent_id,
            "topic_id": node["id"], "topic_label": node["label"],
            "content": node["content"],
            "content_type": node.get("content_type", "knowledge"),
            "source_type": node.get("source_type", "system"),
        })
        if r.status_code == 201:
            mem_ids.append(r.json()["memory_id"])
        else:
            print(f"  WARN: failed to write {node['id']}: {r.status_code}")
    print(f"Written: {len(mem_ids)} nodes\n", flush=True)

    def generate(query, max_tokens, conversation_turns=None):
        body = {
            "scope": {"platform": True, "org_id": "nexus", "tenant_id": scope_id, "user_id": "sarah"},
            "query": query + " /no_think",
            "conversation_turns": conversation_turns or [],
            "agent_config": {
                "agent_id": agent_id,
                "personality_seed": PERSONALITY,
                "tool_definitions": [],
                "lod_config": lod_config,
            },
            "goal_topic_ids": [], "task_topic_ids": [],
            "model_tier": "balanced", "max_tokens": max_tokens,
            "temperature": TEMPERATURE, "position_budget": POSITION_BUDGET,
        }
        r = client.post("/v1/generate", json=body)
        if r.status_code != 200:
            print(f"  ERROR: {r.status_code} {r.text[:200]}")
            return None, 0, {}
        d = r.json()
        text = d.get("text", "")
        if "</think>" in text:
            text = text.split("</think>")[-1].strip()
        trace = d.get("trace", {})
        elapsed = trace.get("elapsed_ms", 0)
        return text, elapsed, trace

    # Run scenarios
    print("=" * 80)
    print("  PA AGENT SCENARIO TESTS — Qwen3-8B + KV-Engine (Revised L18)")
    print("=" * 80)

    results = []
    turn1_response = None

    for scenario in SCENARIOS:
        print(f"\n{'─'*80}")
        print(f"  {scenario['name']}: {scenario['description']}")
        print(f"  Query: \"{scenario['query']}\"")
        print(f"{'─'*80}")

        text, elapsed, trace = generate(scenario["query"], scenario["max_tokens"])

        if text is None:
            print("  ERROR: generate failed")
            results.append({"name": scenario["name"], "score": 0, "elapsed_ms": 0})
            continue

        s = score_response(text, scenario["expected_keywords"], scenario.get("anti_keywords"))
        allocs = len(trace.get("allocations", []))
        positions = trace.get("total_positions_used", 0)

        print(f"\n  Response ({elapsed:.0f}ms, {allocs} mems, {positions} pos):")
        for line in text.split("\n"):
            print(f"    {line}")
        print(f"\n  Score: {s['score']:.0%} — found {s['found']}, missed {s['missed']}")
        if s["anti_found"]:
            print(f"  ANTI-PATTERN: mentioned {s['anti_found']}")

        results.append({
            "name": scenario["name"],
            "score": s["score"],
            "found": s["found"],
            "missed": s["missed"],
            "elapsed_ms": elapsed,
            "memories": allocs,
            "positions": positions,
        })

        if scenario["name"].startswith("6."):
            turn1_response = text

    # Multi-turn Turn 2
    if turn1_response:
        print(f"\n{'─'*80}")
        print(f"  {MULTI_TURN_2['name']}: {MULTI_TURN_2['description']}")
        print(f"  Query: \"{MULTI_TURN_2['query']}\"")
        print(f"  (with Turn 1 in conversation history)")
        print(f"{'─'*80}")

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
            allocs = len(trace.get("allocations", []))
            positions = trace.get("total_positions_used", 0)
            print(f"\n  Response ({elapsed:.0f}ms, {allocs} mems, {positions} pos):")
            for line in text.split("\n"):
                print(f"    {line}")
            print(f"\n  Score: {s['score']:.0%} — found {s['found']}, missed {s['missed']}")
            results.append({
                "name": MULTI_TURN_2["name"],
                "score": s["score"],
                "found": s["found"],
                "missed": s["missed"],
                "elapsed_ms": elapsed,
            })

    # Summary
    print(f"\n{'='*80}")
    print("  SUMMARY")
    print(f"{'='*80}")
    print(f"  {'Scenario':35s} | Score | Time")
    print(f"  {'-'*35}-+-------+--------")
    total_score = 0
    for r in results:
        total_score += r["score"]
        print(f"  {r['name']:35s} | {r['score']:4.0%}  | {r['elapsed_ms']:.0f}ms")

    avg_score = total_score / max(len(results), 1)
    print(f"\n  Average topic coverage: {avg_score:.0%}")
    print(f"  Total scenarios: {len(results)}")

    # Save
    from pathlib import Path
    out = Path("tests/results") / f"pa_scenarios_{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w") as f:
        json.dump({"config": lod_config, "results": results, "avg_score": avg_score}, f, indent=2)
    print(f"\n  Results saved to {out}")

    # Cleanup
    print(f"\n  Cleaning up {len(mem_ids)} memories...")
    for mid in mem_ids:
        try:
            client.delete(f"/v1/memories/{mid}")
        except Exception:
            pass
    print("  Done.")


if __name__ == "__main__":
    main()
