import uuid
import logging
from typing import List, Dict, Any

from app.ai.base_provider import BaseLLMProvider
from app.ai.embeddings import EmbeddingService
from app.ai.vector_store import VectorStore
from app.config import settings
from app.ai.factory import build_provider

logger = logging.getLogger(__name__)


class AIService:
    """Service điều phối toàn bộ AI pipeline bao gồm RAG và LLM generation."""

    def __init__(self):
        self.embedding_service = EmbeddingService()
        self.vector_store = VectorStore()

    def get_llm_provider(self) -> BaseLLMProvider:
        return build_provider(settings.LLM_PROVIDER)

    async def retrieve_relevant_chunks(self, document_id: uuid.UUID, query: str, k: int = 5) -> List[str]:
        """Thực hiện RAG: Embed câu query và lấy các chunk tài liệu liên quan nhất từ Qdrant."""
        query_vector = await self.embedding_service.embed_text(query)
        search_results = self.vector_store.similarity_search(document_id, query_vector, k)

        # Sắp xếp các chunks theo thứ tự chunk_index ban đầu để giữ mạch văn bản
        sorted_results = sorted(search_results, key=lambda x: x["chunk_index"])
        return [item["content"] for item in sorted_results]

    async def retrieve_across_documents(
        self, docs: List[Any], query: str, total_k: int = 10, label: bool = False
    ) -> List[str]:
        """Lấy chunks từ nhiều tài liệu của một đoạn chat.
        Tổng ~total_k đoạn, chia đều cho các tài liệu (mỗi tài liệu tối thiểu 2 đoạn).
        label=True: gắn tên tài liệu vào đầu mỗi đoạn."""
        if not docs:
            return []
        per_doc_k = max(2, -(-total_k // len(docs)))
        chunks: List[str] = []
        for doc in docs:
            found = await self.retrieve_relevant_chunks(doc.id, query, k=per_doc_k)
            if label:
                chunks += [f"[Tài liệu: {doc.title}]\n{c}" for c in found]
            else:
                chunks += found
        return chunks

    async def generate_with_context(self, prompt_template: str, chunks: List[str], **kwargs) -> str:
        """Tạo văn bản thuần túy sử dụng context trích xuất từ tài liệu."""
        context = "\n---\n".join(chunks)
        prompt = prompt_template.format(context=context, **kwargs)

        provider = self.get_llm_provider()
        return await provider.generate(prompt)

    async def generate_structured_with_context(
        self,
        prompt_template: str,
        chunks: List[str],
        schema: Dict[str, Any],
        **kwargs
    ) -> Dict[str, Any]:
        """Tạo dữ liệu có cấu trúc (JSON) sử dụng context trích xuất từ tài liệu."""
        context = "\n---\n".join(chunks)
        prompt = prompt_template.format(context=context, **kwargs)

        provider = self.get_llm_provider()
        return await provider.generate_structured(prompt, schema)