from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import faiss
import numpy as np
import structlog

log = structlog.get_logger(__name__)

IndexKey = tuple[str, str, str]  # (scope, scope_id, agent_id)


@dataclass
class SearchResult:
    memory_id: str
    distance: float
    scope: str
    scope_id: str


class _IndexState:
    """Wrapper holding a FAISS index and the parallel memory-id list."""

    __slots__ = ("index", "ids")

    def __init__(self, dimension: int) -> None:
        self.index: faiss.IndexFlatIP = faiss.IndexFlatIP(dimension)
        self.ids: list[str] = []


class FAISSSidecar:
    """In-process FAISS index for hot-path LOD vector lookups.

    One ``IndexFlatIP`` (inner-product) index is maintained per
    (scope, scope_id, agent_id) triple so searches can be scoped efficiently.
    """

    def __init__(self, dimension: int = 2560) -> None:
        self._dimension = dimension
        self._indexes: dict[IndexKey, _IndexState] = {}

    def _get_or_create(self, key: IndexKey) -> _IndexState:
        if key not in self._indexes:
            self._indexes[key] = _IndexState(self._dimension)
        return self._indexes[key]

    def add_vector(
        self,
        scope: str,
        scope_id: str,
        agent_id: str,
        memory_id: str,
        embedding: list[float],
    ) -> None:
        key: IndexKey = (scope, scope_id, agent_id)
        state = self._get_or_create(key)
        vec = np.array([embedding], dtype=np.float32)
        state.index.add(vec)
        state.ids.append(memory_id)
        log.debug("faiss_vector_added", memory_id=memory_id, key=key)

    def remove_vector(
        self,
        scope: str,
        scope_id: str,
        agent_id: str,
        memory_id: str,
    ) -> None:
        key: IndexKey = (scope, scope_id, agent_id)
        state = self._indexes.get(key)
        if state is None:
            return

        try:
            idx = state.ids.index(memory_id)
        except ValueError:
            return

        keep = [i for i in range(len(state.ids)) if i != idx]
        if not keep:
            self._indexes[key] = _IndexState(self._dimension)
            return

        vectors = np.array(
            [faiss.rev_swig_ptr(state.index.get_xb(), state.index.ntotal * self._dimension)
             .reshape(state.index.ntotal, self._dimension)[i]
             for i in keep],
            dtype=np.float32,
        )
        new_state = _IndexState(self._dimension)
        new_state.index.add(vectors)
        new_state.ids = [state.ids[i] for i in keep]
        self._indexes[key] = new_state
        log.debug("faiss_vector_removed", memory_id=memory_id, key=key)

    def search(
        self,
        scopes: list[tuple[str, str]],
        agent_id: str,
        query_vectors: list[list[float]],
        k: int = 100,
    ) -> list[SearchResult]:
        query = np.array(query_vectors, dtype=np.float32)
        results: list[SearchResult] = []

        for scope, scope_id in scopes:
            key: IndexKey = (scope, scope_id, agent_id)
            state = self._indexes.get(key)
            if state is None or state.index.ntotal == 0:
                continue

            actual_k = min(k, state.index.ntotal)
            distances, indices = state.index.search(query, actual_k)

            for q_idx in range(distances.shape[0]):
                for rank in range(distances.shape[1]):
                    flat_idx = int(indices[q_idx, rank])
                    if flat_idx < 0:
                        continue
                    results.append(
                        SearchResult(
                            memory_id=state.ids[flat_idx],
                            distance=float(distances[q_idx, rank]),
                            scope=scope,
                            scope_id=scope_id,
                        )
                    )

        results.sort(key=lambda r: r.distance, reverse=True)
        return results[:k]

    def index_count(self, scope: str, scope_id: str, agent_id: str) -> int:
        key: IndexKey = (scope, scope_id, agent_id)
        state = self._indexes.get(key)
        return state.index.ntotal if state else 0

    def save_index(
        self, scope: str, scope_id: str, agent_id: str, path: str
    ) -> None:
        key: IndexKey = (scope, scope_id, agent_id)
        state = self._indexes.get(key)
        if state is None:
            raise KeyError(f"No index for {key}")
        faiss.write_index(state.index, path)
        ids_path = path + ".ids.npy"
        np.save(ids_path, np.array(state.ids, dtype=object))
        log.info("faiss_index_saved", path=path, vectors=state.index.ntotal)

    def load_index(
        self, scope: str, scope_id: str, agent_id: str, path: str
    ) -> None:
        key: IndexKey = (scope, scope_id, agent_id)
        index = faiss.read_index(path)
        ids_path = path + ".ids.npy"
        ids = np.load(ids_path, allow_pickle=True).tolist()
        state = _IndexState(self._dimension)
        state.index = index
        state.ids = ids
        self._indexes[key] = state
        log.info("faiss_index_loaded", path=path, vectors=index.ntotal)
