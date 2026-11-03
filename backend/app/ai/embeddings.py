from typing import List
from app.ai.ollama_provider import OllamaProvider
from app.config import settings

class EmbeddingService:
    """Service chịu trách nhiệm tạo vector embeddings cho tài liệu hoặc câu truy vấn."""
    
    def __init__(self):
        # Hiện tại mặc định sử dụng Ollama, sau này có thể mở rộng qua OpenAI/Gemini
        if settings.LLM_PROVIDER == "ollama":
            self.provider = OllamaProvider()
        else:
            self.provider = OllamaProvider()

    async def embed_text(self, text: str) -> List[float]:
        """Tạo vector embedding cho một chuỗi văn bản đơn lẻ (câu truy vấn)."""
        return await self.provider.embed(text)

    async def embed_chunks(self, chunks: List[str]) -> List[List[float]]:
        """Tạo danh sách vector embeddings cho nhiều chunks văn bản."""
        embeddings = []
        for chunk in chunks:
            vector = await self.provider.embed(chunk)
            embeddings.append(vector)
        return embeddings

