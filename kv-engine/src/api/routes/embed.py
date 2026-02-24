from __future__ import annotations

import structlog
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

log = structlog.get_logger(__name__)
router = APIRouter(tags=["embed"])


class EmbedRequest(BaseModel):
    texts: list[str] = Field(..., min_length=1)


class EmbedResponse(BaseModel):
    embeddings: list[list[float]]


@router.post("/embed", response_model=EmbedResponse)
async def embed_texts(body: EmbedRequest, request: Request):
    embedding_client = request.app.state.embedding_client

    try:
        vectors = await embedding_client.embed(body.texts)
    except Exception as exc:
        log.error("embed_error", error=str(exc))
        raise HTTPException(status_code=502, detail=str(exc))

    return EmbedResponse(embeddings=vectors)
