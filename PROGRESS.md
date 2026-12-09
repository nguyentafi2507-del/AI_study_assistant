# PROGRESS — `integration/models-and-lecture`

> Thực thi theo `MOON_MODELS_AND_LECTURE_PROMPT.md` trên nhánh `integration/models-and-lecture` (KHÔNG merge vào `main`).

## Trạng thái từng phần
- [x] **A0:** Xác nhận thực trạng qua API thật (`benchmarks/a0_models_audit.json`) — `DONE`
- [x] **A1–A6:** Meta logging, `ModelUnavailableError`, danh sách động, fallback, bảng năng lực & tương thích Gemini (`fix/models-gemini-compat`) — `DONE`
- [x] **B1–B2:** Phát hiện cụt/tự viết tiếp & nâng cấp xuất PDF chuẩn Markdown/LaTeX (`fix/output-integrity-pdf`) — `DONE`
- [x] **C1–C5:** Chế độ soạn bài giảng từ tài liệu + Alembic `k1a8c5d39b07` (`fix/lecture-mode`) — `DONE`
- [x] **D:** Đánh giá thực nghiệm trên slide tổng hợp 2 bài × 2 model thật (`benchmarks/part_d_lecture_eval.json`) — `DONE`
- [x] **Final:** Cổng kiểm tra cuối (`pytest 68/68`, `tsc`, `next build`, `alembic`, baseline `+0.0 pp`), cập nhật docs & `benchmarks/LECTURE_MODEL_FIX_REPORT.md` — `DONE`

## DECISIONS
1. **A0 Live Findings:** `gemini-2.5-flash` chạy ngầm `gemini-3.5-flash-lite`; `gemini-2.5-pro` lỗi 404 NOT_FOUND; `gemini-2.0-flash` đã bị gỡ khỏi `ListModels`.
2. **A5 Gemini 3.x:** `google-genai == 3.3.0` & `langchain-google-genai == 4.5.0` đã qua 4/4 smoke test (kể cả 2-step tool calling giữ `thought_signature`); `gemini-3.5-flash-lite` bỏ qua `temperature` nên đặt `accepts_temperature=False`.
3. **B2 PDF Engine:** Chọn Chromium/Edge headless + KaTeX local từ `frontend/node_modules/katex/dist/` (0 phụ thuộc cài thêm, 22/22 công thức qua kiểm tra trực quan), fallback PyMuPDF `fitz.Story` khi không có trình duyệt.
4. **C2 DB & Security:** Tạo bảng `lecture_jobs` qua Alembic `k1a8c5d39b07` (đã chạy thật `upgrade → downgrade → upgrade` trên PostgreSQL 16), cô lập 2 user và chỉ cho phép tài liệu `APPROVED`.
