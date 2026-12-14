"""Quản lý danh mục Model AI & xoay vòng tối đa 3 API key theo từng mô hình (round-robin + cooldown khi chạm limit).

Hỗ trợ cả 2 cách khai báo trong `.env`:
- Từng key riêng: `GEMINI_API_KEY_1`, `GEMINI_API_KEY_2`, `GEMINI_API_KEY_3` (và tương thích ngược `GEMINI_API_KEY`)
- Hoặc danh sách ngăn bởi dấu phẩy: `GEMINI_API_KEYS=key1,key2,key3`

Khi 1 key chạm rate limit (429 / quota): tự đánh dấu cooldown và chuyển sang key tiếp theo.
Khi CẢ 3 key của một mô hình đều chạm limit: ném `AllKeysRateLimitedError` kèm thông báo rõ
cần đợi khoảng bao lâu nữa mới dùng lại được mô hình đó.

TUYỆT ĐỐI không bao giờ lộ chuỗi API key ra API response hay log.
"""

from __future__ import annotations

import itertools
import math
import re
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from app.config import settings

_LOCK = threading.Lock()
_COUNTERS: Dict[Tuple[str, str], itertools.count] = {}
_COOLDOWN_UNTIL: Dict[Tuple[str, str, str], float] = {}

DEFAULT_COOLDOWN_SECONDS = 60.0

_RETRY_IN_RE = re.compile(
    r"(?:retry(?:\s+again)?\s+in\s+|try\s+again\s+in\s+|retryDelay[\"':\s]+)(\d+(?:\.\d+)?)\s*(ms|s|sec|seconds|m|min|minutes)?",
    re.IGNORECASE,
)

PROVIDER_BASE_URLS: Dict[str, str] = {
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "deepseek": "https://api.deepseek.com/v1",
}

PROVIDER_KEY_URLS: Dict[str, str] = {
    "gemini": "https://aistudio.google.com/apikey",
    "groq": "https://console.groq.com/keys",
    "openrouter": "https://openrouter.ai/keys",
    "openai": "https://platform.openai.com/api-keys",
    "deepseek": "https://platform.deepseek.com/api_keys",
    "ollama": "https://ollama.com/download",
}

MODEL_CATALOG: List[Dict[str, str]] = [
    # Ollama Local (không cần key)
    {"provider": "ollama", "model": "qwen3:8b", "label": "Ollama · Qwen3 8B (Local)", "tier": "local"},
    {"provider": "ollama", "model": "llama3", "label": "Ollama · Llama 3 (Local)", "tier": "local"},
    # Google Gemini (3 keys)
    {"provider": "gemini", "model": "gemini-2.5-flash", "label": "Gemini 2.5 Flash (Nhanh · Miễn phí)", "tier": "free"},
    {"provider": "gemini", "model": "gemini-2.5-pro", "label": "Gemini 2.5 Pro (Suy luận mạnh)", "tier": "pro"},
    {"provider": "gemini", "model": "gemini-2.0-flash", "label": "Gemini 2.0 Flash (Ổn định)", "tier": "free"},
    # Groq (3 keys — các model đang hoạt động thực tế trên Groq)
    {"provider": "groq", "model": "openai/gpt-oss-120b", "label": "Groq · GPT-OSS 120B (Mạnh · Miễn phí)", "tier": "free"},
    {"provider": "groq", "model": "qwen/qwen3.8-27b", "label": "Groq · Qwen 3.8 27B (Nhanh · Miễn phí)", "tier": "free"},
    {"provider": "groq", "model": "openai/gpt-oss-20b", "label": "Groq · GPT-OSS 20B (Siêu tốc · Miễn phí)", "tier": "free"},
    # OpenRouter (3 keys)
    {"provider": "openrouter", "model": "deepseek/deepseek-chat-v3-0324:free", "label": "OpenRouter · DeepSeek V3 (Free)", "tier": "free"},
    {"provider": "openrouter", "model": "meta-llama/llama-3.3-70b-instruct:free", "label": "OpenRouter · Llama 3.3 70B (Free)", "tier": "free"},
    {"provider": "openrouter", "model": "google/gemini-2.5-flash", "label": "OpenRouter · Gemini 2.5 Flash", "tier": "pro"},
    {"provider": "openrouter", "model": "anthropic/claude-3.5-sonnet", "label": "OpenRouter · Claude 3.5 Sonnet", "tier": "pro"},
    # OpenAI (3 keys)
    {"provider": "openai", "model": "gpt-4o-mini", "label": "OpenAI · GPT-4o Mini (Tiết kiệm)", "tier": "pro"},
    {"provider": "openai", "model": "gpt-4o", "label": "OpenAI · GPT-4o (Mạnh)", "tier": "pro"},
    # DeepSeek (3 keys)
    {"provider": "deepseek", "model": "deepseek-chat", "label": "DeepSeek V3 Chat", "tier": "pro"},
    {"provider": "deepseek", "model": "deepseek-reasoner", "label": "DeepSeek R1 Reasoner", "tier": "pro"},
]


