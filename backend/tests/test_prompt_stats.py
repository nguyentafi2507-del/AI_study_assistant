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
