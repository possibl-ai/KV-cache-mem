from __future__ import annotations

from collections import defaultdict

import structlog

from ..config import Scope

log = structlog.get_logger(__name__)

_SCOPE_ORDER: dict[str, int] = {s.value: i for i, s in enumerate(Scope)}

_CONTENT_TYPE_ORDER = {
    "goal": 0,
    "task": 1,
    "calendar": 2,
    "email": 3,
    "tool_result": 4,
    "conversation": 5,
    "knowledge": 6,
}

_CONTENT_TYPE_LABELS = {
    "goal": "Goals",
    "task": "Tasks",
    "calendar": "Calendar",
    "email": "Emails",
    "tool_result": "Tool Results",
    "conversation": "Conversations",
    "knowledge": "Knowledge",
}


def _truncate_seed(seed: str, positions: int) -> str:
    """Return the first *positions* whitespace-delimited tokens of *seed*."""
    tokens = seed.split()
    if len(tokens) <= positions:
        return seed
    return " ".join(tokens[:positions])


class PrefixAssembler:
    """Builds the ``messages`` list that is posted to vLLM.

    Ordering contract
    -----------------
    1. **System message** -- personality seed followed by memory context,
       grouped by content type (goals -> tasks -> calendar -> emails ->
       tool results -> conversations -> knowledge). Within each group,
       entries are ordered by position allocation (most first).
    2. **Conversation turns** -- hot-buffer messages in their original order.
    3. **User query** -- the new user message.
    """

    def assemble(
        self,
        personality_seed: str,
        memory_entries: list[dict],
        conversation_turns: list[dict],
        query: str,
    ) -> list[dict]:
        system_content = self._build_system(personality_seed, memory_entries)

        messages: list[dict] = [{"role": "system", "content": system_content}]
        messages.extend(conversation_turns)
        messages.append({"role": "user", "content": query})

        log.debug(
            "prefix_assembled",
            memory_entries=len(memory_entries),
            conversation_turns=len(conversation_turns),
            total_messages=len(messages),
        )
        return messages

    @staticmethod
    def _build_system(
        personality_seed: str,
        memory_entries: list[dict],
    ) -> str:
        if not memory_entries:
            return personality_seed

        by_type: dict[str, list[dict]] = defaultdict(list)
        for entry in memory_entries:
            ct = entry.get("content_type", "knowledge")
            by_type[ct].append(entry)

        sections: list[str] = []
        sorted_types = sorted(by_type.keys(), key=lambda t: _CONTENT_TYPE_ORDER.get(t, 99))

        for ct in sorted_types:
            entries = sorted(by_type[ct], key=lambda e: -(e.get("positions", 0)))
            label = _CONTENT_TYPE_LABELS.get(ct, ct.title())
            sections.append(f"{label}:")
            for entry in entries:
                topic = entry.get("topic_label", "")
                seed = entry.get("seed", "")
                positions = entry.get("positions", 0)
                truncated = _truncate_seed(seed, positions)
                sections.append(f"- {topic}: {truncated}")
            sections.append("")

        memory_block = "\n".join(sections).rstrip()
        return f"{personality_seed}\n\n{memory_block}"
