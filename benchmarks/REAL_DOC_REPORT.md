# 🔍 BÁO CÁO CHẨN ĐOÁN & CHẤT LƯỢNG ĐỌC TÀI LIỆU THẬT — `benchmarks/REAL_DOC_REPORT.md`

> **Nhánh tích hợp:** `integration/real-doc-quality` (**KHÔNG merge vào `main`**)  
> **Ngày hoàn tất:** `2026-12-08`  
> **Cờ mới mặc định:** **100% TẮT / RỖNG** (`RAG_LOG_PROMPT_STATS=False`, `OLLAMA_NUM_CTX=None`, `RAG_WARN_PROMPT_TRUNCATION=False`)

---

## 1. Cấu hình thực tế đo tại Bước 0 (KHÔNG đoán)

| Thành phần | Giá trị đo thật | Nguồn kiểm chứng |
|---|---|---|
| **LLM Local (Ollama)** | `qwen3:8b` (`context_length` tối đa `40960`) | `POST http://localhost:11434/api/show` |
| **`num_ctx` hiệu lực thực tế của Ollama** | **`4096`** (chưa đặt `OLLAMA_NUM_CTX`) | `GET http://localhost:11434/api/ps` sau 1 lượt generate |
| **Embedding & Vector DB** | `qwen3-embedding:0.6b` (1024-dim) · Qdrant (`localhost:6333`) | `backend/app/config.py`, Qdrant `/readyz` (`200`) |
| **PDF Extractor hiện tại** | PyMuPDF (`fitz`) + `find_tables().to_markdown()` + Tesseract OCR (`vie+eng`) | `backend/app/core/document_extractor.py` |
| **Chunking hiện tại** | `RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=150)` | `backend/app/tasks/document_tasks.py:226-227` |
| **`RAG_CONTEXT_TOP_K`** | `8` (tắt reorder mặc định) | `backend/app/config.py` |
| **Đầu vào tài liệu thật từ con người** | `benchmarks/real_docs/`: **chưa có** · `benchmarks/real_questions.json`: **chưa có** | Kiểm tra hệ thống tệp ở Bước 0 |

> **Tuân thủ Mục 2:** Do chưa có `benchmarks/real_docs/` và `benchmarks/real_questions.json`, hệ thống **tuyệt đối không tự bịa câu hỏi/đáp án cho tài liệu thật**. Đã hoàn tất **Bước 1**, **Bước 2**, tạo file mẫu có hướng dẫn điền **`benchmarks/real_questions.template.json`**, và đánh dấu **Bước 3–6** là `SKIPPED (chưa có tài liệu/câu hỏi thật)`.

---

## 2. Bảng trạng thái từng bước & quyết định