def format_wait_time_vi(seconds: int) -> str:
    """Định dạng thời gian chờ thân thiện bằng tiếng Việt."""
    sec = max(1, int(seconds))
    if sec < 60:
        return f"{sec} giây"
    mins, rem_s = divmod(sec, 60)
    if mins < 60:
        return f"{mins} phút {rem_s} giây" if rem_s else f"{mins} phút"
    hrs, rem_m = divmod(mins, 60)
    return f"{hrs} giờ {rem_m} phút" if rem_m else f"{hrs} giờ"


class AllKeysRateLimitedError(RuntimeError):
    """Ném ra khi TOÀN BỘ API key (cả 3 key) của một mô hình đều đang chạm giới hạn."""

    def __init__(self, provider: str, model: str, wait_seconds: int, key_count: int):
        self.provider = provider
        self.model = model
        self.wait_seconds = max(1, int(wait_seconds))
        self.key_count = key_count
        self.message = (
            f"Mô hình {model} ({provider}) đã chạm giới hạn cả {key_count} API key. "
            f"Vui lòng đợi khoảng {format_wait_time_vi(self.wait_seconds)} nữa để dùng lại, "
            "hoặc chuyển sang mô hình khác."
        )
        super().__init__(self.message)


def is_rate_limit_error(exc: Exception) -> bool:
    """Nhận diện lỗi chạm rate limit / quota (HTTP 429, ResourceExhausted, RateLimitError...)."""
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if status == 429:
        return True
    name = type(exc).__name__.lower()
    if any(tok in name for tok in ("ratelimit", "resourceexhausted", "toomanyrequests")):
        return True
    msg = str(exc).lower()
    return any(
        tok in msg
        for tok in (
            "429",
            "rate limit",
            "rate_limit",
            "too many requests",
            "resource_exhausted",
            "resource exhausted",
            "quota exceeded",
            "requests per minute",
            "tokens per minute",
        )
    )


def extract_retry_after_seconds(exc: Exception, default_seconds: float = DEFAULT_COOLDOWN_SECONDS) -> float:
    """Trích thời gian chờ từ header/thông báo lỗi của provider; mặc định 60 giây."""
    resp = getattr(exc, "response", None)
    headers = getattr(resp, "headers", None) if resp is not None else None
    if headers:
        ra = headers.get("retry-after") or headers.get("Retry-After")
        if ra:
            try:
                return max(5.0, float(ra))
            except ValueError:
                pass

    m = _RETRY_IN_RE.search(str(exc))
    if m:
        val = float(m.group(1))
        unit = (m.group(2) or "s").lower()
        if unit == "ms":
            val = val / 1000.0
        elif unit in ("m", "min", "minutes"):
            val = val * 60.0
        return max(5.0, min(val, 86400.0))

    return default_seconds


def default_model_for_provider(provider: str) -> str:
    p = (provider or settings.LLM_PROVIDER or "ollama").lower().strip()
    return {
        "ollama": settings.OLLAMA_LLM_MODEL,
        "gemini": settings.GEMINI_MODEL,
        "openai": settings.OPENAI_MODEL,
        "groq": settings.GROQ_MODEL,
        "openrouter": settings.OPENROUTER_MODEL,
        "deepseek": settings.DEEPSEEK_MODEL,
    }.get(p, settings.OLLAMA_LLM_MODEL)


def get_provider_keys(provider: str) -> List[str]:
    """Thu thập toàn bộ API key hợp lệ (tối đa 3+ key, loại trùng & rỗng) của một provider từ settings."""
    p = (provider or "").lower().strip()
    prefix = p.upper()
    raw_list: List[str] = []

    single = getattr(settings, f"{prefix}_API_KEY", None)
    if single:
        raw_list.append(str(single))

    for idx in (1, 2, 3):
        val = getattr(settings, f"{prefix}_API_KEY_{idx}", None)
        if val:
            raw_list.append(str(val))

    csv_keys = getattr(settings, f"{prefix}_API_KEYS", None)
    if csv_keys:
        for part in str(csv_keys).split(","):
            if part.strip():
                raw_list.append(part.strip())

    seen: set[str] = set()
    keys: List[str] = []
    for k in raw_list:
        cleaned = k.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            keys.append(cleaned)
    return keys


def acquire_api_key(provider: str, model: Optional[str] = None) -> Optional[str]:
    """Chọn API key tiếp theo theo vòng tròn (round-robin) cho từng mô hình `(provider, model)`.

    - Bỏ qua các key đang trong thời gian cooldown.
    - Nếu TẤT CẢ các key đều đang chạm limit -> ném `AllKeysRateLimitedError` kèm thời gian cần đợi.
    """
    p = (provider or "").lower().strip()
    m = (model or "").strip() or default_model_for_provider(p)
    keys = get_provider_keys(p)
    if not keys:
        return None

    now = time.monotonic()
    with _LOCK:
        counter = _COUNTERS.setdefault((p, m), itertools.count())
        start_idx = next(counter) % len(keys)
        for offset in range(len(keys)):
            candidate = keys[(start_idx + offset) % len(keys)]
            if _COOLDOWN_UNTIL.get((p, m, candidate), 0.0) <= now:
                return candidate

        # Toàn bộ key của mô hình này đều đang trong cooldown -> tính thời gian ngắn nhất để có key hồi phục
        earliest_ready = min(_COOLDOWN_UNTIL.get((p, m, k), now + DEFAULT_COOLDOWN_SECONDS) for k in keys)
        wait_seconds = max(1, math.ceil(earliest_ready - now))
        raise AllKeysRateLimitedError(p, m, wait_seconds, len(keys))


