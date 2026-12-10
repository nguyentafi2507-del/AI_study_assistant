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

## Đợt 3 — `integration/attach-scope-load` (Đã hoàn thành & ghép vào `main`)
- [x] **0.5:** Hồ sơ cấu hình `MOON_PROFILE=safe|recommended|render_free` (`config/profiles.json`) + `scripts/apply_profile.py` — `DONE`
- [x] **A:** Công cụ chẩn đoán 7 bước cho `@tệp` `tools/diagnose_attachment.py` — `DONE`
- [x] **B1–B5:** Trạng thái tệp đính kèm tất định (B1 bật mặc định), dùng tạm 1 lượt (B2), `supports_vision` & ảnh đầu vào (B3), đồng ý gửi ảnh đám mây có thu hồi (B4, `vision_consents`), chấm điểm OCR (B5) — `DONE`
- [x] **C:** Quy trình Giải đề → xuất lời giải (`exam_solver_service.py`, `exam_jobs`) kiểm chứng nghiệm bằng **SymPy** (không `eval`) — `DONE`
- [x] **D1–D5:** Intent Router 10 ý định, Planner thấy tệp đính kèm, Answer Leak Filter D4, ánh xạ lỗi thân thiện D5 — `DONE`
- [x] **E:** Scope Guard (`SCOPE_GUARD_MODE`: `off|study|workspace`, chuỗi 4 bước ít LLM, fail-open, `scope_feedbacks`) + đánh giá 80 câu tiếng Việt (0% từ chối nhầm, 0% lọt trên 50 câu tập kiểm) — `DONE`
- [x] **F0–F6:** `MockLLMServer` + `benchmarks/run_load_bench.py` (`benchmarks/load_baseline.json`), Rate Limiter/Circuit Breaker/Ollama Semaphore, giới hạn SSE & Idempotency, Load Shedding, DB pool, Celery tách hàng đợi, `/ready` & `/metrics/light` — `DONE`
- [x] **Migration `m3c0e7f51d29`:** Chạy thật `upgrade → downgrade → upgrade` trên PostgreSQL 16 — `DONE`

## Đợt 4 — Nâng cấp Workspace, Quiz/Exam, Mobile Responsive, Bảo mật & Render Free (Đã hoàn thành & ghép vào `main`)
- [x] **Workspace UX & Study Tools:** Bỏ `@mention` để AI đọc trực tiếp toàn bộ tài liệu sẵn sàng trong Workspace; `MindmapCanvas` SVG tương tác + PDF vector; **Mock Exam đa định dạng** (`mcq`/`fill_blank`/`essay`/`mixed`) với AI chấm bài & nhận xét; **Interactive Exercises** chấm đồng loạt công bằng; `parse_llm_json` chịu lỗi control char & malformed JSON — `DONE`
- [x] **Trung tâm học tập (P1–P6) & Lịch 6 chu kỳ:** Cô lập `workspace_id` cho Search/Calendar/Notifications, cảnh báo `409 OFF_TOPIC_WARNING`, xóa mềm dây chuyền khi xóa Workspace, **AI Study Planner gom nhóm theo Mục tiêu** & đồng bộ vào Lịch/Thông báo, **6 chu kỳ Mục tiêu học tập** tự gắn vào Lịch — `DONE`
- [x] **Mobile Responsive & PWA:** `RightPanel` trượt phải trên `< xl`, `Sidebar` & header mobile đồng kích thước `40×40px`, Tìm kiếm & Thông báo dùng React Portal (`z-[120]`), Flashcards 3D chuẩn Safari iOS, Lịch 360px chấm màu, Knowledge Graph có chế độ Danh sách, `sw.js` v2 an toàn & sửa passive `wheel` listener — `DONE`
- [x] **Bảo mật (A1–A7) & Render Free (B1–B7, C, D):** Baseline `benchmarks/SECURITY_PERF_BASELINE.md`, validate secret production, `AuthRateLimiter`, `upload_guard.py` (magic bytes + zip/image bomb), `SecurityHeadersMiddleware` + Next.js `headers()`, Markdown/KaTeX XSS hardening, log redaction + `X-Request-ID`, `MemoryGuardMiddleware`, `InlineTaskRunner` (`TASKS_INLINE`), `StorageBackend` (`local`/`s3`), `/health` < 5 ms, dynamic imports, cold-start auto-retry, multi-stage non-root `Dockerfile`, `render.yaml`, `docs/DEPLOY_RENDER.md`, và bộ test `test_security_and_render_free.py` (109/109 test xanh) — `DONE`
