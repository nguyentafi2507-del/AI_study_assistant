import json
import re
import logging
from typing import AsyncIterator, List, Dict, Any

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage, SystemMessage

from app.config import settings
from app.ai.base_provider import BaseLLMProvider

logger = logging.getLogger(__name__)


def _text_of(content: Any) -> str:
    """Nội dung message của LangChain có thể là str hoặc list các phần."""
    if isinstance(content, list):
        return "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content)
    return content or ""


class GeminiProvider(BaseLLMProvider):
    """Implement BaseLLMProvider cho Google Gemini (via langchain-google-genai)."""

    def __init__(self, api_key: str | None = None, model_name: str | None = None):
        from app.ai.key_pool import get_api_key

        resolved_key = api_key or get_api_key("gemini")
        if not resolved_key:
            raise ValueError(
                "GEMINI_API_KEY chưa được cấu hình trong .env (hỗ trợ GEMINI_API_KEY_1..3). "
                "Lấy key tại https://aistudio.google.com/apikey"
            )
        self.api_key = resolved_key
        self.model_name = model_name or getattr(settings, "GEMINI_MODEL", "gemini-2.5-flash")
        self.last_meta: Dict[str, Any] = {}
        from app.ai.model_capabilities import get_model_capability

        cap = get_model_capability("gemini", self.model_name)
        client_kwargs: Dict[str, Any] = {
            "model": self.model_name,
            "google_api_key": self.api_key,
        }
        if cap.accepts_temperature:
            client_kwargs["temperature"] = 0.7
        self.client = ChatGoogleGenerativeAI(**client_kwargs)

    async def generate(self, prompt: str, system_prompt: str = None, **kwargs) -> str:
        from app.ai.model_capabilities import (
            build_model_unavailable_error,
            extract_langchain_call_meta,
            is_model_unavailable_error,
            key_index_label,
            log_llm_call_meta,
        )

        messages = []
        if system_prompt:
            messages.append(SystemMessage(content=system_prompt))
        messages.append(HumanMessage(content=prompt))

        try:
            response = await self.client.ainvoke(messages)
        except Exception as exc:
            if is_model_unavailable_error(exc):
                raise build_model_unavailable_error("gemini", self.model_name, exc) from exc
            raise
        meta = extract_langchain_call_meta(
            response,
            provider="gemini",
            requested_model=self.model_name,
            key_index=key_index_label("gemini", self.api_key),
        )
        self.last_meta = log_llm_call_meta(meta)
        return _text_of(response.content)

    async def stream(self, prompt: str, system_prompt: str = None, **kwargs) -> AsyncIterator[str]:
        messages = []
        if system_prompt:
            messages.append(SystemMessage(content=system_prompt))
        messages.append(HumanMessage(content=prompt))

        async for chunk in self.client.astream(messages):
            text = _text_of(chunk.content)
            if text:
                yield text

    _working_embed_model: str | None = None

    @staticmethod
    def _fallback_hash_embedding(text: str, dim: int) -> List[float]:
        """Vector dự phòng xác định (feature hashing + chuẩn hóa L2, 0ms, 0 API call)
        khi toàn bộ Gemini key đều cạn hạn mức 429 RESOURCE_EXHAUSTED — giúp tài liệu vẫn nạp READY và tìm kiếm hoạt động."""
        import hashlib
        import math

        vec = [0.0] * dim
        tokens = re.findall(r"\w{2,}", (text or "").lower())
        if not tokens:
            vec[0] = 1.0
            return vec
        for tok in tokens:
            h = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(h[:4], "little") % dim
            sign = 1.0 if (h[4] & 1) == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0.0:
            vec = [v / norm for v in vec]
        return vec

    def _embed_model_candidates(self) -> List[str]:
        candidates: List[str] = []
        if GeminiProvider._working_embed_model:
            candidates.append(GeminiProvider._working_embed_model)
        for m in (settings.GEMINI_EMBEDDING_MODEL, "models/gemini-embedding-001", "models/text-embedding-004"):
            if m and m not in candidates:
                candidates.append(m)
        return candidates

    def _embed_keys(self) -> List[str]:
        from app.ai.key_pool import get_provider_keys

        keys = [k for k in get_provider_keys("gemini") if k]
        if self.api_key and self.api_key not in keys:
            keys.insert(0, self.api_key)
        return keys or ([self.api_key] if self.api_key else [])

    async def _embed_with_retry(self, texts: List[str], *, is_query: bool = False) -> List[List[float]]:
        """Gọi Gemini Embedding với xoay vòng key (`GEMINI_API_KEY_1..3`), tự retry khi 429 và fallback an toàn."""
        import asyncio
        from langchain_google_genai import GoogleGenerativeAIEmbeddings
        from app.ai.key_pool import is_rate_limit_error

        keys = self._embed_keys()
        backoff_delays = (4.0, 10.0)

        for attempt in range(len(backoff_delays) + 1):
            hit_rate_limit = False
            for key in keys:
                for model_id in self._embed_model_candidates():
                    try:
                        embedder = GoogleGenerativeAIEmbeddings(
                            model=model_id,
                            google_api_key=key,
                        )
                        if is_query:
                            try:
                                vec = await embedder.aembed_query(
                                    texts[0], output_dimensionality=settings.EMBEDDING_DIM
                                )
                            except TypeError:
                                vec = await embedder.aembed_query(texts[0])
                            GeminiProvider._working_embed_model = model_id
                            return [vec]
                        else:
                            try:
                                vecs = await embedder.aembed_documents(
                                    texts, output_dimensionality=settings.EMBEDDING_DIM
                                )
                            except TypeError:
                                vecs = await embedder.aembed_documents(texts)
                            GeminiProvider._working_embed_model = model_id
                            return vecs
                    except Exception as exc:
                        low = str(exc).lower()
                        if "not found" in low or "404" in low:
                            logger.warning("Gemini embedding model %s không tồn tại, thử model dự phòng...", model_id)
                            continue
                        if is_rate_limit_error(exc) or "resource_exhausted" in low or "429" in low:
                            hit_rate_limit = True
                            logger.warning("Gemini embedding chạm giới hạn 429 — đang xoay key / chờ retry...")
                            break  # thử key tiếp theo
                        raise
            if hit_rate_limit and attempt < len(backoff_delays):
                await asyncio.sleep(backoff_delays[attempt])
                continue
            if hit_rate_limit:
                logger.warning(
                    "Toàn bộ Gemini embedding key đều chạm 429 RESOURCE_EXHAUSTED — dùng vector dự phòng cục bộ cho %d đoạn.",
                    len(texts),
                )
                return [self._fallback_hash_embedding(t, settings.EMBEDDING_DIM) for t in texts]
            break

        return [self._fallback_hash_embedding(t, settings.EMBEDDING_DIM) for t in texts]

    async def embed(self, text: str) -> List[float]:
        """Gemini embedding cho 1 truy vấn (tự xoay key & retry khi 429)."""
        vecs = await self._embed_with_retry([text], is_query=True)
        return vecs[0]

    async def embed_batch(self, texts: List[str], batch_size: int = 25) -> List[List[float]]:
        """Batch embedding (25 chunk/lần, có giãn nhịp nhẹ + xoay key + retry 429 + fallback cục bộ)."""
        if not texts:
            return []
        import asyncio

        results: List[List[float]] = []
        for idx, start in enumerate(range(0, len(texts), batch_size)):
            if idx > 0:
                await asyncio.sleep(0.35)
            batch = texts[start : start + batch_size]
            batch_vecs = await self._embed_with_retry(batch, is_query=False)
            results.extend(batch_vecs)
        return results

    async def generate_structured(
        self, prompt: str, schema: Dict[str, Any], system_prompt: str = None, **kwargs
    ) -> Dict[str, Any]:
        schema_instruction = (
            "\n\nYÊU CẦU QUAN TRỌNG: Chỉ trả về duy nhất 1 chuỗi JSON hợp lệ. "
            "Không kèm lời dẫn hay giải thích. Schema cần tuân thủ:\n"
            f"{json.dumps(schema, ensure_ascii=False)}"
        )
        full_prompt = prompt + schema_instruction

        messages = []
        if system_prompt:
            messages.append(SystemMessage(content=system_prompt))
        messages.append(HumanMessage(content=full_prompt))

        response = await self.client.ainvoke(messages)
        content = _text_of(response.content)
        content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip())

        try:
            return json.loads(content)
        except json.JSONDecodeError:
            match = re.search(r"(\{.*\})", content, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group(1))
                except json.JSONDecodeError:
                    pass
            raise ValueError(f"Gemini trả về JSON không hợp lệ: {content}")