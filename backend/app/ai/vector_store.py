"""Vector Store cho bài toán RAG — hỗ trợ 2 backend:
- `qdrant` (mặc định khi chạy local Docker Compose hoặc Qdrant Cloud).
- `postgres` (lưu trực tiếp trong PostgreSQL / Neon Free / Supabase Free — 0đ, KHÔNG cần Qdrant Cloud hay thẻ ngân hàng).
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import json
import logging
import math
import uuid
from typing import Any, Dict, List, Optional

from app.config import settings

logger = logging.getLogger("app.vector_store")

_PG_EXECUTOR = concurrent.futures.ThreadPoolExecutor(max_workers=2, thread_name_prefix="pgvec")


def use_postgres_vector_backend() -> bool:
    backend = (getattr(settings, "VECTOR_BACKEND", "qdrant") or "qdrant").strip().lower()
    host = (getattr(settings, "QDRANT_HOST", "") or "").strip().lower()
    return backend == "postgres" or host in ("", "postgres", "none")


def _cosine_similarity(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = math.fsum(x * y for x, y in zip(a, b))
    na = math.sqrt(math.fsum(x * x for x in a))
    nb = math.sqrt(math.fsum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _asyncpg_connect_kwargs() -> tuple[str, dict]:
    from app.core.database import normalize_async_database_url

    clean_url, cargs = normalize_async_database_url(settings.DATABASE_URL)
    if clean_url.startswith("postgresql+asyncpg://"):
        clean_url = "postgresql://" + clean_url[len("postgresql+asyncpg://") :]
    kw: dict = {}
    if "ssl" in cargs:
        kw["ssl"] = cargs["ssl"]
    return clean_url, kw


def _asyncpg_dsn() -> str:
    dsn, _ = _asyncpg_connect_kwargs()
    return dsn


def _run_async(coro):
    """Chạy coroutine an toàn dù thread hiện tại đã có event loop (FastAPI) hay chưa (Celery/sync)."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    return _PG_EXECUTOR.submit(asyncio.run, coro).result()


