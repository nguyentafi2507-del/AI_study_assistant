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

    async def embed(self, text: str) -> List[float]:
        """Gemini embedding — dùng self.api_key (từ key_pool GEMINI_API_KEY_1..3) với tự động fallback model."""
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        candidates = [settings.GEMINI_EMBEDDING_MODEL]
        for fallback_model in ("models/gemini-embedding-001", "models/text-embedding-004"):
            if fallback_model not in candidates:
                candidates.append(fallback_model)

        last_exc: Exception | None = None
        for model_id in candidates:
            try:
                embedder = GoogleGenerativeAIEmbeddings(
                    model=model_id,
                    google_api_key=self.api_key,
                )
                return await embedder.aembed_query(text, output_dimensionality=settings.EMBEDDING_DIM)
            except TypeError:
                embedder = GoogleGenerativeAIEmbeddings(
                    model=model_id,
                    google_api_key=self.api_key,
                )
                return await embedder.aembed_query(text)
            except Exception as exc:
                last_exc = exc
                if "not found" in str(exc).lower() or "404" in str(exc):
                    logger.warning("Gemini embedding model %s không tồn tại, thử model dự phòng...", model_id)
                    continue
                raise
        raise last_exc  # type: ignore[misc]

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