import asyncio
import threading
import time
from collections import OrderedDict
from typing import List, Tuple

from app.ai.factory import build_provider
from app.config import settings

# ROADMAP Giai đoạn 2: LRU cache nhỏ cho query embedding (TTL 10 phút, tối đa 256 mục)
_EMBED_CACHE_MAX = 256
_EMBED_CACHE_TTL_SECONDS = 600.0
_embed_cache: "OrderedDict[Tuple[str, str], Tuple[float, List[float]]]" = OrderedDict()
_embed_cache_lock = threading.Lock()


def clear_embedding_cache() -> None:
    with _embed_cache_lock:
        _embed_cache.clear()


def _cache_get(key: Tuple[str, str]) -> List[float] | None:
    now = time.monotonic()
    with _embed_cache_lock:
        entry = _embed_cache.get(key)
        if entry is None:
            return None
        ts, vec = entry
        if (now - ts) > _EMBED_CACHE_TTL_SECONDS:
            _embed_cache.pop(key, None)
            return None
        _embed_cache.move_to_end(key)
        return list(vec)


def _cache_set(key: Tuple[str, str], vec: List[float]) -> None:
    now = time.monotonic()
    with _embed_cache_lock:
        _embed_cache[key] = (now, list(vec))
        _embed_cache.move_to_end(key)
        while len(_embed_cache) > _EMBED_CACHE_MAX:
            _embed_cache.popitem(last=False)


class EmbeddingService:
    """Tạo vector embeddings, provider chọn qua EMBEDDING_PROVIDER (có LRU cache cho query ngắn)."""

    def __init__(self):
        self.provider_name = (settings.EMBEDDING_PROVIDER or "ollama").lower().strip()
        self.provider = build_provider(self.provider_name)

    async def embed_text(self, text: str) -> List[float]:
        norm = " ".join((text or "").strip().lower().split())
        # Chỉ cache truy vấn ngắn (<= 512 ký tự) để tiết kiệm RAM trên Free-tier
        if norm and len(norm) <= 512:
            key = (self.provider_name, norm)
            cached = _cache_get(key)
            if cached is not None:
                return cached
            vec = await self.provider.embed(text)
            if vec:
                _cache_set(key, vec)
            return vec
        return await self.provider.embed(text)

    async def embed_chunks(self, chunks: List[str], concurrency: int = 4) -> List[List[float]]:
        if not chunks:
            return []
        batch_fn = getattr(self.provider, "embed_batch", None)
        if callable(batch_fn):
            return await batch_fn(chunks)

        sem = asyncio.Semaphore(concurrency)

        async def _one(chunk: str) -> List[float]:
            async with sem:
                return await self.provider.embed(chunk)

        # gather giữ nguyên thứ tự đầu vào
        return list(await asyncio.gather(*(_one(c) for c in chunks)))
