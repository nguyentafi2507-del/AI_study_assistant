"""Ghi nhận thống kê token prompt (ưu tiên số thật `prompt_eval_count` từ Ollama) & kiểm tra vượt `num_ctx`.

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
_STARTUP_WARNED = False

_PROVIDER_DEFAULT_CTX: Dict[str, int] = {
    "ollama": OLLAMA_DEFAULT_RUNTIME_NUM_CTX,
    "gemini": 1_000_000,
    "openai": 128_000,
    "groq": 128_000,
    "openrouter": 128_000,
    "deepseek": 64_000,
}


def estimate_prompt_tokens(text: str) -> int:
    """Ước lượng số token prompt (chỉ dùng làm fallback khi provider không trả `prompt_eval_count`)."""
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
    prompt_eval_count: Optional[int] = None,
    eval_count: Optional[int] = None,
) -> Optional[Dict[str, Any]]:
    """Đo token prompt so với `num_ctx` hiệu lực; ưu tiên số thật `prompt_eval_count` từ Ollama.

    Chỉ ghi log thống kê số học (TUYỆT ĐỐI KHÔNG ghi nội dung tài liệu).
    """
    try:
        eff_ctx = get_effective_num_ctx(provider_name)
        est_tokens = estimate_prompt_tokens(prompt_text)

        if isinstance(prompt_eval_count, int) and prompt_eval_count > 0:
            prompt_tokens = prompt_eval_count
            token_source = "ollama_prompt_eval_count"
            # Ollama kẹp prompt_eval_count tại đúng num_ctx (hoặc rất sát num_ctx) khi cắt prompt
            truncated = (prompt_eval_count >= eff_ctx - 8) or (est_tokens > eff_ctx and prompt_eval_count >= eff_ctx - 32)
        else:
            prompt_tokens = est_tokens
            token_source = "estimate_fallback"
            truncated = est_tokens > eff_ctx

        stats: Dict[str, Any] = {
            "prompt_tokens": prompt_tokens,
            "prompt_eval_count": prompt_eval_count,
            "eval_count": eval_count,
            "estimated_tokens": est_tokens,
            "token_source": token_source,
            "effective_num_ctx": eff_ctx,
            "chunk_count": int(chunk_count),
            "truncated": bool(truncated),
        }
        if settings.RAG_LOG_PROMPT_STATS:
            logger.info(
                "RAG prompt stats: prompt_tokens=%d source=%s effective_num_ctx=%d chunk_count=%d truncated=%s eval_count=%s",
                prompt_tokens,
                token_source,
                eff_ctx,
                chunk_count,
                truncated,
                eval_count,
            )
        if truncated:
            logger.warning(
                "RAG prompt chạm/vượt num_ctx hiệu lực: prompt_tokens=%d (%s) vs effective_num_ctx=%d (chunk_count=%d)",
                prompt_tokens,
                token_source,
                eff_ctx,
                chunk_count,
            )
        return stats
    except Exception:
        logger.debug("Bỏ qua lỗi khi đo prompt stats", exc_info=True)
        return None


def reset_startup_warning_state() -> None:
    """Dùng cho unit test kiểm tra cảnh báo khởi động chỉ log một lần."""
    global _STARTUP_WARNED
    _STARTUP_WARNED = False


def warn_ollama_default_num_ctx_once(measured_num_ctx: Optional[int] = None) -> bool:
    """Ghi cảnh báo MỘT LẦN lúc khởi động khi dùng Ollama mà chưa đặt `OLLAMA_NUM_CTX`."""
    global _STARTUP_WARNED
    if _STARTUP_WARNED:
        return False
    prov = (settings.LLM_PROVIDER or "").lower().strip()
    if prov != "ollama":
        return False
    if settings.OLLAMA_NUM_CTX and int(settings.OLLAMA_NUM_CTX) > 0:
        return False

    ctx_val = measured_num_ctx
    if ctx_val is None:
        try:
            import httpx

            resp = httpx.get(f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/ps", timeout=1.5)
            if resp.status_code == 200:
                for m in resp.json().get("models") or []:
                    if isinstance(m.get("context_length"), int) and m["context_length"] > 0:
                        ctx_val = int(m["context_length"])
                        break
        except Exception:
            pass
    eff_label = f"{ctx_val}" if ctx_val else f"{OLLAMA_DEFAULT_RUNTIME_NUM_CTX} (mặc định Ollama)"
    _STARTUP_WARNED = True
    logger.warning(
        "LLM_PROVIDER=ollama nhưng chưa đặt OLLAMA_NUM_CTX: Ollama có thể dùng num_ctx=%s "
        "khiến prompt RAG dài bị cắt ngầm. Khuyến nghị đặt OLLAMA_NUM_CTX=8192 trong .env.",
        eff_label,
    )
    return True
