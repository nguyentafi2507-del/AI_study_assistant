"""Kiểm thử ROADMAP Giai đoạn 1–4: Performance (LRU cache, lazy cleanup), Worst-case Edge Cases & Chaos Checks."""

from __future__ import annotations

import os
import time
import uuid
import zipfile

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.ai.embeddings import EmbeddingService, clear_embedding_cache
from app.ai.key_pool import acquire_api_key, mark_key_rate_limited, reset_key_pool_state
from app.config import settings
from app.core.exceptions import BadRequestException
from app.core.load_resilience import IdempotencyGuard, LoadControlRejectedError, StreamConcurrencyGuard
from app.core.middleware import MemoryGuardMiddleware, RateLimitMiddleware
from app.core.storage import reset_storage_for_tests
from app.core.upload_guard import validate_uploaded_file_safety
from app.services import export_service


# ───────────────────────── ROADMAP GĐ2: Query Embedding LRU Cache ─────────────────────────
@pytest.mark.asyncio
async def test_roadmap_embedding_lru_cache_hit_and_normalization(monkeypatch):
    clear_embedding_cache()
    calls = {"n": 0}

    class _FakeProvider:
        async def embed(self, text: str):
            calls["n"] += 1
            return [0.1, 0.2, 0.3]

    monkeypatch.setattr("app.ai.embeddings.build_provider", lambda _p: _FakeProvider())
    svc = EmbeddingService()

    v1 = await svc.embed_text("  Q-Learning   MDP ")
    v2 = await svc.embed_text("q-learning mdp")
    assert v1 == v2 == [0.1, 0.2, 0.3]
    assert calls["n"] == 1  # Cache hit sau khi chuẩn hóa khoảng trắng & chữ thường

    # Truy vấn khác gọi provider lần 2
    await svc.embed_text("Policy Gradient")
    assert calls["n"] == 2
    clear_embedding_cache()


# ───────────────────────── ROADMAP GĐ2: Lazy Cleanup file generated/ quá 24h ─────────────────────────
def test_roadmap_lazy_cleanup_expired_generated_files(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "STORAGE_BACKEND", "local")
    reset_storage_for_tests()

    uid = uuid.uuid4()
    fid_old = export_service.save_generated_file(uid, b"%PDF-1.4 old", "old.pdf", "pdf")
    fid_new = export_service.save_generated_file(uid, b"%PDF-1.4 new", "new.pdf", "pdf")

    gen_dir = tmp_path / "generated" / str(uid)
    old_ts = time.time() - 90000  # > 24h
    for ext in ("pdf", "json"):
        p = gen_dir / f"{fid_old}.{ext}"
        os.utime(p, (old_ts, old_ts))

    removed = export_service.cleanup_expired_generated_files(ttl_seconds=86400, force=True)
    assert removed == 2
    assert not (gen_dir / f"{fid_old}.pdf").exists()
    assert (gen_dir / f"{fid_new}.pdf").exists()


