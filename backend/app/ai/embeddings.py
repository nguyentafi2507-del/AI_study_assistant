import asyncio
from typing import List

from app.ai.factory import build_provider
from app.config import settings


class EmbeddingService:
    """Tạo vector embeddings, provider chọn qua EMBEDDING_PROVIDER."""

    def __init__(self):
        self.provider = build_provider(settings.EMBEDDING_PROVIDER)

    async def embed_text(self, text: str) -> List[float]:
        return await self.provider.embed(text)

    async def embed_chunks(self, chunks: List[str], concurrency: int = 4) -> List[List[float]]:
        sem = asyncio.Semaphore(concurrency)

        async def _one(chunk: str) -> List[float]:
            async with sem:
                return await self.provider.embed(chunk)

        # gather giữ nguyên thứ tự đầu vào
        return list(await asyncio.gather(*(_one(c) for c in chunks)))