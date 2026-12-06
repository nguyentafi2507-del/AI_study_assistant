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

    def __init__(self):
        if not settings.GEMINI_API_KEY:
            raise ValueError(
                "GEMINI_API_KEY chưa được cấu hình trong .env. "
                "Hãy đặt LLM_PROVIDER=gemini và cung cấp GEMINI_API_KEY."
            )
        self.model_name = getattr(settings, "GEMINI_MODEL", "gemini-1.5-flash")
        self.client = ChatGoogleGenerativeAI(
            model=self.model_name,
            google_api_key=settings.GEMINI_API_KEY,
            temperature=0.7,
        )

    async def generate(self, prompt: str, system_prompt: str = None, **kwargs) -> str:
        messages = []
        if system_prompt:
            messages.append(SystemMessage(content=system_prompt))
        messages.append(HumanMessage(content=prompt))

        response = await self.client.ainvoke(messages)
        return response.content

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
        """Gemini embedding — dùng text-embedding-004."""
        from langchain_google_genai import GoogleGenerativeAIEmbeddings
        embedder = GoogleGenerativeAIEmbeddings(
            model=settings.GEMINI_EMBEDDING_MODEL,
            google_api_key=settings.GEMINI_API_KEY,
        )
        return await embedder.aembed_query(text)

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