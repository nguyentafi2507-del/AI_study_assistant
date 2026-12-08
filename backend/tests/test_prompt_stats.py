"""Unit tests cho Bước 2 — `RAG_LOG_PROMPT_STATS`, `OLLAMA_NUM_CTX`, `RAG_WARN_PROMPT_TRUNCATION`."""

from __future__ import annotations

import logging
from unittest.mock import patch

from app.ai import prompt_stats
from app.ai.ollama_provider import OllamaProvider
from app.config import settings


def test_step2_flags_default_off():
    assert settings.RAG_LOG_PROMPT_STATS is False
    assert settings.OLLAMA_NUM_CTX is None
    assert settings.RAG_WARN_PROMPT_TRUNCATION is False


def test_ollama_num_ctx_passed_only_when_configured(monkeypatch):
    prov = OllamaProvider()
    monkeypatch.setattr(settings, "OLLAMA_NUM_CTX", None)
    assert prov._build_options({}) is None
    assert prov._build_options({"temperature": 0.3}) == {"temperature": 0.3}

    monkeypatch.setattr(settings, "OLLAMA_NUM_CTX", 8192)
    assert prov._build_options({}) == {"num_ctx": 8192}
    assert prov._build_options({"temperature": 0.3}) == {"temperature": 0.3, "num_ctx": 8192}


def test_prompt_stats_logs_only_numbers_never_document_text(monkeypatch, caplog):
    monkeypatch.setattr(settings, "RAG_LOG_PROMPT_STATS", True)
    monkeypatch.setattr(settings, "OLLAMA_NUM_CTX", 256)
    secret_text = "SECRET_PRIVATE_DOCUMENT_CONTENT_XYZ " * 60

    with caplog.at_level(logging.INFO, logger="app.prompt_stats"):
        res = prompt_stats.safe_inspect_prompt_stats(secret_text, chunk_count=8, provider_name="ollama")

    assert res is not None
    assert res["truncated"] is True
    assert res["effective_num_ctx"] == 256
    assert res["chunk_count"] == 8
    # Tuyệt đối không ghi nội dung tài liệu vào log!
    assert "SECRET_PRIVATE_DOCUMENT_CONTENT_XYZ" not in caplog.text
    assert "prompt_tokens=" in caplog.text


def test_prompt_stats_fault_tolerance():
    with patch.object(prompt_stats, "estimate_prompt_tokens", side_effect=RuntimeError("boom")):
        assert prompt_stats.safe_inspect_prompt_stats("hello", chunk_count=2) is None


def test_prompt_stats_prefers_real_ollama_prompt_eval_count(monkeypatch):
    monkeypatch.setattr(settings, "OLLAMA_NUM_CTX", 4096)
    res_real = prompt_stats.safe_inspect_prompt_stats(
        prompt_text="short text",
        chunk_count=4,
        provider_name="ollama",
        prompt_eval_count=4096,
        eval_count=120,
    )
    assert res_real is not None
    assert res_real["token_source"] == "ollama_prompt_eval_count"
    assert res_real["prompt_tokens"] == 4096
    assert res_real["eval_count"] == 120
    assert res_real["truncated"] is True

    # Khi Ollama không trả prompt_eval_count -> fallback về estimate, không lỗi
    res_fb = prompt_stats.safe_inspect_prompt_stats(
        prompt_text="short text",
        chunk_count=4,
        provider_name="ollama",
        prompt_eval_count=None,
    )
    assert res_fb is not None
    assert res_fb["token_source"] == "estimate_fallback"
    assert res_fb["truncated"] is False


def test_startup_ollama_num_ctx_warning_logs_once(monkeypatch, caplog):
    prompt_stats.reset_startup_warning_state()
    monkeypatch.setattr(settings, "LLM_PROVIDER", "ollama")
    monkeypatch.setattr(settings, "OLLAMA_NUM_CTX", None)

    with caplog.at_level(logging.WARNING, logger="app.prompt_stats"):
        first = prompt_stats.warn_ollama_default_num_ctx_once(measured_num_ctx=4096)
        second = prompt_stats.warn_ollama_default_num_ctx_once(measured_num_ctx=4096)

    assert first is True
    assert second is False
    warnings = [r for r in caplog.records if "OLLAMA_NUM_CTX" in r.message]
    assert len(warnings) == 1

    # Khi đã đặt OLLAMA_NUM_CTX -> không cảnh báo
    prompt_stats.reset_startup_warning_state()
    monkeypatch.setattr(settings, "OLLAMA_NUM_CTX", 8192)
    assert prompt_stats.warn_ollama_default_num_ctx_once(measured_num_ctx=8192) is False
