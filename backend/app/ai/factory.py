from typing import Optional

from langchain_core.language_models.chat_models import BaseChatModel

from app.ai.base_provider import BaseLLMProvider
from app.ai.key_pool import PROVIDER_BASE_URLS, default_model_for_provider, get_api_key
from app.config import settings


def build_provider(name: str, model_name: Optional[str] = None, api_key: Optional[str] = None) -> BaseLLMProvider:
    """Tạo provider theo tên: ollama | gemini | openai | groq | openrouter | deepseek."""
    p = (name or settings.LLM_PROVIDER or "ollama").lower().strip()
    chosen_model = (model_name or "").strip() or default_model_for_provider(p)

    if p == "gemini":
        from app.ai.gemini_provider import GeminiProvider

        return GeminiProvider(api_key=api_key or get_api_key("gemini", model=chosen_model), model_name=chosen_model)

    if p in ("openai", "groq", "openrouter", "deepseek"):
        from app.ai.openai_provider import OpenAIProvider

        return OpenAIProvider(
            api_key=api_key or get_api_key(p, model=chosen_model),
            base_url=PROVIDER_BASE_URLS.get(p),
            model_name=chosen_model,
            provider_label=p.upper(),
        )

    from app.ai.ollama_provider import OllamaProvider

    return OllamaProvider(model_name=chosen_model)


def build_chat_model(
    name: Optional[str] = None,
    temperature: float = 0.4,
    model_name: Optional[str] = None,
    api_key: Optional[str] = None,
    max_output_tokens: Optional[int] = None,
    thinking_level: Optional[str] = None,
) -> BaseChatModel:
    """Tạo LangChain BaseChatModel hỗ trợ tool calling cho LangGraph Agent.

    Hỗ trợ đồng bộ 6 provider: gemini | groq | openrouter | openai | deepseek | ollama
    với xoay vòng round-robin tối đa 3 API key theo từng mô hình và bảng năng lực model (A5/A6).
    """
    import logging
    from app.ai.model_capabilities import get_model_capability

    _log = logging.getLogger(__name__)
    provider_name = (name or settings.LLM_PROVIDER or "ollama").lower().strip()
    chosen_model = (model_name or "").strip() or default_model_for_provider(provider_name)
    cap = get_model_capability(provider_name, chosen_model)

    if provider_name == "gemini":
        resolved_key = api_key or get_api_key("gemini", model=chosen_model)
        if not resolved_key:
            raise ValueError(
                "Chưa có GEMINI_API_KEY trong .env (hỗ trợ GEMINI_API_KEY_1..3). "
                "Lấy key tại https://aistudio.google.com/apikey"
            )
        from langchain_google_genai import ChatGoogleGenerativeAI

        gem_kwargs: dict = {
            "model": chosen_model,
            "google_api_key": resolved_key,
        }
        if cap.accepts_temperature:
            gem_kwargs["temperature"] = temperature
        else:
            _log.info("Skipping unsupported temperature param for %s:%s", provider_name, chosen_model)
        if max_output_tokens is not None:
            gem_kwargs["max_output_tokens"] = min(int(max_output_tokens), cap.output_token_limit)
        if thinking_level:
            if cap.thinking_mode == "thinking_level":
                gem_kwargs["thinking_level"] = thinking_level
            elif cap.thinking_mode == "thinking_budget":
                budget_map = {"minimal": 0, "low": 512, "medium": 2048, "high": 8192}
                gem_kwargs["thinking_budget"] = budget_map.get(thinking_level.lower(), 1024)
        return ChatGoogleGenerativeAI(**gem_kwargs)

    if provider_name in ("openai", "groq", "openrouter", "deepseek"):
        resolved_key = api_key or get_api_key(provider_name, model=chosen_model)
        if not resolved_key:
            raise ValueError(
                f"Chưa có {provider_name.upper()}_API_KEY trong .env "
                f"(hỗ trợ {provider_name.upper()}_API_KEY_1..3)."
            )
        from langchain_openai import ChatOpenAI

        kwargs: dict = {
            "model": chosen_model,
            "api_key": resolved_key,
            "streaming": True,
        }
        if cap.accepts_temperature:
            kwargs["temperature"] = temperature
        else:
            _log.info("Skipping unsupported temperature param for %s:%s", provider_name, chosen_model)
        if max_output_tokens is not None:
            kwargs["max_tokens"] = min(int(max_output_tokens), cap.output_token_limit)
        base_url = PROVIDER_BASE_URLS.get(provider_name)
        if base_url:
            kwargs["base_url"] = base_url
        return ChatOpenAI(**kwargs)

    from langchain_ollama import ChatOllama

    ollama_kwargs: dict = {
        "model": chosen_model,
        "base_url": settings.OLLAMA_BASE_URL,
        "temperature": temperature,
    }
    if "reasoning" in getattr(ChatOllama, "model_fields", {}) and any(
        tok in chosen_model.lower() for tok in ("qwen3", "deepseek-r1")
    ):
        ollama_kwargs["reasoning"] = False
    if settings.OLLAMA_NUM_CTX and int(settings.OLLAMA_NUM_CTX) > 0:
        ollama_kwargs["num_ctx"] = int(settings.OLLAMA_NUM_CTX)
    if max_output_tokens is not None:
        ollama_kwargs["num_predict"] = min(int(max_output_tokens), cap.output_token_limit)
    return ChatOllama(**ollama_kwargs)
