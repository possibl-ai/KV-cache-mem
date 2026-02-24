from __future__ import annotations

import httpx
import structlog

log = structlog.get_logger(__name__)


class VLLMError(Exception):
    """Raised when a vLLM API call fails after exhausting retries."""


class VLLMClient:
    """Async wrapper around a single vLLM OpenAI-compatible endpoint."""

    def __init__(self, base_url: str, *, model_name: str = "", timeout: float = 120.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._model_name = model_name
        self._http = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=httpx.Timeout(timeout, connect=5.0),
        )

    async def generate(
        self,
        messages: list[dict],
        max_tokens: int = 1024,
        temperature: float = 0.0,
        tools: list[dict] | None = None,
    ) -> dict:
        """Post a chat completion and return a normalised response dict.

        Returns
        -------
        dict with keys:
            text         – str | None  (assistant content)
            tool_calls   – list | None (tool-call objects from the model)
            usage        – dict        (prompt_tokens, completion_tokens)
        """
        payload: dict = {
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if self._model_name:
            payload["model"] = self._model_name
        if tools:
            payload["tools"] = tools

        try:
            resp = await self._http.post("/v1/chat/completions", json=payload)
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            log.error(
                "vllm_generate_http_error",
                status=exc.response.status_code,
                body=exc.response.text[:500],
                url=self._base_url,
            )
            raise VLLMError(
                f"vLLM returned {exc.response.status_code}"
            ) from exc
        except httpx.ConnectError as exc:
            log.error("vllm_generate_connect_error", url=self._base_url)
            raise VLLMError(
                f"Cannot reach vLLM at {self._base_url}"
            ) from exc

        data = resp.json()
        choice = data["choices"][0]
        message = choice["message"]
        usage_raw = data.get("usage", {})

        return {
            "text": message.get("content"),
            "tool_calls": message.get("tool_calls") or None,
            "usage": {
                "prompt_tokens": usage_raw.get("prompt_tokens", 0),
                "completion_tokens": usage_raw.get("completion_tokens", 0),
            },
        }

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Return embedding vectors for *texts* via /v1/embeddings."""
        payload = {"input": texts}

        try:
            resp = await self._http.post("/v1/embeddings", json=payload)
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            log.error(
                "vllm_embed_http_error",
                status=exc.response.status_code,
                body=exc.response.text[:500],
                url=self._base_url,
            )
            raise VLLMError(
                f"vLLM returned {exc.response.status_code}"
            ) from exc
        except httpx.ConnectError as exc:
            log.error("vllm_embed_connect_error", url=self._base_url)
            raise VLLMError(
                f"Cannot reach vLLM at {self._base_url}"
            ) from exc

        data = resp.json()
        return [item["embedding"] for item in data["data"]]

    async def health(self) -> bool:
        """Return ``True`` if the vLLM instance is reachable and healthy."""
        try:
            resp = await self._http.get("/health")
            return resp.status_code == 200
        except httpx.HTTPError:
            log.warning("vllm_health_unreachable", url=self._base_url)
            return False

    async def aclose(self) -> None:
        await self._http.aclose()
