"""
Shared test fixtures: knowledge nodes, questions, and answer scoring.

Knowledge nodes use fictional internal data that the model cannot know from
training, so the baseline-vs-memory comparison is meaningful.
"""

from __future__ import annotations

from typing import Any

AGENT_ID = "test-agent-01"
AGENT_CONFIG: dict[str, Any] = {
    "personality_seed": "You are a helpful, concise assistant.",
    "tool_definitions": [],
    "lod_config": {},
    "agent_id": AGENT_ID,
}

# Each entry is a knowledge node with associated questions and expected answers.
# The content simulates real domain knowledge that the model would NOT know from
# training alone, forcing it to rely on the memory system.
KNOWLEDGE: list[dict[str, Any]] = [
    {
        "topic_id": "proj-aurora",
        "topic_label": "Project Aurora",
        "content": (
            "Project Aurora is an internal initiative launched on 2025-03-14 by the "
            "Platform Engineering team. The project lead is Mariana Voss. Its goal is "
            "to migrate all stateful services from VM-based deployments to Kubernetes "
            "on GKE Autopilot by Q3 2025. The migration budget is $2.4M. The first "
            "phase targets the billing service, inventory service, and notification "
            "service. Each service must pass a canary window of 72 hours with < 0.1% "
            "error rate before cutover. The rollback SLA is 15 minutes."
        ),
        "questions": [
            {
                "query": "Who leads Project Aurora and what is the migration budget?",
                "expected_keywords": ["Mariana Voss", "2.4"],
            },
            {
                "query": "What is the rollback SLA for Project Aurora migrations?",
                "expected_keywords": ["15 minutes"],
            },
            {
                "query": "Which services are targeted in the first phase of Project Aurora?",
                "expected_keywords": ["billing", "inventory", "notification"],
            },
        ],
    },
    {
        "topic_id": "vendor-helios",
        "topic_label": "Helios Analytics Vendor Agreement",
        "content": (
            "Helios Analytics provides the real-time dashboard platform under contract "
            "HA-2024-0892, renewed annually on June 1st. The contract value is "
            "$185,000/year with a 3% annual escalation clause. Primary contact is "
            "Derek Tan (derek.tan@heliosanalytics.io). SLA guarantees 99.95% uptime "
            "with $5,000 credit per 0.01% shortfall. Data residency is restricted to "
            "US-East and EU-West regions. The contract includes up to 50 named users "
            "with $120/user/month for additional seats."
        ),
        "questions": [
            {
                "query": "What is the annual contract value for Helios Analytics?",
                "expected_keywords": ["185,000", "185000"],
            },
            {
                "query": "What SLA uptime does Helios Analytics guarantee?",
                "expected_keywords": ["99.95"],
            },
        ],
    },
    {
        "topic_id": "incident-7742",
        "topic_label": "Incident Report INC-7742",
        "content": (
            "Incident INC-7742 occurred on 2025-01-19 at 03:47 UTC. Root cause: a "
            "misconfigured Redis sentinel in us-central1-a caused a split-brain "
            "scenario lasting 23 minutes. Impact: 12,400 failed checkout requests "
            "affecting approximately 8,100 unique users. Revenue impact estimated at "
            "$47,000. Resolution: manual failover to the secondary sentinel followed "
            "by a config patch (PR #4481). Postmortem action items: (1) add sentinel "
            "quorum health check to CI, (2) implement automatic split-brain detection "
            "alert, (3) increase Redis sentinel replicas from 3 to 5."
        ),
        "questions": [
            {
                "query": "What caused incident INC-7742 and how long did it last?",
                "expected_keywords": ["Redis sentinel", "split-brain", "23 minutes"],
            },
            {
                "query": "What was the revenue impact of incident INC-7742?",
                "expected_keywords": ["47,000", "47000"],
            },
        ],
    },
    {
        "topic_id": "policy-data-retention",
        "topic_label": "Data Retention Policy v3.1",
        "content": (
            "Data Retention Policy v3.1 (effective 2025-02-01): Production logs are "
            "retained for 90 days in hot storage (BigQuery) and 2 years in cold "
            "storage (GCS Archive). PII data must be pseudonymized within 24 hours of "
            "ingestion. Customer transaction records are retained for 7 years per SOX "
            "compliance. Deletion requests under GDPR/CCPA must be fulfilled within "
            "30 calendar days. Audit trails are immutable and retained indefinitely. "
            "Backup snapshots are taken every 6 hours with a 30-day rolling window."
        ),
        "questions": [
            {
                "query": "How long are production logs kept in hot storage under the data retention policy?",
                "expected_keywords": ["90 days", "BigQuery"],
            },
            {
                "query": "What is the GDPR deletion request deadline in the data retention policy?",
                "expected_keywords": ["30"],
            },
        ],
    },
]

# Flat list of all (topic, question) pairs for convenience
ALL_QUESTIONS: list[dict[str, Any]] = []
for _node in KNOWLEDGE:
    for _q in _node["questions"]:
        ALL_QUESTIONS.append({
            "topic_id": _node["topic_id"],
            "topic_label": _node["topic_label"],
            **_q,
        })


def score_answer(answer: str, expected_keywords: list[str]) -> float:
    """Score an answer from 0.0 to 1.0 based on expected keyword presence.

    Uses case-insensitive substring matching. Returns the fraction of
    expected keywords found in the answer.
    """
    if not expected_keywords:
        return 1.0
    answer_lower = answer.lower()
    hits = sum(1 for kw in expected_keywords if kw.lower() in answer_lower)
    return round(hits / len(expected_keywords), 3)


# Known facts for hallucination detection — if the model mentions these,
# it's inventing information not present in any seed.
HALLUCINATION_MARKERS: list[str] = [
    "Project Nebula",
    "Sarah Chen",
    "Azure DevOps",
    "$3.2M",
    "INC-9999",
    "policy v4.0",
    "200 days",
]


def check_hallucination(answer: str, seed_content: str) -> list[str]:
    """Return a list of hallucination markers found in the answer but NOT in seed_content."""
    answer_lower = answer.lower()
    seed_lower = seed_content.lower()
    return [
        marker for marker in HALLUCINATION_MARKERS
        if marker.lower() in answer_lower and marker.lower() not in seed_lower
    ]
