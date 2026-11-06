from app.ai.base_provider import BaseLLMProvider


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