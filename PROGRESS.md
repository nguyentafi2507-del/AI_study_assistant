# 📋 PROGRESS — Moon Real Document Quality (`integration/real-doc-quality`)

> **Nhánh tích hợp:** `integration/real-doc-quality` (**KHÔNG merge vào `main`**)  
> **Cấu hình đo thật tại Bước 0:**
> - **LLM Local (Ollama):** `qwen3:8b` — max model context `40960`, **`num_ctx` hiệu lực thực tế đo qua `/api/ps` = `4096`** (chưa đặt `OLLAMA_NUM_CTX`).
> - **Embedding:** `qwen3-embedding:0.6b` (`EMBEDDING_DIM = 1024`), Qdrant (`http://localhost:6333`).
> - **PDF Extractor:** PyMuPDF (`fitz`) + `find_tables().to_markdown()` + Tesseract OCR fallback (`vie+eng`).
> - **Chunking:** `RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=150)`.
> - **`RAG_CONTEXT_TOP_K`:** `8`.
> - **Đầu vào từ con người:** `benchmarks/real_docs/` (**chưa có**), `benchmarks/real_questions.json` (**chưa có**) → đã tạo file mẫu hướng dẫn `benchmarks/real_questions.template.json`, các Bước 3–6 đánh dấu `SKIPPED (chưa có tài liệu/câu hỏi thật)` theo đúng mục 2.

---

## Bảng trạng thái từng bước

| Bước | Hạng mục | Trạng thái | Nhánh | Kết quả / Quyết định |
|---:|---|---|---|---|
| 0 | Chuẩn bị, nhánh tích hợp, đo `num_ctx` thật & kiểm tra `real_docs/` | `DONE` | `integration/real-doc-quality` | Ollama `num_ctx` hiệu lực = **4096**; `real_docs/` & `real_questions.json` chưa có → tạo `real_questions.template.json`; offline baseline `+0.0 pp`. |
| 1 | Công cụ chẩn đoán từng tầng (`tools/diagnose_rag.py`) + unit tests | `DONE` | `rag/1-diagnose-rag` | Chẩn đoán đủ 5 tầng (`EXTRACT_FAIL` → `CHUNK_SPLIT` → `RETRIEVE_*` → `PROMPT_TRUNCATED` → `GENERATION_FAIL`), cô lập user, ẩn text mặc định. `pytest 4/4` qua. |
| 2 | Ghi nhận prompt & `OLLAMA_NUM_CTX` (`RAG_LOG_PROMPT_STATS`, `RAG_WARN_PROMPT_TRUNCATION`) + đo truncation | `DONE` | `rag/2-prompt-numctx` | Trên 10 câu Benchmark v3 với chunk thực tế 800 ký tự: **10/10 câu bị `PROMPT_TRUNCATED` ở `num_ctx=4096` → 0/10 ở `8192`**. `pytest 4/4` qua. |
| 3 | Baseline từng tầng trên tài liệu thật (`real_docs/` + `real_questions.json`) | `SKIPPED (chưa có tài liệu/câu hỏi thật)` | — | Chờ người dùng bổ sung `benchmarks/real_docs/` & `benchmarks/real_questions.json` (không bịa dữ liệu thật). |
| 4 | Cải thiện trích xuất PDF (`PDF_EXTRACTOR`, `EXTRACT_CLEANUP`, `EXTRACTION_PREVIEW_ENABLED`) | `SKIPPED (chưa có tài liệu/câu hỏi thật)` | — | Phụ thuộc số đo `EXTRACT_FAIL` ở Bước 3. |
| 5 | Cải thiện chia chunk (`CHUNKER_MODE`, `CHUNK_CONTEXT_PREFIX`, `RAG_NEIGHBOR_EXPAND`) | `SKIPPED (chưa có tài liệu/câu hỏi thật)` | — | Phụ thuộc số đo `CHUNK_SPLIT` / `RETRIEVE_*` ở Bước 3. |
| 6 | Cải thiện truy xuất (`QUERY_REWRITE_ENABLED`, so sánh embedding) | `SKIPPED (chưa có tài liệu/câu hỏi thật)` | — | Phụ thuộc số đo Bước 3 và `real_followups.json`. |
| 7 | Kiểm tra cuối (mọi cờ TẮT), cập nhật tài liệu & `benchmarks/REAL_DOC_REPORT.md` | `DONE` | `integration/real-doc-quality` | `pytest 49/49`, `tsc 0`, offline baseline `+0.0 pp`. Hoàn tất `benchmarks/REAL_DOC_REPORT.md`. |

---

## DECISIONS

- **D0:** `benchmarks/real_docs/` và `benchmarks/real_questions.json` chưa tồn tại → tuân thủ tuyệt đối Mục 2: thực hiện trọn vẹn **Bước 1**, **Bước 2**, tạo `benchmarks/real_questions.template.json`, và đánh dấu **Bước 3–6** là `SKIPPED (chưa có tài liệu/câu hỏi thật)` (tuyệt đối không bịa câu hỏi/đáp án giả làm tài liệu thật).
- **D0.1:** Mọi cờ mới (`RAG_LOG_PROMPT_STATS`, `OLLAMA_NUM_CTX`, `RAG_WARN_PROMPT_TRUNCATION`) mặc định **TẮT / rỗng** để giữ nguyên 100% hành vi hiện tại.
