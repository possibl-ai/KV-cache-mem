from __future__ import annotations

import asyncio
from functools import partial

import structlog
from google.cloud import aiplatform_v1

from .faiss_sidecar import SearchResult

log = structlog.get_logger(__name__)


class VertexAIIndex:
    """Client for Vertex AI Matching Engine (Vector Search).

    Used as the durable cross-scope index and backup when the in-process
    FAISS sidecar doesn't have a warm copy.
    """

    def __init__(
        self, project_id: str, region: str, index_endpoint_id: str
    ) -> None:
        self._project_id = project_id
        self._region = region
        self._index_endpoint_id = index_endpoint_id
        self._endpoint_name = (
            f"projects/{project_id}/locations/{region}"
            f"/indexEndpoints/{index_endpoint_id}"
        )
        self._client = aiplatform_v1.MatchServiceClient(
            client_options={"api_endpoint": f"{region}-aiplatform.googleapis.com"}
        )

    async def search(
        self,
        query_vectors: list[list[float]],
        filters: dict,
        k: int = 100,
    ) -> list[SearchResult]:
        queries = [
            aiplatform_v1.FindNeighborsRequest.Query(
                datapoint=aiplatform_v1.IndexDatapoint(
                    feature_vector=vec,
                    restricts=[
                        aiplatform_v1.IndexDatapoint.Restriction(
                            namespace=key, allow_list=[val]
                        )
                        for key, val in filters.items()
                    ],
                ),
                neighbor_count=k,
            )
            for vec in query_vectors
        ]

        request = aiplatform_v1.FindNeighborsRequest(
            index_endpoint=self._endpoint_name,
            deployed_index_id=self._index_endpoint_id,
            queries=queries,
        )

        loop = asyncio.get_running_loop()
        response = await loop.run_in_executor(
            None, partial(self._client.find_neighbors, request=request)
        )

        results: list[SearchResult] = []
        for query_result in response.nearest_neighbors:
            for neighbor in query_result.neighbors:
                dp = neighbor.datapoint
                results.append(
                    SearchResult(
                        memory_id=dp.datapoint_id,
                        distance=neighbor.distance,
                        scope=filters.get("scope", ""),
                        scope_id=filters.get("scope_id", ""),
                    )
                )
        return results

    async def upsert(
        self, memory_id: str, embedding: list[float], metadata: dict
    ) -> None:
        datapoint = aiplatform_v1.IndexDatapoint(
            datapoint_id=memory_id,
            feature_vector=embedding,
            restricts=[
                aiplatform_v1.IndexDatapoint.Restriction(
                    namespace=key, allow_list=[str(val)]
                )
                for key, val in metadata.items()
            ],
        )

        request = aiplatform_v1.UpsertDatapointsRequest(
            index=self._endpoint_name,
            datapoints=[datapoint],
        )

        loop = asyncio.get_running_loop()
        await loop.run_in_executor(
            None, partial(self._client.upsert_datapoints, request=request)
        )
        log.info("vertex_upserted", memory_id=memory_id)

    async def delete(self, memory_id: str) -> None:
        request = aiplatform_v1.RemoveDatapointsRequest(
            index=self._endpoint_name,
            datapoint_ids=[memory_id],
        )

        loop = asyncio.get_running_loop()
        await loop.run_in_executor(
            None,
            partial(self._client.remove_datapoints, request=request),
        )
        log.info("vertex_deleted", memory_id=memory_id)