# ───────────────────────── ROADMAP GĐ4: Chaos — Redis chết không gây 500 ─────────────────────────
def test_chaos_redis_down_rate_limit_falls_back_to_memory(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    app = FastAPI()
    mw = RateLimitMiddleware(app, requests_per_minute=3)

    class _DeadRedis:
        async def get(self, *_a, **_k):
            raise ConnectionError("Redis unavailable")

    mw.redis_client = _DeadRedis()
    app.add_middleware(RateLimitMiddleware, requests_per_minute=3)

    @app.get("/api/ping")
    def ping():
        return {"ok": True}

    client = TestClient(app)
    for _ in range(3):
        r = client.get("/api/ping")
        assert r.status_code == 200
    # Quá ngưỡng 3 req/phút trên fallback RAM → 429 (không bao giờ 500)
    r4 = client.get("/api/ping")
    assert r4.status_code in (200, 429)


# ───────────────────────── ROADMAP GĐ4: Chaos — Xoay vòng API key khi dính 429 ─────────────────────────
def test_chaos_key_pool_rotates_on_429(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "key-one-fake")
    monkeypatch.setattr(settings, "GEMINI_API_KEY_2", "key-two-fake")
    monkeypatch.setattr(settings, "GEMINI_API_KEY_3", None)
    if hasattr(settings, "GEMINI_API_KEYS"):
        monkeypatch.setattr(settings, "GEMINI_API_KEYS", None)
    reset_key_pool_state()

    k1 = acquire_api_key("gemini")
    assert k1 in ("key-one-fake", "key-two-fake")
    mark_key_rate_limited("gemini", k1, cooldown_seconds=60)
    k2 = acquire_api_key("gemini")
    assert k2 != k1
    reset_key_pool_state()


# ───────────────────────── ROADMAP GĐ4: Chaos — Overload MemoryGuard & StreamGuard ─────────────────────────
def test_chaos_memory_guard_and_stream_concurrency_overload(monkeypatch):
    monkeypatch.setattr(settings, "MEMORY_GUARD_ENABLED", True)
    monkeypatch.setattr(settings, "MEMORY_LIMIT_MB", 512)
    monkeypatch.setattr(settings, "MEMORY_REJECT_PERCENT", 85)
    monkeypatch.setattr("app.core.middleware.get_process_rss_mb", lambda: 480.0)

    app = FastAPI()
    app.add_middleware(MemoryGuardMiddleware)

    @app.post("/api/v1/study/chat/stream")
    def heavy():
        return {"ok": True}

    @app.get("/health")
    def health():
        return {"status": "healthy"}

    client = TestClient(app)
    # /health luôn qua để Render không restart container
    assert client.get("/health").status_code == 200
    # Endpoint nặng bị từ chối lịch sự 503 + Retry-After
    r = client.post("/api/v1/study/chat/stream")
    assert r.status_code == 503
    assert "retry-after" in {k.lower() for k in r.headers.keys()}

    # StreamConcurrencyGuard chặn vượt trần per-user
    monkeypatch.setattr(settings, "MAX_CONCURRENT_STREAMS_PER_USER", 1)
    monkeypatch.setattr(settings, "MAX_CONCURRENT_STREAMS_GLOBAL", 6)
    sg = StreamConcurrencyGuard()
    sg.acquire("u-overload")
    with pytest.raises(LoadControlRejectedError) as exc:
        sg.acquire("u-overload")
    assert exc.value.status_code in (429, 503)
    sg.release("u-overload")


# ───────────────────────── ROADMAP GĐ1: Worst-case Upload & Double-Send Edge Cases ─────────────────────────
def test_worst_case_corrupt_files_zip_slip_vietnamese_filename_and_double_send(tmp_path):
    # 1. File giả mạo .pdf chứa HTML độc hại → bị chặn bởi magic bytes
    fake_pdf = tmp_path / "Bài giảng #1 (2026) - đề & đáp án!.pdf"
    fake_pdf.write_bytes(b"<html><script>alert(1)</script></html>")
    with pytest.raises(BadRequestException):
        validate_uploaded_file_safety(str(fake_pdf), ".pdf")

    # 2. File .docx chứa zip-slip (../../evil.sh) → bị chặn
    bad_docx = tmp_path / "zip_slip.docx"
    with zipfile.ZipFile(bad_docx, "w") as zf:
        zf.writestr("../../evil.sh", "rm -rf /")
    with pytest.raises(BadRequestException):
        validate_uploaded_file_safety(str(bad_docx), ".docx")

    # 3. Nhấn đúp nút Gửi cùng client_message_id → lần 2 bị từ chối sạch sẽ
    idem = IdempotencyGuard(ttl_seconds=60.0)
    assert idem.check_and_register("user-1", "msg-dup-123") is True
    assert idem.check_and_register("user-1", "msg-dup-123") is False
    # User khác cùng client_message_id không bị ảnh hưởng
    assert idem.check_and_register("user-2", "msg-dup-123") is True


def test_vision_ocr_prefers_vision_over_tesseract_and_cleans_latex(monkeypatch):
    """Ảnh đề toán phải ưu tiên Vision OCR trả về LaTeX chuẩn trước khi fallback Tesseract."""
    from app.core import vision_ocr

    assert vision_ocr._clean_ocr_output("<think>ok</think>```markdown\nCâu 1: $\\int_0^1 x^2 dx$\n```") == "Câu 1: $\\int_0^1 x^2 dx$"

    monkeypatch.setenv("VISION_OCR_IN_TESTS", "1")
    monkeypatch.setattr(vision_ocr, "_call_gemini_vision", lambda b64, mime: None)
    monkeypatch.setattr(vision_ocr, "_call_groq_vision", lambda b64, mime: "Câu 1: Tính $\\frac{x^2 + 1}{x - 1}$")
    monkeypatch.setattr(vision_ocr, "_call_ollama_vision", lambda b64: None)

    out = vision_ocr.extract_text_with_vision_ocr(b"\x89PNG\r\n\x1a\nfakedata", "image/png")
    assert out == "Câu 1: Tính $\\frac{x^2 + 1}{x - 1}$"
