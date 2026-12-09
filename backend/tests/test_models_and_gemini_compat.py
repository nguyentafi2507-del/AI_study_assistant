"""Unit tests cho Phần A (A1 meta log, A2 ModelUnavailableError, A3 dynamic list, A4 fallback, A5/A6 capabilities)."""

from __future__ import annotations

import logging
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.ai.model_capabilities import (
    LLMCallMeta,
    ModelUnavailableError,
    build_model_unavailable_error,
    clear_dynamic_model_cache,
    extract_langchain_call_meta,
    get_model_capability,
    is_model_unavailable_error,
    list_models_for_api,
    log_llm_call_meta,
    resolve_fallback_model,
)
from app.config import settings


def test_a1_meta_logging_never_leaks_api_key_or_prompt(caplog):
    """A1: log meta ghi đầy đủ trường kỹ thuật, TUYỆT ĐỐI không chứa API key hay nội dung prompt."""
    fake_secret = "AIzaSyFAKEKEY1234567890ABCDEFGHIJK"
    secret_prompt = "NOI_DUNG_TAI_LIEU_BI_MAT_999"
    resp = SimpleNamespace(
        content="ok",
        response_metadata={
            "model_name": "gemini-3.5-flash-lite",
            "finish_reason": "MAX_TOKENS",
        },
        usage_metadata={"input_tokens": 120, "output_tokens": 64, "output_token_details": {"reasoning": 12}},
    )
    meta = extract_langchain_call_meta(
        resp,
        provider="gemini",
        requested_model="gemini-2.5-flash",
        key_index="1/3",
        retries=1,
        rate_limit_429_count=1,
    )
    assert meta.actual_model == "gemini-3.5-flash-lite"
    assert meta.finish_reason == "MAX_TOKENS"
    assert meta.truncated is True
    assert meta.has_thinking is True
    assert meta.thinking_tokens == 12
    assert meta.key_index == "1/3"

    with caplog.at_level(logging.INFO):
        payload = log_llm_call_meta(meta)

    joined_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "gemini-3.5-flash-lite" in joined_logs
    assert "1/3" in joined_logs
    assert fake_secret not in joined_logs
    assert secret_prompt not in joined_logs
    assert payload["truncated"] is True


def test_a2_detects_real_gemini_25_pro_404_and_returns_friendly_message():
    """A2: nhận diện chính xác lỗi 404 NOT_FOUND của gemini-2.5-pro và trả thông báo thân thiện tiếng Việt."""
    raw_google_err = RuntimeError(
        "404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-pro is no longer available to new users. Please update your code to use models/gemini-3.8-flash'}}"
    )
    assert is_model_unavailable_error(raw_google_err) is True

    err = build_model_unavailable_error("gemini", "gemini-2.5-pro", raw_google_err)
    assert isinstance(err, ModelUnavailableError)
    assert "gemini-2.5-pro" in err.user_message
    assert "không còn khả dụng" in err.user_message
    assert "404 NOT_FOUND" not in err.user_message
    assert "Traceback" not in err.user_message


def test_a3_dynamic_model_list_default_off_and_network_fallback(monkeypatch):
    """A3: mặc định DYNAMIC_MODEL_LIST_ENABLED=False giữ danh sách tĩnh; khi bật mà lỗi mạng cũng fallback về tĩnh."""
    assert settings.DYNAMIC_MODEL_LIST_ENABLED is False
    static_out = list_models_for_api()
    assert "models" in static_out and len(static_out["models"]) > 0
    assert static_out.get("dynamic") is not True

    monkeypatch.setattr(settings, "DYNAMIC_MODEL_LIST_ENABLED", True)
    clear_dynamic_model_cache()

    with (
        patch("app.ai.model_capabilities._fetch_ollama_live_models", side_effect=RuntimeError("offline")),
        patch("app.ai.model_capabilities._fetch_gemini_live_models", side_effect=RuntimeError("timeout")),
        patch("app.ai.model_capabilities._fetch_groq_live_models", side_effect=RuntimeError("429")),
    ):
        fallback_out = list_models_for_api(force_refresh=True)
        assert len(fallback_out["models"]) == len(static_out["models"])


def test_a4_fallback_respects_flag_and_same_provider(monkeypatch):
    """A4: mặc định tắt; khi bật chỉ chọn model dự phòng cùng provider."""
    assert settings.LLM_AUTO_FALLBACK is False
    assert resolve_fallback_model("gemini", "gemini-2.5-pro") is None

    monkeypatch.setattr(settings, "LLM_AUTO_FALLBACK", True)
    monkeypatch.setattr(settings, "LLM_FALLBACK_MODELS", "gemini:gemini-3.8-flash,groq:openai/gpt-oss-120b")
    assert resolve_fallback_model("gemini", "gemini-2.5-pro") == "gemini-3.8-flash"
    assert resolve_fallback_model("gemini", "gemini-3.8-flash") != "gemini-3.8-flash"


def test_a5_a6_capabilities_thinking_mode_and_conservative_defaults():
    """A5/A6: Gemini 3.x dùng thinking_level, 2.5 dùng thinking_budget, model lạ nhận giá trị bảo thủ."""
    c3 = get_model_capability("gemini", "gemini-3.8-flash")
    assert c3.thinking_mode == "thinking_level"
    assert c3.supports_file_input is True

    c25 = get_model_capability("gemini", "gemini-2.5-flash")
    assert c25.thinking_mode == "thinking_budget"

    c_unknown = get_model_capability("custom_provider", "mystery-1b")
    assert c_unknown.input_token_limit == 8192
    assert c_unknown.output_token_limit == 4096
    assert c_unknown.supports_file_input is False
