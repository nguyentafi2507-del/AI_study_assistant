# 📊 BÁO CÁO TỔNG KẾT: MODEL GEMINI MỚI, TOÀN VẸN ĐẦU RA, XUẤT PDF KATEX & CHẾ ĐỘ SOẠN BÀI GIẢNG — `benchmarks/LECTURE_MODEL_FIX_REPORT.md`

> **Nhánh tích hợp:** `integration/models-and-lecture` (**KHÔNG merge vào `main`**)  
> **Ngày hoàn tất:** `2026-12-09`  
> **Phân biệt sửa lỗi vs tính năng mới:**
> - **Sửa lỗi bật mặc định:** A1 ghi nhận meta mỗi lượt gọi (không lộ key/nội dung), A2 `ModelUnavailableError` tiếng Việt thân thiện, B1 phát hiện cụt kèm chú thích, B2 xuất PDF chuẩn Markdown + KaTeX + lọc chữ giao diện/U+2011/emoji + bọc lệnh LaTeX trần.
> - **Tính năng mới mặc định TẮT:** `DYNAMIC_MODEL_LIST_ENABLED=False`, `LLM_AUTO_FALLBACK=False`, `AUTO_CONTINUE_ON_TRUNCATION=False`, `LECTURE_MODE_ENABLED=False`, `LECTURE_NATIVE_PDF_ENABLED=False`.

---

## 1. Bảng trạng thái từng phần & Danh sách thay đổi

| Phần | Hạng mục | Trạng thái | Nhánh con | Tóm tắt kết quả |
|---|---|---|---|---|
| **A0** | Xác nhận thực trạng qua API thật | `DONE` | `integration/models-and-lecture` | Đã truy vấn 3 key Gemini (`ListModels`, 50 model), Groq (`/models`, 11 model), Ollama (`/api/tags`, 2 model); xác nhận `gemini-2.5-flash` chạy ngầm `gemini-3.5-flash-lite`, `gemini-2.5-pro` lỗi 404, `gemini-2.0-flash` đã bị gỡ. |
| **A1–A6** | Meta log, `ModelUnavailableError`, danh sách động, fallback, bảng năng lực & tương thích Gemini 3.x | `DONE` (đã merge) | `fix/models-gemini-compat` | `model_capabilities.py`, `GET /api/v1/llm/models`, `factory.py`, `gemini_provider.py`, `openai_provider.py`, `ollama_provider.py`, `study.py`. `pytest 5/5` + smoke test thật 5 model Gemini (`a5_gemini_smoke_test.json`). |
| **B1–B2** | Toàn vẹn đầu ra (phát hiện cụt/tự viết tiếp) & xuất PDF chuẩn Markdown + KaTeX | `DONE` (đã merge) | `fix/output-integrity-pdf` | `output_integrity.py`, nâng cấp `export_service.py` (Edge/Chromium headless + KaTeX local, fallback PyMuPDF Story), cập nhật `tools.py`. `pytest 6/6`, bộ **22/22 công thức** qua kiểm tra trực quan (`benchmarks/b2_pdf_formula_check_p1.png`). |
| **C1–C5** | Chế độ "Soạn bài giảng từ tài liệu" (khung prompt riêng, theo trang/Celery, kiểm chứng C3, PDF gốc C4, trang ít chữ C5) | `DONE` (đã merge) | `fix/lecture-mode` | `lecture_service.py`, `lecture_job.py`, migration `k1a8c5d39b07`, `lecture_tasks.py`, `api/v1/lecture.py`. Alembic chạy thật `upgrade → downgrade → upgrade` trên PostgreSQL 16. `pytest 6/6` (gồm test cô lập 2 user & chỉ tài liệu `APPROVED`). |
| **D** | Đánh giá thực nghiệm trên slide tổng hợp 2 bài (16 trang) × 2 model thật | `DONE` | `integration/models-and-lecture` | Chạy thật trên `groq:openai/gpt-oss-120b` (text) và `gemini:gemini-3.5-flash-lite` (C4 Native PDF); `groq:qwen/qwen3.8-27b` & `gemini-3.5-flash` (vòng 2) ghi nhận 429 thật (`part_d_lecture_eval.json`). **Ghi rõ: dùng slide tổng hợp, chưa có slide thật CS188.** |

