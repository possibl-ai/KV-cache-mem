"""
Vertex AI Embedding Client

Wraps the Qwen3-4B embedding model deployed on Vertex AI Model Garden.
Provides the same interface as VLLMClient.embed() so it can be used
as a drop-in replacement for embedding operations.
"""

from __future__ import annotations

import httpx
import structlog
import google.auth
import google.auth.transport.requests

log = structlog.get_logger(__name__)

VERTEX_EMBED_URL = (
    "https://mg-endpoint-48438409-30e6-4be5-8ac6-71a1ae11d1b4"
    ".us-east1-737029860794.prediction.vertexai.goog"
    "/v1/projects/modelhub-dev/locations/us-east1/endpoints/"
    "mg-endpoint-48438409-30e6-4be5-8ac6-71a1ae11d1b4:predict"
)

EMBEDDING_DIMENSION = 2560


class VertexEmbeddingClient:
    """Async client for the Vertex AI Qwen3-4B embedding endpoint."""

    def __init__(
        self,
        endpoint_url: str = VERTEX_EMBED_URL,
        timeout: float = 30.0,
    ) -> None:
        self._url = endpoint_url
        self._timeout = timeout
        self._credentials = None
        self._http = httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=5.0))

    def _get_auth_token(self) -> str:
        if self._credentials is None or not self._credentials.valid:
            self._credentials, _ = google.auth.default(
                scopes=["https://www.googleapis.com/auth/cloud-platform"]
            )
            self._credentials.refresh(google.auth.transport.requests.Request())
        return self._credentials.token

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed texts via the Vertex AI endpoint.

        The Vertex AI Model Garden predict endpoint expects:
        {"instances": [{"text": "..."}, ...]}

        Returns a list of 2560-dim embedding vectors.
        """
        token = self._get_auth_token()

        payload = {
            "instances": [{"inputs": t} for t in texts],
        }

        try:
            resp = await self._http.post(
                self._url,
                json=payload,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
            )
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            log.error(
                "vertex_embed_http_error",
                status=exc.response.status_code,
                body=exc.response.text[:500],
                url=self._url,
            )
            raise RuntimeError(
                f"Vertex AI embedding returned {exc.response.status_code}: "
                f"{exc.response.text[:200]}"
            ) from exc
        except httpx.ConnectError as exc:
            log.error("vertex_embed_connect_error", url=self._url)
            raise RuntimeError(
                f"Cannot reach Vertex AI embedding at {self._url}"
            ) from exc

        data = resp.json()
        predictions = data.get("predictions", [])

        if not predictions:
            log.error("vertex_embed_empty_response", data=str(data)[:500])
            raise RuntimeError("Vertex AI returned empty predictions")

        embeddings = []
        for pred in predictions:
            if isinstance(pred, dict) and "embedding" in pred:
                embeddings.append(pred["embedding"])
            elif isinstance(pred, dict) and "values" in pred:
                embeddings.append(pred["values"])
            elif isinstance(pred, list) and pred and isinstance(pred[0], (int, float)):
                embeddings.append(pred)
            elif isinstance(pred, list) and pred and isinstance(pred[0], list):
                # Vertex AI sometimes wraps in an extra list
                embeddings.append(pred[0])
            else:
                log.warning("vertex_embed_unknown_format", prediction_type=type(pred).__name__)
                embeddings.append(pred)

        log.info("vertex_embed_success", count=len(embeddings), dim=len(embeddings[0]) if embeddings else 0)
        return embeddings

    async def health(self) -> bool:
        """Quick check that the endpoint is reachable."""
        try:
            result = await self.embed(["health check"])
            return len(result) == 1 and len(result[0]) == EMBEDDING_DIMENSION
        except Exception:
            return False

    async def aclose(self) -> None:
        await self._http.aclose()
