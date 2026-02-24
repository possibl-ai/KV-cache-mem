from __future__ import annotations

import os
import shutil
from collections import OrderedDict
from pathlib import Path

import structlog

log = structlog.get_logger(__name__)


class LocalKVCache:
    """LRU-evicting local SSD cache for KV tensors on GPU nodes.

    Files are stored under ``{cache_dir}/{memory_id}/{model_id}.safetensors``.
    An access-ordered dict tracks entries so the least-recently-used files
    can be evicted when the cache exceeds *max_size_gb*.
    """

    def __init__(
        self, cache_dir: str = "/kv-cache", max_size_gb: float = 100.0
    ) -> None:
        self._cache_dir = Path(cache_dir)
        self._max_size_bytes = int(max_size_gb * (1024 ** 3))
        self._current_size = 0
        self._entries: OrderedDict[str, int] = OrderedDict()
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._scan_existing()

    # -- public API ---------------------------------------------------------

    def get(self, memory_id: str, model_id: str) -> bytes | None:
        key = self._key(memory_id, model_id)
        if key not in self._entries:
            return None
        self._entries.move_to_end(key)
        path = self._path(memory_id, model_id)
        try:
            return path.read_bytes()
        except FileNotFoundError:
            self._entries.pop(key, None)
            return None

    def put(self, memory_id: str, model_id: str, data: bytes) -> None:
        key = self._key(memory_id, model_id)
        path = self._path(memory_id, model_id)

        if key in self._entries:
            self._current_size -= self._entries[key]
            self._entries.pop(key)

        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

        size = len(data)
        self._entries[key] = size
        self._current_size += size

        if self._current_size > self._max_size_bytes:
            self.evict_lru()

        log.debug(
            "local_cache_put",
            memory_id=memory_id,
            model_id=model_id,
            size_bytes=size,
        )

    def evict_lru(self) -> None:
        while self._current_size > self._max_size_bytes and self._entries:
            oldest_key, oldest_size = self._entries.popitem(last=False)
            memory_id, model_id = oldest_key.split("|", 1)
            path = self._path(memory_id, model_id)
            try:
                path.unlink(missing_ok=True)
                parent = path.parent
                if parent.exists() and not any(parent.iterdir()):
                    parent.rmdir()
            except OSError:
                pass
            self._current_size -= oldest_size
            log.debug("local_cache_evicted", key=oldest_key, freed=oldest_size)

    # -- internals ----------------------------------------------------------

    @staticmethod
    def _key(memory_id: str, model_id: str) -> str:
        return f"{memory_id}|{model_id}"

    def _path(self, memory_id: str, model_id: str) -> Path:
        return self._cache_dir / memory_id / f"{model_id}.safetensors"

    def _scan_existing(self) -> None:
        """Rebuild LRU state from files already on disk."""
        if not self._cache_dir.exists():
            return
        entries: list[tuple[float, str, int]] = []
        for mem_dir in self._cache_dir.iterdir():
            if not mem_dir.is_dir():
                continue
            for tensor_file in mem_dir.glob("*.safetensors"):
                model_id = tensor_file.stem
                key = self._key(mem_dir.name, model_id)
                size = tensor_file.stat().st_size
                atime = tensor_file.stat().st_atime
                entries.append((atime, key, size))
        entries.sort()
        for _, key, size in entries:
            self._entries[key] = size
            self._current_size += size
        log.info(
            "local_cache_scanned",
            entries=len(self._entries),
            total_mb=round(self._current_size / (1024 ** 2), 1),
        )
