from __future__ import annotations

import asyncio
from dataclasses import dataclass

import structlog

from .client import VLLMClient

log = structlog.get_logger(__name__)


@dataclass(frozen=True)
class ModelTierConfig:
    """Describes a single model tier (mirrors the ``tiers.*`` block in models.yaml)."""

    model_id: str
    hf_model_name: str
    vllm_url: str
    quantization: str = ""
    gpu_type: str = ""
    active_params: str = ""
    max_model_len: int = 32768
    target_latency_ms: int = 2000
    use_cases: tuple[str, ...] = ()


class TierRouter:
    """Holds one :class:`VLLMClient` per configured tier and routes requests."""

    def __init__(self, tier_configs: dict[str, ModelTierConfig]) -> None:
        if not tier_configs:
            raise ValueError("tier_configs must contain at least one tier")
        self._configs = tier_configs
        self._clients: dict[str, VLLMClient] = {
            name: VLLMClient(cfg.vllm_url, model_name=cfg.hf_model_name)
            for name, cfg in tier_configs.items()
        }
        log.info(
            "tier_router_init",
            tiers=list(self._clients.keys()),
        )

    def get_client(self, tier: str) -> VLLMClient:
        """Return the client for *tier*, or raise :class:`ValueError`."""
        try:
            return self._clients[tier]
        except KeyError:
            raise ValueError(
                f"Unknown tier {tier!r}; available: {list(self._clients)}"
            )

    async def available_tiers(self) -> list[str]:
        """Return tier names whose vLLM endpoint is currently healthy."""
        checks = {
            name: asyncio.create_task(client.health())
            for name, client in self._clients.items()
        }
        await asyncio.gather(*checks.values(), return_exceptions=True)

        healthy: list[str] = []
        for name, task in checks.items():
            try:
                if task.result() is True:
                    healthy.append(name)
            except Exception:
                log.warning("tier_health_check_failed", tier=name)
        return healthy

    def get_embedding_client(self) -> VLLMClient:
        """Return the *fast* tier client (canonical embedding model)."""
        if "fast" not in self._clients:
            raise ValueError("No 'fast' tier configured for embeddings")
        return self._clients["fast"]

    async def aclose(self) -> None:
        for client in self._clients.values():
            await client.aclose()
