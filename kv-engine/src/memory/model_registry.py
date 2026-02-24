from __future__ import annotations

import structlog

log = structlog.get_logger(__name__)


class ModelRegistry:
    """Track the active model for each inference tier.

    When a model changes (e.g. a new Qwen checkpoint is deployed to the
    ``fast`` tier), callers use the returned previous model-id to trigger
    KV-cache invalidation.
    """

    def __init__(self) -> None:
        self._tiers: dict[str, str] = {}

    def register_model(self, tier: str, model_id: str) -> str | None:
        """Register *model_id* for *tier*.

        Returns the previous model-id if it differs (signalling that KV
        caches for the old model should be invalidated), or ``None`` if
        the model hasn't changed or the tier is new.
        """
        previous = self._tiers.get(tier)
        self._tiers[tier] = model_id

        if previous is not None and previous != model_id:
            log.info(
                "model_changed",
                tier=tier,
                old_model=previous,
                new_model=model_id,
            )
            return previous
        return None

    def get_model_id(self, tier: str) -> str:
        try:
            return self._tiers[tier]
        except KeyError:
            raise KeyError(f"No model registered for tier '{tier}'")

    def is_model_current(self, tier: str, model_id: str) -> bool:
        return self._tiers.get(tier) == model_id
