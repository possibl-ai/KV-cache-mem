from __future__ import annotations

import re
from itertools import combinations
from typing import Optional

import httpx
import numpy as np
import structlog

log = structlog.get_logger(__name__)

_SEED_PROMPT = """\
You are compressing knowledge into a single information-prioritized seed for an AI agent's memory system. The seed will be truncated at arbitrary chunk boundaries to produce different detail levels.

Rules:
- Semicolon-separated chunks, each a self-contained fact
- Order by importance: most critical identifying facts first, details last
- First chunk alone must identify the topic
- First 3 chunks must capture the key facts
- Prioritize: proper nouns, acronyms expanded, specific numbers, causal relationships, decision keywords
- No filler words, no transitions, no narrative connectors
- If updating: preserve high-importance facts from existing seed, integrate new information at appropriate priority position

TOPIC: {topic_label}
{existing_seed_section}
NEW EXCHANGE:
{new_exchange}

Generate the updated seed:
"""

_CASCADE_PROMPT = """\
You are compressing knowledge into a single information-prioritized seed for an AI agent's memory system. This seed summarizes multiple child topics under one parent.

Rules:
- Semicolon-separated chunks, each a self-contained fact
- Order by importance: most critical identifying facts first, details last
- First chunk alone must identify the parent topic
- First 3 chunks must capture the key facts across all children
- Prioritize: proper nouns, acronyms expanded, specific numbers, causal relationships, decision keywords
- No filler words, no transitions, no narrative connectors

PARENT TOPIC: {parent_label}
CHILDREN KEY FACTS:
{children_facts_block}

Generate the parent seed:
"""


class TopicExtractor:
    """Resolves which memory-node topics an incoming exchange belongs to."""

    def identify_topics(
        self,
        response_meta: dict,
        exchange_text: str,
        exchange_embedding: list[float],
        existing_nodes: list,
        similarity_threshold: float = 0.7,
    ) -> list[dict]:
        """Return a list of topic descriptors for the exchange.

        Each descriptor is::

            {
                "topic_id": str,
                "topic_label": str,
                "existing_node": MemoryNode | None,
                "is_new": bool,
            }
        """
        results: list[dict] = []
        matched_ids: set[str] = set()

        explicit_tags: list[dict] = response_meta.get("topics", [])
        for tag in explicit_tags:
            topic_id = tag.get("topic_id", "")
            topic_label = tag.get("topic_label", topic_id)
            node = self._find_by_topic_id(existing_nodes, topic_id)
            if node is not None:
                matched_ids.add(node.memory_id)
            results.append({
                "topic_id": topic_id,
                "topic_label": topic_label,
                "existing_node": node,
                "is_new": node is None,
            })

        embedding_vec = np.array(exchange_embedding, dtype=np.float32)
        for node in existing_nodes:
            if node.memory_id in matched_ids:
                continue
            if node.embedding is None:
                continue
            sim = self._cosine_similarity(embedding_vec, np.array(node.embedding, dtype=np.float32))
            if sim >= similarity_threshold:
                matched_ids.add(node.memory_id)
                results.append({
                    "topic_id": node.topic_id,
                    "topic_label": node.topic_label,
                    "existing_node": node,
                    "is_new": False,
                })

        if not results:
            new_id = f"topic-{self._hash_text(exchange_text)}"
            results.append({
                "topic_id": new_id,
                "topic_label": exchange_text[:60],
                "existing_node": None,
                "is_new": True,
            })

        return results

    def check_merge(
        self,
        nodes: list,
        merge_threshold: float = 0.9,
    ) -> list[tuple]:
        """Return pairs of nodes whose embeddings exceed *merge_threshold*."""
        pairs: list[tuple] = []
        for a, b in combinations(nodes, 2):
            if a.embedding is None or b.embedding is None:
                continue
            sim = self._cosine_similarity(
                np.array(a.embedding, dtype=np.float32),
                np.array(b.embedding, dtype=np.float32),
            )
            if sim >= merge_threshold:
                pairs.append((a, b))
        return pairs

    @staticmethod
    def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return float(np.dot(a, b) / (norm_a * norm_b))

    @staticmethod
    def _find_by_topic_id(nodes: list, topic_id: str):
        for node in nodes:
            if node.topic_id == topic_id:
                return node
        return None

    @staticmethod
    def _hash_text(text: str) -> str:
        import hashlib
        return hashlib.sha256(text.encode()).hexdigest()[:12]


def _extract_chunks(seed: str, n: int) -> list[str]:
    """Split a seed into semicolon-separated chunks and return the first *n*."""
    if not seed:
        return []
    return [c.strip() for c in seed.split(";") if c.strip()][:n]


class SeedGenerator:
    """Calls the vLLM model to compress exchanges into a single information-prioritized seed."""

    def __init__(self, vllm_url: str) -> None:
        self._http = httpx.AsyncClient(
            base_url=vllm_url.rstrip("/"),
            timeout=httpx.Timeout(60.0, connect=5.0),
        )

    async def generate_seed(
        self,
        topic_label: str,
        existing_seed: Optional[str],
        new_exchange: str,
    ) -> str:
        """Produce an updated information-prioritized seed for a single memory node."""
        if existing_seed:
            existing_seed_section = f"EXISTING SEED:\n{existing_seed}\n"
        else:
            existing_seed_section = ""

        prompt = _SEED_PROMPT.format(
            topic_label=topic_label,
            existing_seed_section=existing_seed_section,
            new_exchange=new_exchange,
        )

        resp = await self._http.post(
            "/v1/chat/completions",
            json={
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 700,
                "temperature": 0.2,
            },
        )
        resp.raise_for_status()

        text = resp.json()["choices"][0]["message"]["content"]
        seed = self._parse_seed(text)

        log.info(
            "seed_generated",
            topic=topic_label,
            seed_len=len(seed),
            chunks=len(seed.split(";")),
        )
        return seed

    async def generate_cascade_seed(
        self,
        parent_label: str,
        children_seeds: list[str],
    ) -> str:
        """Generate a parent seed from the first 3 chunks of each child's seed."""
        facts_lines: list[str] = []
        for child_seed in children_seeds:
            key_chunks = _extract_chunks(child_seed, 3)
            if key_chunks:
                facts_lines.append(f"  - {'; '.join(key_chunks)}")

        prompt = _CASCADE_PROMPT.format(
            parent_label=parent_label,
            children_facts_block="\n".join(facts_lines),
        )

        resp = await self._http.post(
            "/v1/chat/completions",
            json={
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 700,
                "temperature": 0.2,
            },
        )
        resp.raise_for_status()

        text = resp.json()["choices"][0]["message"]["content"]
        seed = self._parse_seed(text)

        log.info("cascade_seed_generated", parent=parent_label, seed_len=len(seed))
        return seed

    @staticmethod
    def _parse_seed(response_text: str) -> str:
        """Strip markdown formatting and return clean seed text."""
        text = response_text.strip()
        text = re.sub(r"```[a-zA-Z]*\n?", "", text)
        text = text.replace("```", "")
        text = re.sub(r"^\s*#+\s+.*$", "", text, flags=re.MULTILINE)
        text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
        text = re.sub(r"\*([^*]+)\*", r"\1", text)
        text = re.sub(r"\n{2,}", "\n", text)
        return text.strip()

    async def aclose(self) -> None:
        await self._http.aclose()
