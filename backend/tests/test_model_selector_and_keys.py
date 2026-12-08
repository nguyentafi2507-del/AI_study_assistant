"""Tests cho tính năng chọn nhiều Model AI, round-robin theo từng mô hình & thông báo chạm limit cả 3 key."""

import pytest

from app.ai import key_pool
from app.config import settings


def test_per_model_round_robin_and_all_3_keys_rate_limited(monkeypatch):
    key_pool.reset_key_pool_state()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)
    monkeypatch.setattr(settings, "GEMINI_API_KEY_1", "gem-key-1")
    monkeypatch.setattr(settings, "GEMINI_API_KEY_2", "gem-key-2")
    monkeypatch.setattr(settings, "GEMINI_API_KEY_3", "gem-key-3")
    monkeypatch.setattr(settings, "GEMINI_API_KEYS", None)

    assert key_pool.get_provider_keys("gemini") == ["gem-key-1", "gem-key-2", "gem-key-3"]

    # 1. Round-robin quay đều đủ 3 key cho gemini-2.5-flash
    seq = [key_pool.acquire_api_key("gemini", model="gemini-2.5-flash") for _ in range(4)]
    assert seq == ["gem-key-1", "gem-key-2", "gem-key-3", "gem-key-1"]

    # 2. Key 1 và 2 chạm limit trên gemini-2.5-flash -> vẫn còn key 3
    key_pool.mark_key_rate_limited("gemini", "gem-key-1", cooldown_seconds=90, model="gemini-2.5-flash")
    key_pool.mark_key_rate_limited("gemini", "gem-key-2", cooldown_seconds=45, model="gemini-2.5-flash")
    assert key_pool.acquire_api_key("gemini", model="gemini-2.5-flash") == "gem-key-3"

    # 3. Key 3 cũng chạm limit -> ném AllKeysRateLimitedError kèm thời gian chờ ngắn nhất (~45 giây)
    key_pool.mark_key_rate_limited("gemini", "gem-key-3", cooldown_seconds=75, model="gemini-2.5-flash")
    with pytest.raises(key_pool.AllKeysRateLimitedError) as exc:
        key_pool.acquire_api_key("gemini", model="gemini-2.5-flash")
    assert exc.value.key_count == 3
    assert 40 <= exc.value.wait_seconds <= 46
    assert "đã chạm giới hạn cả 3 API key" in exc.value.message
    assert "đợi khoảng" in exc.value.message

    # 4. Cô lập theo mô hình: gemini-2.5-pro vẫn hoạt động bình thường với đủ 3 key
    assert key_pool.acquire_api_key("gemini", model="gemini-2.5-pro") == "gem-key-1"

    # 5. list_available_models() phản ánh đúng trạng thái rate_limited + retry_after_seconds + rate_limit_message
    catalog = key_pool.list_available_models()
    flash = next(m for m in catalog["models"] if m["id"] == "gemini:gemini-2.5-flash")
    pro = next(m for m in catalog["models"] if m["id"] == "gemini:gemini-2.5-pro")
    assert flash["rate_limited"] is True
    assert flash["available_key_count"] == 0
    assert 40 <= flash["retry_after_seconds"] <= 46
    assert flash["rate_limit_message"] and "chạm giới hạn cả 3 key" in flash["rate_limit_message"]
    assert pro["rate_limited"] is False
    assert pro["available_key_count"] == 3


def test_rate_limit_detection_and_wait_time_parsing():
    assert key_pool.is_rate_limit_error(RuntimeError("HTTP 429 Too Many Requests")) is True
    assert key_pool.is_rate_limit_error(RuntimeError("RESOURCE_EXHAUSTED: quota exceeded")) is True
    assert key_pool.is_rate_limit_error(RuntimeError("Invalid API key")) is False

    assert key_pool.extract_retry_after_seconds(RuntimeError("Please retry in 42s")) == 42.0
    assert key_pool.extract_retry_after_seconds(RuntimeError("Try again in 2 minutes")) == 120.0
    assert key_pool.extract_retry_after_seconds(RuntimeError("Generic 429"), default_seconds=60.0) == 60.0

    assert key_pool.format_wait_time_vi(45) == "45 giây"
    assert key_pool.format_wait_time_vi(135) == "2 phút 15 giây"
    assert key_pool.format_wait_time_vi(3660) == "1 giờ 1 phút"


def test_list_available_models_counts_keys_without_leaking_secrets(monkeypatch):
    key_pool.reset_key_pool_state()
    monkeypatch.setattr(settings, "GROQ_API_KEY_1", "gsk_secret_1")
    monkeypatch.setattr(settings, "GROQ_API_KEY_2", "gsk_secret_2")
    monkeypatch.setattr(settings, "GROQ_API_KEY_3", "gsk_secret_3")
    monkeypatch.setattr(settings, "DEEPSEEK_API_KEY", None)
    monkeypatch.setattr(settings, "DEEPSEEK_API_KEY_1", None)
    monkeypatch.setattr(settings, "DEEPSEEK_API_KEY_2", None)
    monkeypatch.setattr(settings, "DEEPSEEK_API_KEY_3", None)
    monkeypatch.setattr(settings, "DEEPSEEK_API_KEYS", None)

    catalog = key_pool.list_available_models()
    serialized = str(catalog)
    assert "gsk_secret_1" not in serialized
    assert "gsk_secret_2" not in serialized
    assert "gsk_secret_3" not in serialized

    groq_items = [m for m in catalog["models"] if m["provider"] == "groq"]
    assert all(m["configured"] is True and m["key_count"] == 3 for m in groq_items)