### Migration DB mới (`k1a8c5d39b07_lecture_jobs.py` — đầu ra chạy thật trên PostgreSQL 16)
```text
INFO  [alembic.runtime.migration] Running upgrade j0f7b4c28a96 -> k1a8c5d39b07, add lecture_jobs table for Part C lecture generation mode
INFO  [alembic.runtime.migration] Running downgrade k1a8c5d39b07 -> j0f7b4c28a96, add lecture_jobs table for Part C lecture generation mode
INFO  [alembic.runtime.migration] Running upgrade j0f7b4c28a96 -> k1a8c5d39b07, add lecture_jobs table for Part C lecture generation mode
k1a8c5d39b07 (head)
```

---

## 2. Kết quả A0 — Thực trạng model qua API thật (`benchmarks/a0_models_audit.json`)

- **Gemini (3/3 key hoạt động, 50 model trả về từ `ListModels`):**
  - Gọi thật `gemini-2.5-flash` → HTTP `200`, nhưng **`modelVersion = "gemini-3.5-flash-lite"`** (xác nhận Google tự động định tuyến sang bản Lite).
  - Gọi thật `gemini-2.5-pro` → HTTP **`404 NOT_FOUND`**: *"This model models/gemini-2.5-pro is no longer available to new users. Please update your code to use models/gemini-3.8-flash..."*.
  - `gemini-2.0-flash` → **không còn tồn tại** trong `ListModels`.
  - Các model chat Gemini 3.x khả dụng thực tế (đều `inputTokenLimit = 1,048,576`, `outputTokenLimit = 65,536`, `thinking = True`): `gemini-3.8-flash`, `gemini-3.7-flash`, `gemini-3.6-flash`, `gemini-3.5-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-pro-preview`, `gemini-3.1-flash-lite`, `gemini-3-flash-preview`.
- **Groq (11 model hoạt động):** Cả 3 model trong menu tĩnh (`openai/gpt-oss-120b`, `qwen/qwen3.8-27b`, `openai/gpt-oss-20b`) đều hoạt động (`context_window = 131,072`).
- **Ollama local (`http://localhost:11434/api/tags`):** 2 model đã tải: `qwen3:8b`, `qwen3-embedding:0.6b` (`llama3` trong menu tĩnh chưa tải trên máy).

---

## 3. Kết quả A5 — Phiên bản thư viện & Smoke Test thật trên Gemini (`benchmarks/a5_gemini_smoke_test.json`)

- **Phiên bản thư viện đang cài (đã hỗ trợ Gemini 3.x + `thinking_level` + bảo toàn `thought_signature`):**
  - `google-genai == 3.3.0`
  - `langchain-google-genai == 4.5.0`
  - `langchain-core == 1.8.0`
  - `langgraph == 1.2.22`

| Model yêu cầu | `actual_model` (`modelVersion`) | (i) Plain text | (ii) Streaming | (iii) Structured JSON | (iv) Tool 2-step (`thought_signature`) | Thời gian | Ghi chú thực tế |
|---|---|---:|---:|---:|---:|---:|---|
| `gemini-3.8-flash` | `gemini-3.8-flash` | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | `521.86s` | Qua cả 4/4, thời gian lâu do thinking sâu mặc định |
| `gemini-3.5-flash` | `gemini-3.6-flash` | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | `12.27s` | Qua cả 4/4, nhanh; `modelVersion` trả về `gemini-3.6-flash` |
| `gemini-3.5-flash-lite` | `gemini-3.5-flash-lite` | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | `25.87s` | Qua cả 4/4; SDK cảnh báo model **bỏ qua `temperature`** → đã cập nhật `accepts_temperature=False` trong A6 |
| `gemini-2.5-flash` | `gemini-3.5-flash-lite` | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS | `7.90s` | Qua 4/4 nhưng thực chất chạy bản Lite |
| `gemini-2.5-pro` | — | ❌ FAIL (`404 NOT_FOUND`) | — | — | — | `0.41s` | Nhận diện `unavailable=True` → trả thông báo thân thiện A2 |

---

## 4. Kết quả B2 — Bộ kiểm thử 22 công thức PDF & Kiểm tra trực quan

