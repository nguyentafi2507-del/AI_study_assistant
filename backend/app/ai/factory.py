from langchain_core.language_models.chat_models import BaseChatModel

from app.ai.base_provider import BaseLLMProvider
from app.config import settings


def build_provider(name: str) -> BaseLLMProvider:
    """Tạo provider theo tên: ollama | gemini | openai (mặc định ollama)."""
    name = (name or "ollama").lower().strip()

    if name == "gemini":
        from app.ai.gemini_provider import GeminiProvider
        return GeminiProvider()
    if name == "openai":
        from app.ai.openai_provider import OpenAIProvider
        return OpenAIProvider()

    from app.ai.ollama_provider import OllamaProvider
    return OllamaProvider()


def build_chat_model(name: str | None = None, temperature: float = 0.4) -> BaseChatModel:
    """Tạo LangChain BaseChatModel hỗ trợ tool calling cho LangGraph Agent.

    Hỗ trợ đồng bộ cả 3 provider của hệ thống: gemini | openai | ollama.
    """
    provider_name = (name or settings.LLM_PROVIDER or "ollama").lower().strip()

    if provider_name == "gemini":
        if not settings.GEMINI_API_KEY:
            raise ValueError(
                "GEMINI_API_KEY chưa được cấu hình trong .env. "
                "Hãy đặt LLM_PROVIDER=gemini và cung cấp GEMINI_API_KEY."
            )
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=settings.GEMINI_MODEL,
            google_api_key=settings.GEMINI_API_KEY,
            temperature=temperature,
        )

    if provider_name == "openai":
        if not settings.OPENAI_API_KEY:
            raise ValueError(
                "OPENAI_API_KEY chưa được cấu hình trong .env. "
                "Hãy đặt LLM_PROVIDER=openai và cung cấp OPENAI_API_KEY."
            )
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=settings.OPENAI_MODEL,
            api_key=settings.OPENAI_API_KEY,
            temperature=temperature,
            streaming=True,
        )

    from langchain_ollama import ChatOllama

    return ChatOllama(
        model=settings.OLLAMA_LLM_MODEL,
        base_url=settings.OLLAMA_BASE_URL,
        temperature=temperature,
    )