class _PostgresVectorBackend:
    """Lưu & tìm kiếm cosine similarity trực tiếp trên PostgreSQL (Neon / Supabase / Postgres thường)."""

    _table_ready = False

    def __init__(self, collection_name: str):
        self.collection_name = collection_name
        self._ensure_table()

    def _ensure_table(self) -> None:
        if _PostgresVectorBackend._table_ready:
            return
        dsn, kw = _asyncpg_connect_kwargs()
        if not dsn.startswith(("postgresql://", "postgres://")):
            return

        async def _ddl():
            import asyncpg

            conn = await asyncpg.connect(dsn, **kw)
            try:
                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS document_vectors (
                        id TEXT PRIMARY KEY,
                        collection_name TEXT NOT NULL,
                        document_id TEXT NOT NULL,
                        chunk_index INTEGER NOT NULL,
                        content TEXT NOT NULL,
                        page INTEGER,
                        embedding TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS ix_document_vectors_col_doc
                        ON document_vectors (collection_name, document_id);
                    """
                )
            finally:
                await conn.close()

        try:
            _run_async(_ddl())
            _PostgresVectorBackend._table_ready = True
        except Exception as exc:
            logger.error("Không thể khởi tạo bảng document_vectors trên PostgreSQL: %s", exc)

    def add_chunks(
        self,
        document_id: uuid.UUID,
        chunks: List[str],
        embeddings: List[List[float]],
        pages: Optional[List[int]] = None,
    ) -> None:
        dsn, kw = _asyncpg_connect_kwargs()
        doc_str = str(document_id)
        rows = [
            (
                str(uuid.uuid4()),
                self.collection_name,
                doc_str,
                idx,
                chunk_content,
                pages[idx] if pages else None,
                json.dumps(vector),
            )
            for idx, (chunk_content, vector) in enumerate(zip(chunks, embeddings))
        ]
        if not rows:
            return

        async def _insert():
            import asyncpg

            conn = await asyncpg.connect(dsn, **kw)
            try:
                async with conn.transaction():
                    await conn.execute(
                        "DELETE FROM document_vectors WHERE collection_name = $1 AND document_id = $2",
                        self.collection_name,
                        doc_str,
                    )
                    await conn.executemany(
                        """
                        INSERT INTO document_vectors
                            (id, collection_name, document_id, chunk_index, content, page, embedding)
                        VALUES ($1, $2, $3, $4, $5, $6, $7)
                        """,
                        rows,
                    )
            finally:
                await conn.close()

        _run_async(_insert())

    def similarity_search(
        self, document_id: uuid.UUID, query_embedding: List[float], k: int = 5
    ) -> List[Dict[str, Any]]:
        dsn, kw = _asyncpg_connect_kwargs()
        doc_str = str(document_id)

        async def _fetch():
            import asyncpg

            conn = await asyncpg.connect(dsn, **kw)
            try:
                return await conn.fetch(
                    """
                    SELECT chunk_index, content, page, embedding
                    FROM document_vectors
                    WHERE collection_name = $1 AND document_id = $2
                    """,
                    self.collection_name,
                    doc_str,
                )
            finally:
                await conn.close()

        records = _run_async(_fetch())
        scored: List[Dict[str, Any]] = []
        for r in records:
            try:
                vec = json.loads(r["embedding"])
            except Exception:
                continue
            score = _cosine_similarity(query_embedding, vec)
            scored.append(
                {
                    "content": r["content"],
                    "chunk_index": int(r["chunk_index"]),
                    "page": r["page"],
                    "score": float(score),
                }
            )
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:k]

    def delete_document(self, document_id: uuid.UUID | str) -> None:
        dsn, kw = _asyncpg_connect_kwargs()
        doc_str = str(document_id)

        async def _delete():
            import asyncpg

            conn = await asyncpg.connect(dsn, **kw)
            try:
                await conn.execute(
                    "DELETE FROM document_vectors WHERE collection_name = $1 AND document_id = $2",
                    self.collection_name,
                    doc_str,
                )
            finally:
                await conn.close()

        _run_async(_delete())


class VectorStore:
    """Wrapper thống nhất Vector Database cho bài toán RAG (Qdrant hoặc PostgreSQL/Neon)."""

    def __init__(self):
        # Gắn dimension vào tên collection: đổi model embedding sẽ không bị lỗi lệch size
        self.collection_name = f"{settings.QDRANT_COLLECTION_NAME}_{settings.EMBEDDING_DIM}"
        self._pg: Optional[_PostgresVectorBackend] = None
        self.client = None

        if use_postgres_vector_backend():
            self._pg = _PostgresVectorBackend(self.collection_name)
        else:
            from qdrant_client import QdrantClient

            host = (settings.QDRANT_HOST or "localhost").strip()
            api_key = (settings.QDRANT_API_KEY or "").strip() or None
            if host.startswith(("http://", "https://")):
                self.client = QdrantClient(url=host, api_key=api_key)
            else:
                self.client = QdrantClient(host=host, port=settings.QDRANT_PORT, api_key=api_key)
            self._ensure_collection_exists()

    def _ensure_collection_exists(self):
        if self._pg is not None or self.client is None:
            return
        from qdrant_client.models import Distance, VectorParams

        try:
            collections = self.client.get_collections()
            exists = any(c.name == self.collection_name for c in collections.collections)
            if not exists:
                self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=VectorParams(size=settings.EMBEDDING_DIM, distance=Distance.COSINE),
                )
        except Exception as e:
            logger.error(f"Lỗi kiểm tra/tạo Collection trong Qdrant: {e}")

    def add_chunks(
        self,
        document_id: uuid.UUID,
        chunks: List[str],
        embeddings: List[List[float]],
        pages: Optional[List[int]] = None,
    ) -> None:
        """Thêm các vector chunks của tài liệu vào Vector Store."""
        if self._pg is not None:
            self._pg.add_chunks(document_id, chunks, embeddings, pages=pages)
            return

        from qdrant_client.models import PointStruct

        points = [
            PointStruct(
                id=str(uuid.uuid4()),
                vector=vector,
                payload={
                    "document_id": str(document_id),
                    "chunk_index": idx,
                    "content": chunk_content,
                    "page": pages[idx] if pages else None,
                },
            )
            for idx, (chunk_content, vector) in enumerate(zip(chunks, embeddings))
        ]
        self.client.upsert(collection_name=self.collection_name, points=points)

    def similarity_search(self, document_id: uuid.UUID, query_embedding: List[float], k: int = 5) -> List[Dict[str, Any]]:
        """Tìm các chunk tương đồng nhất, lọc theo document_id."""
        if self._pg is not None:
            return self._pg.similarity_search(document_id, query_embedding, k=k)

        from qdrant_client.models import FieldCondition, Filter, MatchValue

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
                "page": hit.payload.get("page"),
                "score": hit.score,
            }
            for hit in response.points
        ]

    def delete_document(self, document_id: uuid.UUID | str) -> None:
        """Xóa toàn bộ vectors thuộc tài liệu cụ thể."""
        if self._pg is not None:
            self._pg.delete_document(document_id)
            return

        from qdrant_client.models import FieldCondition, Filter, MatchValue

        self.client.delete(
            collection_name=self.collection_name,
            points_selector=Filter(
                must=[FieldCondition(key="document_id", match=MatchValue(value=str(document_id)))]
            ),
        )

    def delete_by_document_id(self, document_id: uuid.UUID | str) -> None:
        """Alias tương thích cho `workspace_center_service.purge_trash_item_complete`."""
        self.delete_document(document_id)