| Bước | Hạng mục | Trạng thái | Nhánh | Kết quả / Quyết định |
|---:|---|---|---|---|
| 0 | Chuẩn bị, đo cấu hình thật & kiểm tra `real_docs/` | `DONE` | `integration/real-doc-quality` | Phát hiện `num_ctx` hiệu lực Ollama = **`4096`**. Tạo `benchmarks/real_questions.template.json`. |
| 1 | Công cụ chẩn đoán từng tầng `tools/diagnose_rag.py` | `DONE` (đã merge) | `rag/1-diagnose-rag` | Chẩn đoán đủ 5 tầng (`EXTRACT_FAIL` → `CHUNK_SPLIT` → `RETRIEVE_MISS`/`RETRIEVE_LOW` → `PROMPT_TRUNCATED` → `GENERATION_FAIL`), cô lập user, chỉ đọc `APPROVED`, ẩn nội dung mặc định (`--show-text` tắt). `pytest 4/4` qua. |
| 2 | Ghi nhận prompt & `OLLAMA_NUM_CTX` | `DONE` (đã merge) | `rag/2-prompt-numctx` | Thêm `RAG_LOG_PROMPT_STATS`, `OLLAMA_NUM_CTX`, `RAG_WARN_PROMPT_TRUNCATION` (đều tắt/rỗng mặc định). Đo trên 10 câu Benchmark v3: với chunk thực tế `800` ký tự + Agent prompt, **10/10 câu bị `PROMPT_TRUNCATED` ở `num_ctx=4096` → giảm còn 0/10 câu ở `OLLAMA_NUM_CTX=8192`**. `pytest 4/4` qua. |
| 3 | Đo baseline từng tầng trên tài liệu thật | `SKIPPED (chưa có tài liệu/câu hỏi thật)` | — | Chờ người dùng đặt PDF vào `benchmarks/real_docs/` và điền `benchmarks/real_questions.json`. |
| 4 | Cải thiện trích xuất PDF (`pymupdf4llm`/`docling`, `EXTRACT_CLEANUP`, preview) | `SKIPPED (chưa có tài liệu/câu hỏi thật)` | — | Chỉ làm khi Bước 3 ghi nhận `EXTRACT_FAIL` đáng kể trên tài liệu thật. |
| 5 | Cải thiện chia chunk (`structural`, `CHUNK_CONTEXT_PREFIX`, `RAG_NEIGHBOR_EXPAND`) | `SKIPPED (chưa có tài liệu/câu hỏi thật)` | — | Chỉ làm khi Bước 3 ghi nhận `CHUNK_SPLIT` hoặc `RETRIEVE_*` đáng kể trên tài liệu thật. |
| 6 | Cải thiện truy xuất (`QUERY_REWRITE_ENABLED`, so sánh embedding) | `SKIPPED (chưa có tài liệu/câu hỏi thật)` | — | Chỉ làm theo số liệu Bước 3 và khi có `real_followups.json`. |
| 7 | Kiểm tra cuối, cập nhật tài liệu & báo cáo | `DONE` | `integration/real-doc-quality` | `pytest 49/49`, `tsc 0 lỗi`, offline baseline `+0.0 pp`. |

---

## 3. Chi tiết kết quả Bước 2 — Phát hiện cắt ngầm prompt ở `num_ctx=4096` (`benchmarks/step2_prompt_truncation_eval.json`)

*(Lưu ý trung thực: chạy trên 10 câu đại diện từ **Benchmark v3** vì chưa có `benchmarks/real_docs/`.)*

| Kịch bản đo (10 câu: `ml_01`, `ml_05`, `ml_v3_01`, `ml_v3_09`, `math_01`, `math_05`, `math_v3_01`, `sys_01`, `sys_06`, `sys_v3_01`) | Token prompt TB | `PROMPT_TRUNCATED` ở `num_ctx=4096` | `PROMPT_TRUNCATED` ở `OLLAMA_NUM_CTX=8192` | Câu hết bị cắt khi đặt `8192` |
|---|---:|---:|---:|---|
| Prompt Agent + top-8 chunk ngắn Benchmark v3 (~200–350 ký tự) | `3628.2` | **0/10** | **0/10** | `[]` *(đây là lý do benchmark tự sinh không lộ lỗi)* |
| **Prompt Agent + top-8 chunk dài `800` ký tự** (đúng `chunk_size=800` của `document_tasks.py` trên PDF thật) | **`5113.4`** | **10/10** | **0/10** | **10/10 câu:** `ml_01`, `ml_05`, `ml_v3_01`, `ml_v3_09`, `math_01`, `math_05`, `math_v3_01`, `sys_01`, `sys_06`, `sys_v3_01` |

---

## 4. Danh sách file thêm/sửa & cờ mới

- **File thêm mới:**
  - `tools/diagnose_rag.py` — CLI + module chẩn đoán 5 tầng RAG (cô lập `user_id`, chỉ đọc tài liệu `APPROVED`, mặc định ẩn nội dung tài liệu).
  - `backend/app/ai/prompt_stats.py` — ước lượng token prompt, đo `effective_num_ctx`, log thống kê an toàn không lộ nội dung.
  - `backend/tests/test_diagnose_rag.py` — 4 unit test (`EXTRACT_FAIL`, `CHUNK_SPLIT`, `PROMPT_TRUNCATED`, ẩn text mặc định & cô lập 2 user).
  - `backend/tests/test_prompt_stats.py` — 4 unit test (cờ mặc định tắt, truyền `OLLAMA_NUM_CTX`, log không rò nội dung, chịu lỗi fallback).
  - `benchmarks/real_questions.template.json` — file mẫu có hướng dẫn điền bộ câu hỏi tài liệu thật.
  - `benchmarks/eval_step2_prompt_truncation.py`, `benchmarks/step2_prompt_truncation_eval.json`, `benchmarks/REAL_DOC_REPORT.md`.