- **Công cụ PDF được chọn (sau spike):** **Microsoft Edge / Chromium headless (`--headless=new --print-to-pdf`) + KaTeX local** (`frontend/node_modules/katex/dist/katex.min.css`, `katex.min.js`, `contrib/auto-render.min.js`) — 0 thư viện cần cài thêm, không cần mạng CDN, hỗ trợ đầy đủ Unicode tiếng Việt + font toán KaTeX; tự fallback sang PyMuPDF `fitz.Story` (đặt công thức vào khối mã sạch) khi môi trường không có trình duyệt.
- **Kết quả kiểm thử 22 công thức (`test_b2_twenty_plus_latex_formulas_pdf_export` + `benchmarks/b2_pdf_formula_check_p1.png`):**
  - **22/22 công thức hiển thị đúng** (0 công thức lỗi, 0 đè chữ, 0 vỡ ký tự): gồm `\left(...\right)`, `\underbrace{...}_{\text{sample}}`, `\max_{a'}`, `\sum_{i=1}^{n}`, `\frac{k}{n}`, `\text{...}`, `\hat{y}`, `\nabla_\theta`, `\epsilon` (từ `\epsilon‑greedy` ngoài `$`), `\gamma`, `\alpha`, `s'`, `\int_0^\infty`, `\sqrt{\sigma^2+\mu^2}`, `\arg\max_a`, `\frac{\partial L}{\partial \theta}`, `\mathbb{E}[R_t]`, `\mathcal{S} \times \mathcal{A}`, bảng chứa công thức, `####`, `>`, `---`.
  - **Test hồi quy 3 file PDF lỗi (`test_b2_regression_reproducing_three_broken_rl_pdfs`):** xác nhận không còn `####`, `$$`, `\left`, `\epsilon`, `Tải xuống PDF`, `Nếu bạn muốn lưu lại nội dung này`, U+2011 (`‑`), emoji vỡ, hay `[Demo Crawler](#)`.
  - Ảnh kiểm tra trực quan: `benchmarks/b2_pdf_formula_check_p1.png` và trang 1 bài giảng thật `benchmarks/part_d_lecture_sample_p1.png`.

---

## 5. Kết quả Phần D — Đánh giá thực nghiệm chế độ Soạn bài giảng (`benchmarks/part_d_lecture_eval.json`)

> **Lưu ý trung thực:** `benchmarks/real_docs/` chưa có `cs188-fa26-lec10.pdf` và `cs188-fa26-lec11.pdf` (slide gốc), nên Phần D chạy trên **bộ slide tổng hợp 2 file PDF (16 trang)** gồm trang nhiều chữ + công thức, 2 trang chỉ tiêu đề/video demo và 2 trang chỉ hình vẽ vector (`benchmarks/synthetic_slides/`). **Không kết luận về chất lượng trên slide thật CS188.**

| Cấu hình & Model | Thời gian | Độ phủ chủ đề (8 mục) | C5 phát hiện trang ít chữ | Công thức C3 (Xác minh / Chưa xác minh) | Trích dẫn trang (Hợp lệ / Chưa khớp) | Link giả loại bỏ | Kết luận cả 2 bài | PDF sạch (0 raw/UI/U+2011) | Token (vào / ra) · 429 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `groq:openai/gpt-oss-120b` (C2+C3+C5+B1) | `82.33s` | **3/8 (37.5%)** | **4/16** | `17 / 9` | `25 / 16` | `0` | ✅ Có | ✅ Sạch (18 tr.) | `4,127 / 12,529` · `0` lần 429 |
| `gemini:gemini-3.5-flash-lite` (C2+C3+**C4 Native PDF**+C5+B1) | `34.87s` | **6/8 (75.0%)** | **4/16** | `212 / 26` | `102 / 7` | `0` | ✅ Có | ✅ Sạch (13 tr.) | `12,460 / 10,047` · `0` lần 429 |
| `groq:qwen/qwen3.8-27b` (C2+C3+C5+B1) | — | `SKIPPED (429)` | — | — | — | — | — | — | Dừng ở phần 3 do `RateLimitError` |
| `gemini:gemini-3.5-flash` (lượt chạy trước) | — | `SKIPPED (429)` | — | — | — | — | — | ✅ Xem ảnh `part_d_lecture_sample_p1.png` | Chạm hạn mức ngày Free Tier (`20 req/day`, `retryDelay=5611s`); C4 tự fallback sang text mode khi gặp 429 |