def get_api_key(provider: str, model: Optional[str] = None) -> Optional[str]:
    """Alias tương thích ngược cho `acquire_api_key`."""
    return acquire_api_key(provider, model=model)


def mark_key_rate_limited(
    provider: str,
    api_key: str,
    cooldown_seconds: float = DEFAULT_COOLDOWN_SECONDS,
    model: Optional[str] = None,
) -> None:
    """Đánh dấu 1 key của mô hình `(provider, model)` đã chạm limit trong `cooldown_seconds` giây."""
    p = (provider or "").lower().strip()
    m = (model or "").strip() or default_model_for_provider(p)
    with _LOCK:
        _COOLDOWN_UNTIL[(p, m, api_key)] = time.monotonic() + max(5.0, float(cooldown_seconds))


def get_model_rate_limit_status(provider: str, model: str) -> Dict[str, Any]:
    """Kiểm tra trạng thái giới hạn hiện tại của một mô hình `(provider, model)`."""
    p = (provider or "").lower().strip()
    m = (model or "").strip() or default_model_for_provider(p)
    if p == "ollama":
        return {
            "available_key_count": 0,
            "rate_limited": False,
            "retry_after_seconds": 0,
            "rate_limit_message": None,
        }

    keys = get_provider_keys(p)
    if not keys:
        return {
            "available_key_count": 0,
            "rate_limited": False,
            "retry_after_seconds": 0,
            "rate_limit_message": None,
        }

    now = time.monotonic()
    with _LOCK:
        available = [k for k in keys if _COOLDOWN_UNTIL.get((p, m, k), 0.0) <= now]
        if available:
            return {
                "available_key_count": len(available),
                "rate_limited": False,
                "retry_after_seconds": 0,
                "rate_limit_message": None,
            }
        earliest_ready = min(_COOLDOWN_UNTIL.get((p, m, k), now + DEFAULT_COOLDOWN_SECONDS) for k in keys)
        wait_seconds = max(1, math.ceil(earliest_ready - now))
        return {
            "available_key_count": 0,
            "rate_limited": True,
            "retry_after_seconds": wait_seconds,
            "rate_limit_message": (
                f"Mô hình {m} ({p}) đã chạm giới hạn cả {len(keys)} key — "
                f"đợi khoảng {format_wait_time_vi(wait_seconds)} nữa để dùng lại."
            ),
        }


def reset_key_pool_state() -> None:
    """Dùng cho unit test."""
    with _LOCK:
        _COUNTERS.clear()
        _COOLDOWN_UNTIL.clear()


def list_available_models() -> Dict[str, Any]:
    """Trả về danh sách model hỗ trợ kèm trạng thái cấu hình key & trạng thái chạm limit (KHÔNG lộ key)."""
    default_provider = (settings.LLM_PROVIDER or "ollama").lower().strip()
    default_model = default_model_for_provider(default_provider)

    items: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()

    catalog = list(MODEL_CATALOG)
    if default_provider == "ollama" and not any(
        c["provider"] == "ollama" and c["model"] == default_model for c in catalog
    ):
        catalog.insert(
            0,
            {
                "provider": "ollama",
                "model": default_model,
                "label": f"Ollama · {default_model} (Local)",
                "tier": "local",
            },
        )

    for entry in catalog:
        prov = entry["provider"]
        mod = entry["model"]
        mid = f"{prov}:{mod}"
        if mid in seen_ids:
            continue
        seen_ids.add(mid)
        keys = get_provider_keys(prov) if prov != "ollama" else []
        configured = (not getattr(settings, "DISABLE_LOCAL_MODELS", False)) if prov == "ollama" else len(keys) > 0
        rl = get_model_rate_limit_status(prov, mod)
        items.append(
            {
                "id": mid,
                "provider": prov,
                "model": mod,
                "label": entry["label"],
                "tier": entry["tier"],
                "configured": configured,
                "key_count": len(keys),
                "available_key_count": rl["available_key_count"],
                "rate_limited": rl["rate_limited"],
                "retry_after_seconds": rl["retry_after_seconds"],
                "rate_limit_message": rl["rate_limit_message"],
                "key_url": PROVIDER_KEY_URLS.get(prov, ""),
                "is_default": (prov == default_provider and mod == default_model),
            }
        )

    return {
        "default_provider": default_provider,
        "default_model": default_model,
        "models": items,
    }
