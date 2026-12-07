import uuid
import logging
from typing import Any, AsyncIterator, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.base_provider import BaseLLMProvider
from app.ai.embeddings import EmbeddingService
from app.ai.retrieval import bm25_rank, rerank_candidates, rrf_fuse
from app.ai.vector_store import VectorStore
from app.config import settings
from app.ai.factory import build_provider
from app.models.document import DocumentChunk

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

    async def retrieve_with_sources(
        self,
        docs: List[Any],
        query: str,
        total_k: int = 10,
        db: Optional[AsyncSession] = None,
    ) -> List[Dict[str, Any]]:
        """Hybrid Search (Qdrant Vector + BM25 RRF) kết hợp Reranking.
        Trả về danh sách chunk kèm nguồn: document_id, title, page, chunk_index, content, score."""
        if not docs:
            return []
        per_doc_k = max(4, -(-total_k * 2 // len(docs)))
        query_vector = await self.embedding_service.embed_text(query)

        vector_items: List[Dict[str, Any]] = []
        title_by_id = {str(d.id): d.title for d in docs}
        for doc in docs:
            for r in self.vector_store.similarity_search(doc.id, query_vector, per_doc_k):
                vector_items.append(
                    {
                        "document_id": str(doc.id),
                        "title": doc.title,
                        "page": r.get("page"),
                        "chunk_index": r["chunk_index"],
                        "content": r["content"],
                        "score": r["score"],
                    }
                )
        vector_items.sort(key=lambda x: x["score"], reverse=True)

        # Nếu có DB session: chạy thêm BM25 trên DocumentChunk để kết hợp Hybrid Search (RRF)
        bm25_items: List[Dict[str, Any]] = []
        if db is not None:
            doc_ids = [d.id for d in docs]
            rows = (
                await db.execute(
                    select(DocumentChunk).where(DocumentChunk.document_id.in_(doc_ids)).limit(600)
                )
            ).scalars().all()
            raw_chunks = [
                {
                    "document_id": str(ch.document_id),
                    "title": title_by_id.get(str(ch.document_id), "Tài liệu"),
                    "page": ch.page_number,
                    "chunk_index": ch.chunk_index,
                    "content": ch.content,
                    "score": 0.0,
                }
                for ch in rows
            ]
            bm25_items = bm25_rank(query, raw_chunks)[: total_k * 2]

        fused = rrf_fuse(vector_items, bm25_items) if bm25_items else vector_items
        return rerank_candidates(query, fused, top_k=total_k)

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

    async def stream_with_context(
        self, prompt_template: str, chunks: List[str], **kwargs
    ) -> AsyncIterator[str]:
        """Như generate_with_context nhưng trả về từng đoạn chữ ngay khi model sinh ra."""
        context = "\n---\n".join(chunks)
        prompt = prompt_template.format(context=context, **kwargs)

        provider = self.get_llm_provider()
        async for piece in provider.stream(prompt):
            yield piece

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