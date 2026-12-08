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
        self.llm_model = model_name or settings.OPENAI_MODEL
        self.embedding_model = settings.OPENAI_EMBEDDING_MODEL

    async def generate(self, prompt: str, system_prompt: str = None, **kwargs) -> str:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        response = await self.client.chat.completions.create(
            model=self.llm_model,
            messages=messages,
            temperature=kwargs.get("temperature", 0.7),
        )
        return response.choices[0].message.content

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