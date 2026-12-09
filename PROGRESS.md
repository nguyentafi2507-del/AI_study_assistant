# PROGRESS — Nhật ký tiến độ & Quyết định kỹ thuật

## Đợt 1 — `integration/models-and-lecture` (Đã hoàn thành & ghép vào `main`)
- [x] **A0:** Xác nhận thực trạng qua API thật (`benchmarks/a0_models_audit.json`) — `DONE`
- [x] **A1–A6:** Meta logging, `ModelUnavailableError`, danh sách model động, fallback, bảng năng lực & tương thích Gemini 3.x (`fix/models-gemini-compat`) — `DONE`
- [x] **B1–B2:** Phát hiện cụt/tự viết tiếp & nâng cấp xuất PDF chuẩn Markdown/LaTeX bằng Chromium/Edge + KaTeX local (`fix/output-integrity-pdf`) — `DONE`
- [x] **C1–C5:** Chế độ soạn bài giảng từ tài liệu + Alembic `k1a8c5d39b07` (`fix/lecture-mode`) — `DONE`
- [x] **D:** Đánh giá thực nghiệm trên slide tổng hợp (`benchmarks/part_d_lecture_eval.json`, `benchmarks/LECTURE_MODEL_FIX_REPORT.md`) — `DONE`

## Đợt 2 — `integration/memory-lecture-speed` (Đã hoàn thành & ghép vào `main`)
- [x] **M0:** Công cụ chẩn đoán trí nhớ hội thoại `tools/diagnose_history.py` — `DONE`
- [x] **M1–M4:** Ngân sách lịch sử theo token, tóm tắt cuốn chiếu (`conversation_summaries`), nối xác nhận ngắn (`pending_offer`), lưu `chat_messages` + xuất file theo `message_id` & xuất tự động (`l2b9d6e40c18`) — `DONE`
- [x] **E1–E2:** Khôi phục ký hiệu Hy Lạp từ font `Symbol` (`symbol_font_fix.py`), bảng thuật ngữ chuẩn & chặn dịch sát nghĩa (`config/glossary_vi.json`) — `DONE`
- [x] **L1–L5 & G1–G4:** Mức độ sâu `depth`, khung L2, cổng chất lượng L3, kiểm chứng số học AST L4, sơ đồ Mermaid từ mẫu & đồ thị matplotlib (`lecture_quality.py`, `lecture_diagrams.py`) — `DONE`
- [x] **P0–P6:** Benchmark hiệu năng (`benchmarks/run_lecture_perf.py`), song song có kiểm soát, cache cô lập user (`lecture_cache.py`), tiết kiệm token P4 (-21.6%), profile chat thường P5, hủy & xem trước tiến độ (`benchmarks/LECTURE_MEMORY_SPEED_REPORT.md`) — `DONE`
- [x] **Chat UI Thinking Process:** Bỏ badge `Eval X/10` & nhãn tool rời, thay bằng panel **Quá trình suy nghĩ** (thu gọn/mở rộng) kiểu GPT/Claude/Gemini với `ThinkSplitter` — `DONE`

## Đợt 3 — `integration/attach-scope-load` (Nhánh tích hợp hiện tại, chưa ghép `main`)
- [x] **0.5:** Hồ sơ cấu hình `MOON_PROFILE=safe|recommended` (`config/profiles.json`) + `scripts/apply_profile.py` — `DONE`
- [x] **A:** Công cụ chẩn đoán 7 bước cho `@tệp` `tools/diagnose_attachment.py` — `DONE`
- [x] **B1–B5:** Trạng thái tệp đính kèm tất định (B1 bật mặc định), dùng tạm 1 lượt (B2), `supports_vision` & ảnh đầu vào (B3), đồng ý gửi ảnh đám mây có thu hồi (B4, `vision_consents`), chấm điểm OCR (B5) — `DONE`
- [x] **C:** Quy trình Giải đề → xuất lời giải (`exam_solver_service.py`, `exam_jobs`) kiểm chứng nghiệm bằng **SymPy** (không `eval`) — `DONE`
- [x] **D1–D5:** Intent Router 10 ý định, Planner thấy tệp đính kèm, Answer Leak Filter D4, ánh xạ lỗi thân thiện D5 — `DONE`
- [x] **E:** Scope Guard (`SCOPE_GUARD_MODE`: `off|study|workspace`, chuỗi 4 bước ít LLM, fail-open, `scope_feedbacks`) + đánh giá 80 câu tiếng Việt (0% từ chối nhầm, 0% lọt trên 50 câu tập kiểm) — `DONE`
- [x] **F0–F6:** `MockLLMServer` + `benchmarks/run_load_bench.py` (`benchmarks/load_baseline.json`), Rate Limiter/Circuit Breaker/Ollama Semaphore, giới hạn SSE & Idempotency, Load Shedding, DB pool, Celery tách hàng đợi, `/ready` & `/metrics/light` — `DONE`
- [x] **Migration `m3c0e7f51d29`:** Chạy thật `upgrade → downgrade → upgrade` trên PostgreSQL 16 — `DONE`
- [x] **Báo cáo & Tài liệu:** `benchmarks/ATTACH_SCOPE_LOAD_REPORT.md` và cập nhật đồng bộ toàn bộ file `.md` — `DONE`