- **File chỉnh sửa:**
  - `backend/app/config.py`, `.env.example` — thêm `RAG_LOG_PROMPT_STATS=False`, `OLLAMA_NUM_CTX=None`, `RAG_WARN_PROMPT_TRUNCATION=False`.
  - `backend/app/ai/ollama_provider.py`, `backend/app/ai/factory.py` — truyền `num_ctx` vào Ollama khi `OLLAMA_NUM_CTX` được cấu hình.
  - `backend/app/api/v1/study.py` — gọi `safe_inspect_prompt_stats` cuối stream và phát SSE tương thích ngược `prompt_truncation_warning` khi `RAG_WARN_PROMPT_TRUNCATION=True` và prompt vượt `num_ctx`.
  - `PROGRESS.md`, `ROADMAP.md`, `STRUCTURE.md`, `WORKFLOW.md`.
- **Migration mới:** Không có (giữ nguyên head `j0f7b4c28a96`).

---

## 5. Kết quả kiểm tra cuối (mọi cờ mới TẮT)

- `pytest tests/ -v`: **49 passed, 0 failed** (41 test cũ nguyên vẹn = 40 test tại cuối `integration/papers-final` `151b6ba` + 1 test `test_bkt_embedding_label_verification_and_fault_tolerance` thêm ở `fix/papers-followup` `a42c9c6`, cộng thêm 4 test `test_diagnose_rag.py` + 4 test `test_prompt_stats.py`; sau `fix/numctx-followup` tổng là **51 passed** với 0 test cũ bị sửa/xóa).
- `npx tsc --noEmit`: **0 lỗi**.
- Offline benchmark cũ so `benchmarks/baseline.json`: **`+0.0 pp`** (0 câu đổi trạng thái; Hit@8=96.7%, MRR=0.6944).

---

## 6. Chưa kiểm chứng & Hạn chế

- **Chưa kiểm chứng trên tài liệu PDF thật của người dùng** (hai cột, bảng phức tạp, công thức toán học trong PDF, ảnh scan OCR) vì chưa có `benchmarks/real_docs/` và `benchmarks/real_questions.json`.
- Các tầng trích xuất (`pymupdf4llm`/`docling`), chia chunk có cấu trúc (`structural` + `RAG_NEIGHBOR_EXPAND`) và viết lại truy vấn hội thoại (`QUERY_REWRITE_ENABLED`) **chưa triển khai** để tránh tối ưu mù trước khi có bảng tầng lỗi đầu tiên từ tài liệu thật (Bước 3).

---

## 7. Cấu hình khuyến nghị & Hướng dẫn bước tiếp theo

- **Mặc định giữ nguyên:** Toàn bộ cờ mới vẫn **TẮT / rỗng** (`RAG_LOG_PROMPT_STATS=false`, `OLLAMA_NUM_CTX=`, `RAG_WARN_PROMPT_TRUNCATION=false`).
- **Khuyến nghị khi chạy Ollama local trên tài liệu dài:** Đặt `OLLAMA_NUM_CTX=8192` và `RAG_LOG_PROMPT_STATS=true` trong `.env` để loại bỏ tình trạng cắt ngầm prompt ở mặc định `4096` của Ollama.
- **Để chạy tiếp Bước 3–6 trên tài liệu thật:**
  1. Đặt ≥ 3 file PDF/tài liệu thật vào `benchmarks/real_docs/`.
  2. Sao chép `benchmarks/real_questions.template.json` thành `benchmarks/real_questions.json` và điền 20–30 câu hỏi thật.
  3. Chạy `python tools/diagnose_rag.py --user-id <USER_UUID> --workspace-id <WS_UUID> --questions-file benchmarks/real_questions.json` để xác định chính xác tầng lỗi đầu tiên trước khi bật cải tiến ở Bước 4–6.
