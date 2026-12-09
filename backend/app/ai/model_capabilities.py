"""Bảng năng lực model (A6), ghi nhận meta mỗi lượt gọi (A1), lỗi model không khả dụng (A2),
danh sách model động có cache TTL (A3) và chọn model dự phòng cùng nhà cung cấp (A4).

Nguyên tắc an toàn:
- TUYỆT ĐỐI không ghi API key hay nội dung tài liệu/prompt vào log.
- Khi xoay vòng key chỉ ghi chỉ số key (ví dụ "1/3"), không ghi giá trị key.
- Mọi tính năng mới mặc định TẮT; sửa lỗi (A1 meta log, A2 lỗi thân thiện) bật mặc định.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# ───────────────────────── A6: Bảng năng lực theo model ─────────────────────────


@dataclass
class ModelCapability:
    provider: str
    model: str
    supports_tools: bool = True
    thinking_mode: str = "none"  # "none" | "thinking_budget" | "thinking_level"
    accepts_temperature: bool = True
    input_token_limit: int = 8192
    output_token_limit: int = 4096
    supports_file_input: bool = False
    supports_vision: bool = False
    source: str = "conservative_default"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


_CAP_LOCK = threading.Lock()
_LIVE_CAPABILITIES: Dict[Tuple[str, str], ModelCapability] = {}

# Nhãn thân thiện tùy chọn cho model đã biết (có thể mở rộng bằng cấu hình; không dùng để quyết định logic)
MODEL_DISPLAY_LABELS: Dict[str, Tuple[str, str]] = {
    "gemini-3.8-flash": ("Gemini 3.8 Flash (Mạnh · Mới nhất)", "free"),
    "gemini-3.7-flash": ("Gemini 3.7 Flash (Cân bằng)", "free"),
    "gemini-3.6-flash": ("Gemini 3.6 Flash (Nhanh)", "free"),
    "gemini-3.5-flash": ("Gemini 3.5 Flash (Nhanh · Miễn phí)", "free"),
    "gemini-3.5-flash-lite": ("Gemini 3.5 Flash Lite (Siêu nhẹ)", "free"),
    "gemini-3.1-pro-preview": ("Gemini 3.1 Pro Preview (Suy luận mạnh)", "pro"),
    "gemini-3.1-flash-lite": ("Gemini 3.1 Flash Lite (Nhẹ)", "free"),
    "gemini-2.5-flash": ("Gemini 2.5 Flash (Tự chuyển bản Lite)", "free"),
    "openai/gpt-oss-120b": ("Groq · GPT-OSS 120B (Mạnh · Miễn phí)", "free"),
    "qwen/qwen3.8-27b": ("Groq · Qwen 3.8 27B (Nhanh · Miễn phí)", "free"),
    "openai/gpt-oss-20b": ("Groq · GPT-OSS 20B (Siêu tốc · Miễn phí)", "free"),
    "qwen3:8b": ("Ollama · Qwen3 8B (Local)", "local"),
    "llama3": ("Ollama · Llama 3 (Local)", "local"),
}

# Mẫu lọc các model không dùng cho chat text (TTS, image, whisper, guard, embedding, transcribe)
_NON_CHAT_MODEL_RE = re.compile(
    r"(?:^|[-/_])(tts|image|whisper|guard|safeguard|embed|embedding|transcribe|orpheus|computer-use|deep-research|antigravity)(?:$|[-/_])",
    re.IGNORECASE,
)


def _infer_family_capability(provider: str, model: str) -> ModelCapability:
    p = (provider or "").lower().strip()
    m = (model or "").strip()
    ml = m.lower()

    if p == "gemini":
        # Họ Gemini 3.x dùng thinking_level; bản *-lite bỏ tham số sampling (đã xác nhận qua smoke test)
        if ml.startswith("gemini-3"):
            return ModelCapability(
                provider=p,
                model=m,
                supports_tools=True,
                thinking_mode="thinking_level",
                accepts_temperature="lite" not in ml,
                input_token_limit=1048576,
                output_token_limit=65536,
                supports_file_input=True,
                supports_vision=True,
                source="family_rule",
            )
        if ml.startswith("gemini-2.5"):
            return ModelCapability(
                provider=p,
                model=m,
                supports_tools=True,
                thinking_mode="thinking_budget",
                accepts_temperature=True,
                input_token_limit=1048576,
                output_token_limit=65536,
                supports_file_input=True,
                supports_vision=True,
                source="family_rule",
            )
        return ModelCapability(
            provider=p,
            model=m,
            supports_tools=True,
            thinking_mode="none",
            accepts_temperature=True,
            input_token_limit=32768,
            output_token_limit=8192,
            supports_file_input=True,
            supports_vision=True,
            source="conservative_default",
        )

    if p == "groq":
        return ModelCapability(
            provider=p,
            model=m,
            supports_tools=True,
            thinking_mode="none",
            accepts_temperature=True,
            input_token_limit=131072,
            output_token_limit=16384 if "qwen" in ml else 32768,
            supports_file_input=False,
            supports_vision=("vision" in ml or "maverick" in ml or "scout" in ml),
            source="family_rule",
        )

    if p in ("openai", "openrouter"):
        has_vision = any(tok in ml for tok in ("gpt-4o", "gpt-4.1", "gpt-5", "claude-3", "claude-4", "gemini", "vision", "vl"))
        return ModelCapability(
            provider=p,
            model=m,
            supports_tools=True,
            thinking_mode="none",
            accepts_temperature=not ml.startswith(("o1", "o3", "o4")),
            input_token_limit=128000,
            output_token_limit=16384,
            supports_file_input=False,
            supports_vision=has_vision,
            source="family_rule",
        )

    if p == "deepseek":
        return ModelCapability(
            provider=p,
            model=m,
            supports_tools="reasoner" not in ml,
            thinking_mode="none",
            accepts_temperature="reasoner" not in ml,
            input_token_limit=65536,
            output_token_limit=8192,
            supports_file_input=False,
            supports_vision=False,
            source="family_rule",
        )

    if p == "ollama":
        ctx = int(settings.OLLAMA_NUM_CTX) if settings.OLLAMA_NUM_CTX else 4096
        has_vision = any(tok in ml for tok in ("llava", "vision", "vl", "minicpm-v", "gemma3", "moondream"))
        return ModelCapability(
            provider=p,
            model=m,
            supports_tools=True,
            thinking_mode="none",
            accepts_temperature=True,
            input_token_limit=ctx,
            output_token_limit=4096,
            supports_file_input=False,
            supports_vision=has_vision,
            source="family_rule",
        )

    return ModelCapability(provider=p, model=m)


def register_live_capability(cap: ModelCapability) -> None:
    with _CAP_LOCK:
        _LIVE_CAPABILITIES[(cap.provider.lower(), cap.model)] = cap


def mark_model_capability(provider: str, model: str, **updates: Any) -> ModelCapability:
    """Cập nhật một phần năng lực (ví dụ supports_tools=False sau smoke test)."""
    cap = get_model_capability(provider, model)
    for k, v in updates.items():
        if hasattr(cap, k):
            setattr(cap, k, v)
    register_live_capability(cap)
    return cap


def get_model_capability(provider: str, model: str) -> ModelCapability:
    p = (provider or "").lower().strip()
    m = (model or "").strip()
    with _CAP_LOCK:
        cached = _LIVE_CAPABILITIES.get((p, m))
        if cached is not None:
            return ModelCapability(**asdict(cached))
    return _infer_family_capability(p, m)


# ───────────────────────── A2: Lỗi model không khả dụng ─────────────────────────


_UNAVAILABLE_PATTERNS = (
    "no longer available",
    "is not found for api version",
    "model not found",
    "models/",
    "deprecated",
    "has been retired",
    "does not exist",
    "decommissioned",
    "not_found",
)


def is_model_unavailable_error(exc: Exception) -> bool:
    """Nhận diện lỗi 404 / NOT_FOUND / no longer available / deprecated / decommissioned."""
    if isinstance(exc, ModelUnavailableError):
        return True
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    msg = str(exc).lower()
    if status == 404:
        return True
    if "404" in msg and ("not_found" in msg or "not found" in msg or "model" in msg):
        return True
    return any(
        tok in msg
        for tok in (
            "no longer available",
            "is not found for api version",
            "model not found",
            "model_not_found",
            "has been deprecated",
            "has been retired",
            "decommissioned",
        )
    )


class ModelUnavailableError(RuntimeError):
    """Lỗi có kiểu khi model không còn khả dụng / đã bị ngừng hỗ trợ."""

    def __init__(
        self,
        provider: str,
        model: str,
        suggested_models: Optional[List[str]] = None,
        technical_detail: str = "",
    ):
        self.provider = (provider or "").lower().strip()
        self.model = (model or "").strip()
        self.suggested_models = [s for s in (suggested_models or []) if s and s != self.model][:3]
        self.technical_detail = technical_detail[:300]
        if self.suggested_models:
            suggestion_text = f" Bạn có thể chọn model khác như: {', '.join(self.suggested_models)}."
        else:
            suggestion_text = " Vui lòng chọn một model khác trong danh sách."
        self.user_message = (
            f"Mô hình {self.model} ({self.provider}) hiện không còn khả dụng hoặc đã ngừng hỗ trợ."
            f"{suggestion_text}"
        )
        super().__init__(self.user_message)


def build_model_unavailable_error(provider: str, model: str, exc: Optional[Exception] = None) -> ModelUnavailableError:
    """Tạo ModelUnavailableError kèm gợi ý model khả dụng từ cache/catalog (không lộ lỗi thô)."""
    p = (provider or "").lower().strip()
    suggestions: List[str] = []
    # Ưu tiên lấy từ cache động nếu đã có
    cached = _DYNAMIC_CACHE.get("data")
    if isinstance(cached, dict):
        for item in cached.get("models", []):
            if item.get("provider") == p and item.get("model") != model and item.get("configured"):
                suggestions.append(item["model"])
    if not suggestions:
        from app.ai.key_pool import MODEL_CATALOG

        for item in MODEL_CATALOG:
            if item["provider"] == p and item["model"] != model:
                suggestions.append(item["model"])
    return ModelUnavailableError(
        provider=p,
        model=model,
        suggested_models=suggestions[:3],
        technical_detail=str(exc) if exc is not None else "",
    )


# ───────────────────────── A1: Ghi nhận meta mỗi lượt gọi ─────────────────────────


_SECRET_RE = re.compile(r"(AIza[0-9A-Za-z_\-]{20,}|sk-[0-9A-Za-z_\-]{16,}|gsk_[0-9A-Za-z_\-]{16,})")


@dataclass
class LLMCallMeta:
    provider: str
    requested_model: str
    actual_model: Optional[str] = None
    finish_reason: Optional[str] = None
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    thinking_tokens: Optional[int] = None
    has_thinking: bool = False
    retries: int = 0
    rate_limit_429_count: int = 0
    key_index: Optional[str] = None  # chỉ lưu dạng "1/3", TUYỆT ĐỐI không lưu giá trị key
    truncated: bool = False
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_safe_dict(self) -> Dict[str, Any]:
        data = {
            "provider": self.provider,
            "requested_model": self.requested_model,
            "actual_model": self.actual_model,
            "finish_reason": self.finish_reason,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "thinking_tokens": self.thinking_tokens,
            "has_thinking": self.has_thinking,
            "retries": self.retries,
            "rate_limit_429_count": self.rate_limit_429_count,
            "key_index": self.key_index,
            "truncated": self.truncated,
        }
        return data


def is_truncated_finish_reason(finish_reason: Optional[str]) -> bool:
    if not finish_reason:
        return False
    fr = str(finish_reason).strip().upper()
    return fr in ("MAX_TOKENS", "LENGTH", "MODEL_LENGTH", "FINISH_REASON_MAX_TOKENS")


def extract_langchain_call_meta(
    response: Any,
    *,
    provider: str,
    requested_model: str,
    key_index: Optional[str] = None,
    retries: int = 0,
    rate_limit_429_count: int = 0,
) -> LLMCallMeta:
    """Trích xuất meta an toàn (modelVersion, finish_reason, usage) từ AIMessage hoặc SDK response."""
    rm = getattr(response, "response_metadata", None) or {}
    um = getattr(response, "usage_metadata", None) or {}

    actual_model = (
        rm.get("model_name")
        or rm.get("modelVersion")
        or rm.get("model")
        or getattr(response, "model", None)
    )
    finish_reason = (
        rm.get("finish_reason")
        or rm.get("finishReason")
        or rm.get("done_reason")
    )

    input_tokens = um.get("input_tokens") if isinstance(um, dict) else None
    output_tokens = um.get("output_tokens") if isinstance(um, dict) else None
    thinking_tokens = None
    if isinstance(um, dict):
        out_details = um.get("output_token_details") or {}
        if isinstance(out_details, dict) and out_details.get("reasoning") is not None:
            thinking_tokens = int(out_details["reasoning"])
    # Fallback cho usageMetadata dạng Gemini raw
    raw_usage = rm.get("usage_metadata") or rm.get("usageMetadata") or rm.get("token_usage") or {}
    if isinstance(raw_usage, dict):
        if input_tokens is None:
            input_tokens = raw_usage.get("prompt_token_count") or raw_usage.get("promptTokenCount") or raw_usage.get("prompt_tokens")
        if output_tokens is None:
            output_tokens = raw_usage.get("candidates_token_count") or raw_usage.get("candidatesTokenCount") or raw_usage.get("completion_tokens")
        if thinking_tokens is None:
            thinking_tokens = raw_usage.get("thoughts_token_count") or raw_usage.get("thoughtsTokenCount")

    # Kiểm tra có phần tử thinking trong content blocks không
    has_thinking = bool(thinking_tokens and thinking_tokens > 0)
    content = getattr(response, "content", None)
    if not has_thinking and isinstance(content, list):
        has_thinking = any(isinstance(p, dict) and p.get("type") in ("thinking", "reasoning") for p in content)

    meta = LLMCallMeta(
        provider=(provider or "").lower().strip(),
        requested_model=requested_model,
        actual_model=str(actual_model) if actual_model else None,
        finish_reason=str(finish_reason) if finish_reason else None,
        input_tokens=int(input_tokens) if input_tokens is not None else None,
        output_tokens=int(output_tokens) if output_tokens is not None else None,
        thinking_tokens=int(thinking_tokens) if thinking_tokens is not None else None,
        has_thinking=has_thinking,
        retries=retries,
        rate_limit_429_count=rate_limit_429_count,
        key_index=key_index,
        truncated=is_truncated_finish_reason(finish_reason),
    )
    return meta


def log_llm_call_meta(meta: LLMCallMeta) -> Dict[str, Any]:
    """Ghi log meta mỗi lượt gọi LLM (bật mặc định). KHÔNG ghi key hay nội dung prompt."""
    payload = meta.to_safe_dict()
    safe_str = _SECRET_RE.sub("[REDACTED]", str(payload))
    logger.info("llm_call_meta %s", safe_str)
    return payload


def key_index_label(provider: str, api_key: Optional[str]) -> Optional[str]:
    """Trả về nhãn chỉ số key dạng '1/3' mà TUYỆT ĐỐI không lộ giá trị key."""
    if not api_key or (provider or "").lower().strip() == "ollama":
        return None
    from app.ai.key_pool import get_provider_keys

    keys = get_provider_keys(provider)
    if not keys:
        return None
    try:
        idx = keys.index(api_key) + 1
        return f"{idx}/{len(keys)}"
    except ValueError:
        return f"?/{len(keys)}"


# ───────────────────────── A3: Danh sách model động (TTL cache) ─────────────────────────


_DYNAMIC_CACHE_LOCK = threading.Lock()
_DYNAMIC_CACHE: Dict[str, Any] = {"expires_at": 0.0, "data": None}


def clear_dynamic_model_cache() -> None:
    with _DYNAMIC_CACHE_LOCK:
        _DYNAMIC_CACHE["expires_at"] = 0.0
        _DYNAMIC_CACHE["data"] = None


def _fetch_gemini_live_models(api_key: str, timeout: float = 8.0) -> List[Dict[str, Any]]:
    r = httpx.get(
        "https://generativelanguage.googleapis.com/v1beta/models",
        params={"key": api_key, "pageSize": 200},
        timeout=timeout,
    )
    r.raise_for_status()
    out: List[Dict[str, Any]] = []
    for m in r.json().get("models", []):
        methods = m.get("supportedGenerationMethods") or []
        if "generateContent" not in methods:
            continue
        name = (m.get("name") or "").replace("models/", "").strip()
        if not name or _NON_CHAT_MODEL_RE.search(name):
            continue
        cap = _infer_family_capability("gemini", name)
        if m.get("inputTokenLimit"):
            cap.input_token_limit = int(m["inputTokenLimit"])
        if m.get("outputTokenLimit"):
            cap.output_token_limit = int(m["outputTokenLimit"])
        cap.source = "list_models"
        register_live_capability(cap)

        label, tier = MODEL_DISPLAY_LABELS.get(name, (f"{m.get('displayName') or name} (Gemini)", "free"))
        out.append({"provider": "gemini", "model": name, "label": label, "tier": tier, "capabilities": cap.to_dict()})
    return out


def _fetch_groq_live_models(api_key: str, timeout: float = 8.0) -> List[Dict[str, Any]]:
    r = httpx.get(
        "https://api.groq.com/openai/v1/models",
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=timeout,
    )
    r.raise_for_status()
    out: List[Dict[str, Any]] = []
    for m in r.json().get("data", []):
        if m.get("active") is False:
            continue
        mid = (m.get("id") or "").strip()
        if not mid or _NON_CHAT_MODEL_RE.search(mid):
            continue
        cap = _infer_family_capability("groq", mid)
        if m.get("context_window"):
            cap.input_token_limit = int(m["context_window"])
        if m.get("max_completion_tokens"):
            cap.output_token_limit = int(m["max_completion_tokens"])
        cap.source = "list_models"
        register_live_capability(cap)

        label, tier = MODEL_DISPLAY_LABELS.get(mid, (f"Groq · {mid}", "free"))
        out.append({"provider": "groq", "model": mid, "label": label, "tier": tier, "capabilities": cap.to_dict()})
    return out


def _fetch_ollama_live_models(timeout: float = 4.0) -> List[Dict[str, Any]]:
    base = (settings.OLLAMA_BASE_URL or "http://localhost:11434").rstrip("/")
    r = httpx.get(f"{base}/api/tags", timeout=timeout)
    r.raise_for_status()
    out: List[Dict[str, Any]] = []
    for m in r.json().get("models", []):
        name = (m.get("name") or "").strip()
        if not name or _NON_CHAT_MODEL_RE.search(name):
            continue
        cap = _infer_family_capability("ollama", name)
        cap.source = "ollama_tags"
        register_live_capability(cap)
        label, tier = MODEL_DISPLAY_LABELS.get(name, (f"Ollama · {name} (Local)", "local"))
        out.append({"provider": "ollama", "model": name, "label": label, "tier": tier, "capabilities": cap.to_dict()})
    return out


def list_models_for_api(force_refresh: bool = False) -> Dict[str, Any]:
    """Trả danh sách model cho endpoint `/api/v1/llm/models` và `/api/v1/study/models`.

    - Khi `DYNAMIC_MODEL_LIST_ENABLED=False` (mặc định): giữ nguyên 100% hành vi tĩnh cũ (`list_available_models()`).
    - Khi `DYNAMIC_MODEL_LIST_ENABLED=True`: truy vấn ListModels / Groq / Ollama có cache TTL,
      ẩn model không còn khả dụng, fallback an toàn về danh sách tĩnh khi lỗi mạng/API.
    """
    from app.ai.key_pool import (
        PROVIDER_KEY_URLS,
        default_model_for_provider,
        get_model_rate_limit_status,
        get_provider_keys,
        list_available_models,
    )

    if not settings.DYNAMIC_MODEL_LIST_ENABLED:
        return list_available_models()

    now = time.monotonic()
    ttl = max(10, int(settings.DYNAMIC_MODEL_LIST_TTL_SECONDS or 300))
    with _DYNAMIC_CACHE_LOCK:
        if not force_refresh and _DYNAMIC_CACHE["data"] is not None and now < _DYNAMIC_CACHE["expires_at"]:
            return _DYNAMIC_CACHE["data"]

    dynamic_entries: List[Dict[str, Any]] = []
    fetched_providers: set[str] = set()

    # 1. Ollama local
    try:
        ollama_models = _fetch_ollama_live_models()
        if ollama_models:
            dynamic_entries.extend(ollama_models)
            fetched_providers.add("ollama")
    except Exception as exc:
        logger.debug("Dynamic model list: Ollama fetch failed (%s), fallback static.", type(exc).__name__)

    # 2. Gemini
    gemini_keys = get_provider_keys("gemini")
    if gemini_keys:
        try:
            g_models = _fetch_gemini_live_models(gemini_keys[0])
            if g_models:
                dynamic_entries.extend(g_models)
                fetched_providers.add("gemini")
        except Exception as exc:
            logger.warning("Dynamic model list: Gemini ListModels failed (%s), fallback static.", type(exc).__name__)

    # 3. Groq
    groq_keys = get_provider_keys("groq")
    if groq_keys:
        try:
            q_models = _fetch_groq_live_models(groq_keys[0])
            if q_models:
                dynamic_entries.extend(q_models)
                fetched_providers.add("groq")
        except Exception as exc:
            logger.warning("Dynamic model list: Groq /models failed (%s), fallback static.", type(exc).__name__)

    # Nếu không gọi được provider nào → fallback hoàn toàn về danh sách tĩnh cũ
    static_resp = list_available_models()
    if not dynamic_entries:
        return static_resp

    # Hợp nhất: provider đã lấy động dùng danh sách động; provider khác giữ từ danh sách tĩnh
    providers_info = static_resp["providers"]
    final_models: List[Dict[str, Any]] = []
    for entry in dynamic_entries:
        p = entry["provider"]
        m = entry["model"]
        key_count = len(get_provider_keys(p))
        configured = p == "ollama" or key_count > 0
        rl = get_model_rate_limit_status(p, m)
        final_models.append(
            {
                "provider": p,
                "model": m,
                "label": entry["label"],
                "tier": entry["tier"],
                "configured": configured,
                "key_count": key_count,
                "available_key_count": rl["available_key_count"],
                "rate_limited": rl["rate_limited"],
                "retry_after_seconds": rl["retry_after_seconds"],
                "rate_limit_message": rl["rate_limit_message"],
                "capabilities": entry.get("capabilities") or get_model_capability(p, m).to_dict(),
            }
        )

    for item in static_resp["models"]:
        if item["provider"] not in fetched_providers:
            enriched = dict(item)
            enriched.setdefault("capabilities", get_model_capability(item["provider"], item["model"]).to_dict())
            final_models.append(enriched)

    default_provider = (settings.LLM_PROVIDER or "ollama").lower().strip()
    result = {
        "default_provider": default_provider,
        "default_model": default_model_for_provider(default_provider),
        "dynamic": True,
        "providers": providers_info,
        "models": final_models,
    }
    with _DYNAMIC_CACHE_LOCK:
        _DYNAMIC_CACHE["data"] = result
        _DYNAMIC_CACHE["expires_at"] = time.monotonic() + ttl
    return result


# ───────────────────────── A4: Tự chuyển model dự phòng ─────────────────────────


def _parse_configured_fallbacks() -> Dict[str, str]:
    raw = (settings.LLM_FALLBACK_MODELS or "").strip()
    mapping: Dict[str, str] = {}
    if not raw:
        return mapping
    for part in raw.split(","):
        if ":" in part:
            p, m = part.split(":", 1)
            if p.strip() and m.strip():
                mapping[p.strip().lower()] = m.strip()
    return mapping


def resolve_fallback_model(provider: str, failed_model: str) -> Optional[str]:
    """Chọn 1 model dự phòng CÙNG nhà cung cấp khi LLM_AUTO_FALLBACK=True."""
    if not settings.LLM_AUTO_FALLBACK:
        return None
    p = (provider or "").lower().strip()
    configured = _parse_configured_fallbacks()
    if p in configured and configured[p] != failed_model:
        return configured[p]

    # Thử lấy từ cache động trước, sau đó từ MODEL_CATALOG
    cached = _DYNAMIC_CACHE.get("data")
    if isinstance(cached, dict):
        for item in cached.get("models", []):
            if item.get("provider") == p and item.get("model") != failed_model and item.get("configured"):
                return item["model"]

    from app.ai.key_pool import MODEL_CATALOG

    for item in MODEL_CATALOG:
        if item["provider"] == p and item["model"] != failed_model:
            return item["model"]
    return None
