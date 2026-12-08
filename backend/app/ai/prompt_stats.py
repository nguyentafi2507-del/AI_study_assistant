"""Ghi nhận thống kê token prompt & kiểm tra vượt `num_ctx` (Bước 2).

Nguyên tắc bảo mật & an toàn:
- TUYỆT ĐỐI không ghi nội dung tài liệu hay văn bản prompt vào log (chỉ log số token, num_ctx, số chunk, trạng thái cắt).
- Mặc định TẮT (`RAG_LOG_PROMPT_STATS=False`, `OLLAMA_NUM_CTX=None`, `RAG_WARN_PROMPT_TRUNCATION=False`).
- Mọi ngoại lệ đều bắt an toàn và trả `None`, không bao giờ làm hỏng lượt chat.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from app.config import settings

logger = logging.getLogger("app.prompt_stats")

OLLAMA_DEFAULT_RUNTIME_NUM_CTX = 4096

_PROVIDER_DEFAULT_CTX: Dict[str, int] = {
    "ollama": OLLAMA_DEFAULT_RUNTIME_NUM_CTX,
    "gemini": 1_000_000,
    "openai": 128_000,
    "groq": 128_000,
    "openrouter": 128_000,
    "deepseek": 64_000,
}


def estimate_prompt_tokens(text: str) -> int:
    """Ước lượng số token prompt (dùng tiktoken nếu có, ngược lại chia 3.2 ký tự/token cho tiếng Việt)."""
    if not text:
        return 0
    try:
        import tiktoken  # type: ignore

        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text))
    except Exception:
        return max(1, int(round(len(text) / 3.2)))


def get_effective_num_ctx(provider_name: Optional[str] = None) -> int:
    """Trả về `num_ctx` đang hiệu lực cho provider (ưu tiên `OLLAMA_NUM_CTX` khi dùng Ollama)."""
    prov = (provider_name or settings.LLM_PROVIDER or "ollama").lower().strip()
    if prov == "ollama":
        if settings.OLLAMA_NUM_CTX and int(settings.OLLAMA_NUM_CTX) > 0:
            return int(settings.OLLAMA_NUM_CTX)
        return OLLAMA_DEFAULT_RUNTIME_NUM_CTX
    return _PROVIDER_DEFAULT_CTX.get(prov, 32_768)


def safe_inspect_prompt_stats(
    prompt_text: str,
    chunk_count: int,
    provider_name: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Đo token prompt so với `num_ctx` hiệu lực; chỉ ghi log thống kê (KHÔNG ghi nội dung)."""
    try:
        prompt_tokens = estimate_prompt_tokens(prompt_text)
        eff_ctx = get_effective_num_ctx(provider_name)
        truncated = prompt_tokens > eff_ctx
        stats = {
            "prompt_tokens": prompt_tokens,
            "effective_num_ctx": eff_ctx,
            "chunk_count": int(chunk_count),
            "truncated": truncated,
        }
        if settings.RAG_LOG_PROMPT_STATS:
            logger.info(
                "RAG prompt stats: prompt_tokens=%d effective_num_ctx=%d chunk_count=%d truncated=%s",
                prompt_tokens,
                eff_ctx,
                chunk_count,
                truncated,
            )
        if truncated:
            logger.warning(
                "RAG prompt vượt num_ctx hiệu lực: prompt_tokens=%d > effective_num_ctx=%d (chunk_count=%d)",
                prompt_tokens,
                eff_ctx,
                chunk_count,
            )
        return stats
    except Exception:
        logger.debug("Bỏ qua lỗi khi đo prompt stats", exc_info=True)
        return None
