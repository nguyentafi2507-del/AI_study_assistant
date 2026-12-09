import json
import re
import logging
from typing import AsyncIterator, List, Dict, Any

from openai import AsyncOpenAI

from app.config import settings
from app.ai.base_provider import BaseLLMProvider

logger = logging.getLogger(__name__)


class OpenAIProvider(BaseLLMProvider):
    """Implement BaseLLMProvider cho OpenAI GPT (via openai Python SDK)."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model_name: str | None = None,
        provider_label: str = "OPENAI",
    ):
        from app.ai.key_pool import get_api_key

        resolved_key = api_key or get_api_key(provider_label.lower())
        if not resolved_key:
            raise ValueError(
                f"{provider_label}_API_KEY chưa được cấu hình trong .env "
                f"(hỗ trợ {provider_label}_API_KEY_1..3)."
            )
        self.client = AsyncOpenAI(api_key=resolved_key, base_url=base_url)
        self.api_key = resolved_key
        self.provider_name = provider_label.lower()
        self.llm_model = model_name or settings.OPENAI_MODEL
        self.embedding_model = settings.OPENAI_EMBEDDING_MODEL
        self.last_meta: Dict[str, Any] = {}

    async def generate(self, prompt: str, system_prompt: str = None, **kwargs) -> str:
        from app.ai.model_capabilities import (
            LLMCallMeta,
            build_model_unavailable_error,
            is_model_unavailable_error,
            is_truncated_finish_reason,
            key_index_label,
            log_llm_call_meta,
        )

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        create_kwargs: Dict[str, Any] = {
            "model": self.llm_model,
            "messages": messages,
            "temperature": kwargs.get("temperature", 0.7),
        }
        if kwargs.get("max_tokens"):
            create_kwargs["max_tokens"] = int(kwargs["max_tokens"])

        try:
            response = await self.client.chat.completions.create(**create_kwargs)
        except Exception as exc:
            if is_model_unavailable_error(exc):
                raise build_model_unavailable_error(self.provider_name, self.llm_model, exc) from exc
            raise
        choice = response.choices[0]
        usage = getattr(response, "usage", None)
        fr = getattr(choice, "finish_reason", None)
        meta = LLMCallMeta(
            provider=self.provider_name,
            requested_model=self.llm_model,
            actual_model=getattr(response, "model", None),
            finish_reason=fr,
            input_tokens=getattr(usage, "prompt_tokens", None) if usage else None,
            output_tokens=getattr(usage, "completion_tokens", None) if usage else None,
            key_index=key_index_label(self.provider_name, self.api_key),
            truncated=is_truncated_finish_reason(fr),
        )
        self.last_meta = log_llm_call_meta(meta)
        return choice.message.content or ""

    async def stream(self, prompt: str, system_prompt: str = None, **kwargs) -> AsyncIterator[str]:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        response = await self.client.chat.completions.create(
            model=self.llm_model,
            messages=messages,
            temperature=kwargs.get("temperature", 0.7),
            stream=True,
        )
        async for chunk in response:
            if not chunk.choices:
                continue
            text = chunk.choices[0].delta.content
            if text:
                yield text

    async def embed(self, text: str) -> List[float]:
        response = await self.client.embeddings.create(
            model=self.embedding_model,
            input=text,
        )
        return response.data[0].embedding

    async def generate_structured(
        self, prompt: str, schema: Dict[str, Any], system_prompt: str = None, **kwargs
    ) -> Dict[str, Any]:
        schema_instruction = (
            "\n\nYÊU CẦU QUAN TRỌNG: Chỉ trả về duy nhất 1 chuỗi JSON hợp lệ. "
            "Không kèm lời dẫn hay giải thích. Schema cần tuân thủ:\n"
            f"{json.dumps(schema, ensure_ascii=False)}"
        )
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt + schema_instruction})

        response = await self.client.chat.completions.create(
            model=self.llm_model,
            messages=messages,
            response_format={"type": "json_object"},  # GPT-4o / GPT-3.5-turbo-1106+
            temperature=kwargs.get("temperature", 0.3),
        )
        content = response.choices[0].message.content

        try:
            return json.loads(content)
        except json.JSONDecodeError:
            match = re.search(r"(\{.*\})", content, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group(1))
                except json.JSONDecodeError:
                    pass
            raise ValueError(f"OpenAI trả về JSON không hợp lệ: {content}")