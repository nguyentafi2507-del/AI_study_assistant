import uuid
import logging
from typing import List, Dict, Any
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue
from app.config import settings

logger = logging.getLogger("app.vector_store")


class VectorStore:
    """Wrapper đóng gói Qdrant Vector Database cho bài toán RAG."""

    def __init__(self):
        self.client = QdrantClient(host=settings.QDRANT_HOST, port=settings.QDRANT_PORT)
        self.collection_name = settings.QDRANT_COLLECTION_NAME
        self._ensure_collection_exists()

    def _ensure_collection_exists(self):
        # Số chiều phải khớp model embedding đang dùng (hiện 1024)
        vector_size = 1024
        if settings.LLM_PROVIDER == "openai":
            vector_size = 1536

        try:
            collections = self.client.get_collections()
            exists = any(c.name == self.collection_name for c in collections.collections)
            if not exists:
                self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
                )
        except Exception as e:
            logger.error(f"Lỗi kiểm tra/tạo Collection trong Qdrant: {str(e)}")

    def add_chunks(self, document_id: uuid.UUID, chunks: List[str], embeddings: List[List[float]]) -> None:
        """Thêm các vector chunks của tài liệu vào Qdrant."""
        points = [
            PointStruct(
                id=str(uuid.uuid4()),
                vector=vector,
                payload={
                    "document_id": str(document_id),
                    "chunk_index": idx,
                    "content": chunk_content,
                },
            )
            for idx, (chunk_content, vector) in enumerate(zip(chunks, embeddings))
        ]
        self.client.upsert(collection_name=self.collection_name, points=points)

    def similarity_search(self, document_id: uuid.UUID, query_embedding: List[float], k: int = 5) -> List[Dict[str, Any]]:
        """Tìm các chunk tương đồng nhất, lọc theo document_id."""
        response = self.client.query_points(
            collection_name=self.collection_name,
            query=query_embedding,
            query_filter=Filter(
                must=[FieldCondition(key="document_id", match=MatchValue(value=str(document_id)))]
            ),
            limit=k,
            with_payload=True,
        )
        return [
            {
                "content": hit.payload["content"],
                "chunk_index": hit.payload["chunk_index"],
                "score": hit.score,
            }
            for hit in response.points
        ]

    def delete_document(self, document_id: uuid.UUID) -> None:
        """Xóa toàn bộ vectors thuộc tài liệu cụ thể."""
        self.client.delete(
            collection_name=self.collection_name,
            points_selector=Filter(
                must=[FieldCondition(key="document_id", match=MatchValue(value=str(document_id)))]
            ),
        )