- **Đọc thủ công các công thức gắn nhãn chưa xác minh (D.5–D.6):**
  - Không phát hiện công thức bịa đặt mâu thuẫn kiểu `γ^depth(s)` ở cả 2 model.
  - Phần lớn mục bị gắn nhãn chưa xác minh là **phép thay số trong ví dụ minh họa** (như `f(2.0, 5) = 2.0 + 1.0/5 = 2.2`, `Q(s,a) = (1 - 0.1) * 50 + 0.1 * 82 = 53.2`) hoặc dùng ký hiệu tương đương (`\delta` thay cho `difference` ở `gpt-oss-120b`).

---

## 6. Cổng kiểm tra cuối (toàn bộ cờ tính năng mới TẮT)

- `pytest tests/ -v`: **68 passed, 0 failed** (51 test cũ nguyên vẹn + 5 test Phần A + 6 test Phần B + 6 test Phần C; **0 test cũ bị sửa hay xóa**).
- `npx tsc --noEmit` & `npm run build` (`next build`): **0 lỗi** (biên dịch & tạo đủ 10/10 route tĩnh).
- Migration PostgreSQL 16 (`k1a8c5d39b07`): **đã chạy thật `upgrade → downgrade → upgrade`** sạch.
- Benchmark offline so `benchmarks/baseline.json`: **`+0.0 pp`** (`Hit@8 = 96.7%`, `MRR = 0.6944`, `0` câu đổi trạng thái).

---

## 7. Chưa kiểm chứng, Hạn chế & Cấu hình khuyến nghị

### Chưa kiểm chứng
- **Slide thật `cs188-fa26-lec10.pdf` & `cs188-fa26-lec11.pdf`** chưa được đặt vào `benchmarks/real_docs/`.
- **`groq:qwen/qwen3.8-27b`** và **`gemini-3.5-flash`** (đủ 4 phần) trong Phần D bị chạm hạn mức 429 Free Tier (20 req/ngày cho `gemini-3.6-flash` trên Gemini Free Tier).
- **Chạy PDF KaTeX bên trong Docker container Linux tối giản:** container hiện tại không có sẵn Chromium nên sẽ chạy fallback PyMuPDF Story (hiển thị công thức trong khối mã sạch); nếu muốn KaTeX đẹp trong Docker cần cài `chromium` vào Dockerfile (nên cân nhắc ở PR sau).

### Hạn chế
- Bộ kiểm chứng C3 phi-LLM hiện đánh dấu cả các phép tính thay số trong ví dụ minh họa là `[chưa xác minh với tài liệu]` (tăng tỷ lệ gắn nhãn thận trọng, nhưng đảm bảo không lọt công thức bịa).
- Trong môi trường không cài `langchain-openai` (chỉ có `openai` SDK), Groq chạy qua `OpenAIProvider` hoạt động bình thường nhưng `build_chat_model("groq")` cần gói `langchain-openai`.

### Cấu hình khuyến nghị (cho con người quyết khi mở cờ)
- **Nên giữ bật mặc định (đã là bugfix):** A1 meta log, A2 `ModelUnavailableError`, B1 cảnh báo cụt, B2 xuất PDF KaTeX.
- **Nên bật trong `.env` khi triển khai thực tế:** `DYNAMIC_MODEL_LIST_ENABLED=true` (ẩn model đã ngừng như `gemini-2.0-flash` và tự cập nhật giới hạn token), `LLM_AUTO_FALLBACK=true` kèm `LLM_FALLBACK_MODELS=gemini:gemini-3.5-flash,groq:openai/gpt-oss-120b`, và `LECTURE_MODE_ENABLED=true` khi cần soạn bài giảng dài.
- **Cẩn trọng trước khi bật:** `LECTURE_NATIVE_PDF_ENABLED=false` (chỉ bật khi người dùng chấp nhận gửi PDF nguyên bản lên cloud) và `AUTO_CONTINUE_ON_TRUNCATION=false` trên gói Gemini Free Tier (vì mỗi lượt viết tiếp tốn thêm request trong hạn mức 20 req/ngày).
