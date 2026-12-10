"""Bộ kiểm thử tự động cho Phần A (Bảo mật A1–A7) và Phần B (Chịu tải & Render Free B1–B7)."""

from __future__ import annotations

import asyncio
import os
import tempfile
import uuid
import zipfile

import pytest
from jose import JWTError, jwt

from app.config import Settings, settings
from app.core.inline_tasks import InlineTaskRunner
from app.core.load_resilience import LoadControlRejectedError
from app.core.logging import redact_sensitive_text
from app.core.middleware import MemoryGuardMiddleware, SecurityHeadersMiddleware, get_client_ip
from app.core.security import (
    AuthRateLimiter,
    create_access_token,
    decode_access_token,
    validate_production_secrets,
)
from app.core.storage import LocalStorage, reset_storage_for_tests
from app.core.upload_guard import validate_magic_bytes, validate_zip_bomb
from app.services import export_service


# ───────────────────────── A1: Secrets, JWT & Auth Rate Limit ─────────────────────────
def test_a1_production_rejects_default_or_short_secrets():
    weak = Settings(
        APP_ENV="production",
        APP_SECRET_KEY="your-super-secret-key-change-this",
        JWT_SECRET_KEY="short",
    )
    with pytest.raises(RuntimeError):
        validate_production_secrets(weak)

    strong = Settings(
        APP_ENV="production",
        APP_SECRET_KEY="a" * 40,
        JWT_SECRET_KEY="b" * 40,
    )
    validate_production_secrets(strong)  # không lỗi


def test_a1_jwt_has_iat_exp_and_rejects_alg_none():
    tok = create_access_token({"sub": str(uuid.uuid4())})
    payload = decode_access_token(tok)
    assert "iat" in payload and "exp" in payload

    # Giả mạo token thuật toán none phải bị từ chối
    forged = jwt.encode({"sub": "attacker"}, "", algorithm="HS256")
    with pytest.raises(JWTError):
        decode_access_token(forged)


def test_a1_auth_rate_limiter_locks_after_failures(monkeypatch):
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(settings, "AUTH_MAX_ATTEMPTS_PER_WINDOW", 3)
    monkeypatch.setattr(settings, "AUTH_LOCKOUT_SECONDS", 60)

    limiter = AuthRateLimiter(window_seconds=60)
    ip = "203.0.113.10"
    email = "student@example.com"
    for _ in range(3):
        allowed, _ = limiter.check(ip, email)
        assert allowed
        limiter.record_failure(ip, email)

    allowed, retry_after = limiter.check(ip, email)
    assert not allowed
    assert retry_after >= 1

    # Tài khoản khác cùng IP cũng bị khóa theo IP
    allowed2, _ = limiter.check(ip, "other@example.com")
    assert not allowed2


# ───────────────────────── A2 & B5: IDOR & Path Traversal on Storage/Exports ─────────────────────────
def test_a2_idor_generated_file_and_path_traversal(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "STORAGE_BACKEND", "local")
    reset_storage_for_tests()

    user_a = uuid.uuid4()
    user_b = uuid.uuid4()

    file_id = export_service.save_generated_file(user_a, b"%PDF-1.4 sample", "bai_giang.pdf", "pdf")

    # User A đọc được file của chính mình
    data, media_type, fname = export_service.load_generated_file(user_a, file_id)
    assert data == b"%PDF-1.4 sample"
    assert media_type == "application/pdf"
    assert fname == "bai_giang.pdf"

    # User B KHÔNG đọc được file của User A (IDOR bị chặn)
    with pytest.raises(FileNotFoundError):
        export_service.load_generated_file(user_b, file_id)

    # Path traversal bị chặn tuyệt đối
    with pytest.raises(FileNotFoundError):
        export_service.load_generated_file(user_a, "../../etc/passwd")

    storage = LocalStorage(str(tmp_path))
    with pytest.raises(ValueError):
        storage.get_bytes("../../outside.txt")

    reset_storage_for_tests()


# ───────────────────────── A3: Upload Magic Bytes & Zip Bomb ─────────────────────────
def test_a3_magic_bytes_and_zip_bomb(tmp_path):
    # Hợp lệ
    validate_magic_bytes(".pdf", b"%PDF-1.7\n...")
    validate_magic_bytes(".png", b"\x89PNG\r\n\x1a\n...")
    validate_magic_bytes(".docx", b"PK\x03\x04...")
    validate_magic_bytes(".txt", "Xin chào Moon".encode("utf-8"))

    # Giả mạo đuôi .pdf bằng nội dung script HTML/JS
    with pytest.raises(Exception):
        validate_magic_bytes(".pdf", b"<html><script>alert(1)</script></html>")
    with pytest.raises(Exception):
        validate_magic_bytes(".png", b"NOT_AN_IMAGE")
    with pytest.raises(Exception):
        validate_magic_bytes(".txt", b"\x00\x01binary")

    # Zip path traversal bị chặn
    bad_zip = tmp_path / "evil.docx"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../evil.txt", "boom")
    with pytest.raises(Exception):
        validate_zip_bomb(str(bad_zip))


# ───────────────────────── A7: Log Redaction ─────────────────────────
def test_a7_log_redaction_masks_secrets():
    raw = "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.sig api_key=sk-1234567890abcdef password=mySecret123"
    cleaned = redact_sensitive_text(raw)
    assert "mySecret123" not in cleaned
    assert "sk-1234567890abcdef" not in cleaned
    assert "eyJhbGciOiJIUzI1NiJ9" not in cleaned
    assert "[REDACTED]" in cleaned or "[JWT_REDACTED]" in cleaned


# ───────────────────────── B1, B2, Profiles: render_free & safe ─────────────────────────
def test_profiles_safe_vs_render_free():
    safe_cfg = Settings(MOON_PROFILE="safe")
    assert safe_cfg.MEMORY_GUARD_ENABLED is False
    assert safe_cfg.TASKS_INLINE is False
    assert safe_cfg.SECURITY_HEADERS_ENABLED is False

    rf_cfg = Settings(MOON_PROFILE="render_free")
    assert rf_cfg.MEMORY_GUARD_ENABLED is True
    assert rf_cfg.TASKS_INLINE is True
    assert rf_cfg.DISABLE_CHROMIUM_PDF is True
    assert rf_cfg.SECURITY_HEADERS_ENABLED is True
    assert rf_cfg.UPLOAD_MAGIC_BYTES_CHECK is True
    assert rf_cfg.MAX_CONCURRENT_STREAMS_GLOBAL == 6
    assert rf_cfg.DB_POOL_SIZE == 3


@pytest.mark.asyncio
async def test_b2_inline_task_runner_limits_queue():
    runner = InlineTaskRunner(max_concurrent=1, max_queue=1, timeout_seconds=10)

    def _work(x: int) -> int:
        import time

        time.sleep(0.15)
        return x * 2

    t1 = runner.submit_sync("t1", _work, 2)
    t2 = runner.submit_sync("t2", _work, 3)
    # Tác vụ thứ 3 vượt max_concurrent + max_queue = 2 → bị từ chối lịch sự 503
    with pytest.raises(LoadControlRejectedError) as exc_info:
        runner.submit_sync("t3", _work, 4)
    assert exc_info.value.status_code == 503

    res1, res2 = await asyncio.gather(t1, t2)
    assert res1 == 4 and res2 == 6
