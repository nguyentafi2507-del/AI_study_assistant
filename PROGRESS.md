# PROGRESS — `integration/models-and-lecture`

> Thực thi theo `MOON_MODELS_AND_LECTURE_PROMPT.md` trên nhánh `integration/models-and-lecture` (KHÔNG merge vào `main`).

## Trạng thái từng phần
- [x] **A0:** Xác nhận thực trạng qua API thật (`benchmarks/a0_models_audit.json`) — `DONE`
- [ ] **A1–A6:** Meta logging, `ModelUnavailableError`, danh sách động, fallback, bảng năng lực & tương thích Gemini (`fix/models-gemini-compat`)
- [ ] **B1–B2:** Phát hiện cụt/tự viết tiếp & nâng cấp xuất PDF chuẩn Markdown/LaTeX (`fix/output-integrity-pdf`)
- [ ] **C1–C5:** Chế độ soạn bài giảng từ tài liệu (`fix/lecture-mode`)
- [ ] **D:** Đánh giá thực nghiệm trên slide tổng hợp/thật & kiểm chứng PDF
- [ ] **Final:** Cổng kiểm tra cuối (`pytest`, `tsc`, `next build`, baseline), cập nhật docs & `benchmarks/LECTURE_MODEL_FIX_REPORT.md`

## DECISIONS
1. **A0 Live Findings:**
   - `gemini-2.5-flash` trả 200 nhưng `modelVersion = "gemini-3.5-flash-lite"` (chuyển ngầm sang bản Lite).
   - `gemini-2.5-pro` trả 404 NOT_FOUND (`no longer available to new users`), gợi ý `gemini-3.8-flash`.
   - `gemini-2.0-flash` không còn trong ListModels.
   - Groq có 11 model thật (cả 3 model trong menu tĩnh đều hoạt động).
2. **SDK Gemini:** Đã có sẵn `google-genai == 3.3.0` và `langchain-google-genai == 4.5.0` trong `.venv` (hỗ trợ Gemini 3.x + `thinking_level` + `thought_signature` qua LangChain message preservation).
3. **PDF Renderer (B2 Spike):** Ưu tiên thử nghiệm **Microsoft Edge headless (`--headless --print-to-pdf`) + KaTeX local từ `frontend/node_modules/katex/dist/`** (0 phụ thuộc cài thêm, hỗ trợ đầy đủ Unicode tiếng Việt + KaTeX chuẩn sách giáo khoa), có fallback an toàn về PyMuPDF `fitz.Story` đã nâng cấp HTML Markdown + nhúng công thức dạng khối mã rõ ràng nếu không tìm thấy trình duyệt Chromium/Edge (ví dụ trong container Docker tối giản).
4. **C2 Background Job & DB:** Lưu metadata/tiến độ tác vụ soạn bài giảng qua Alembic migration mới `lecture_jobs` (chạy thật `upgrade → downgrade → upgrade` trên PostgreSQL 16), có cô lập `user_id` nghiêm ngặt.
