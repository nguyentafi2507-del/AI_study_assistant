# Báo cáo: Xử lý ảnh/tệp đính kèm, Giải đề, Câu trả lời mượt, Giới hạn chủ đề & Chịu tải

> Nhánh thực hiện: `integration/attach-scope-load` (tách từ `integration/memory-lecture-speed`).  
> Ngày chạy: 2026-12-09. Mọi cờ tính năng mới mặc định **TẮT** (`MOON_PROFILE=safe`); **không merge vào `main`**.

---

## 1. Nguyên nhân thật của cuộc trò chuyện lỗi (Phần A & 0.5)

Chẩn đoán bằng công cụ chỉ-đọc `tools/diagnose_attachment.py --reproduce-scenarios` trên kịch bản `@de-thi-ki-2-lop-9-mon-toan-2023-ntt-result.jpg` + *"giải và xuất lời giải chi tiết ra file pdf"*:

| Kịch bản mẫu | `first_failing_step` | Kết luận |
|---|---|---|
| Tệp đang chờ duyệt (`PENDING`) | `STEP2_AWAITING_APPROVAL` | Approval Gate chặn khỏi `authorized_document_ids`; backend cũ không báo lý do tất định nên LLM tự đoán "không có nội dung". |
| Tệp bị từ chối (`REJECTED`) | `STEP2_DOCUMENT_REJECTED` | Bị loại khỏi phạm vi truy xuất. |
| Ảnh đã duyệt nhưng OCR rỗng (`VISION_INPUT_ENABLED=False`) | `STEP3_OCR_EMPTY_NO_VISION_PATH` | Chỉ có đường OCR → chunk → RAG, không có đường truyền ảnh gốc. |
| Model chỉ-văn-bản (`ollama:qwen3:8b`, `supports_vision=False`) | `STEP6_TEXT_ONLY_MODEL_AND_EMPTY_OCR` | Model không hỗ trợ ảnh; Planner cũng không thấy siêu dữ liệu tệp đính kèm. |

**So sánh `safe` vs `recommended` (chỉ bật cờ đợt trước)**:
- Ngay cả khi bật các cờ đợt trước (`M1–M4`, `E1–E2`, `P2`, `P4`), lỗi `@ảnh đề thi` **vẫn xảy ra** vì thiếu: (1) kiểm tra trạng thái tệp tất định B1, (2) đường ảnh gốc + đồng ý B3/B4, (3) Intent Router / Leak Filter D1–D4. Do đó toàn bộ Phần B–D đều cần thiết.

---

## 2. Trạng thái từng phần

| Phần | Hạng mục | Trạng thái | Ghi chú |
|---|---|---|---|
| **0.5** | Hồ sơ cấu hình `safe`/`recommended` + `scripts/apply_profile.py` | **DONE** | `config/profiles.json`, biến `.env` luôn ghi đè hồ sơ; không tự bật `LECTURE_PARALLELISM=2` chưa đo 429 thật |
| **A** | `tools/diagnose_attachment.py` | **DONE** | Chỉ đọc, ẩn nội dung mặc định, chẩn đoán 7 bước & `first_failing_step` |
| **B1–B5** | `attachment_service.py`, `supports_vision`, đồng ý B4 (`vision_consents`), B5 OCR scorer | **DONE** | B1 bật mặc định (sửa lỗi thuần túy); B2/B3/B5 sau cờ mặc định TẮT; cô lập 2 user |
| **C** | `exam_solver_service.py` + `exam_jobs` (`EXAM_SOLVER_ENABLED`) | **DONE** | Phiên âm JSON, giải độc lập, kiểm chứng **SymPy** (`đã kiểm tra bằng máy`/`không kiểm tra được`/`không khớp`, retry ≤ 1, không `eval`), xuất PDF |
| **D1–D5** | `answer_contract.py` + tích hợp `graph.py` | **DONE** | Intent Router 10 ý định, Planner thấy tệp đính kèm, Leak Filter D4, lỗi thân thiện D5 |
| **E** | `scope_guard.py` + `scope_feedbacks` (`SCOPE_GUARD_MODE`) | **DONE** | Chuỗi 4 bước ít LLM nhất, fail-open khi timeout, 2 lớp bảo vệ, đánh giá 80 câu tiếng Việt |
| **F0–F6** | `load_resilience.py`, `benchmarks/mock_llm/`, `run_load_bench.py`, `/ready`, `/metrics/light`, DB pool & Celery queues | **DONE** | Đo trước/sau 1→100 đồng thời, 0 rò rỉ luồng khi ngắt kết nối |

---

## 3. Migration & Danh sách cờ mới

### Alembic Migration (`m3c0e7f51d29_vision_consent_scope_feedback_exam.py`)
Chạy thực tế trên PostgreSQL (`ai_study_assistant-postgres-1`):
- `alembic upgrade head` (`l2b9d6e40c18 -> m3c0e7f51d29`): **PASS**
- `alembic downgrade -1` (`m3c0e7f51d29 -> l2b9d6e40c18`): **PASS**
- `alembic upgrade head` (`l2b9d6e40c18 -> m3c0e7f51d29`): **PASS**

### Cờ mới (mặc định TẮT / `off` / `safe`)
- `MOON_PROFILE=safe` (`safe` | `recommended`)
- `ATTACHMENT_USE_ONCE_ENABLED=False`
- `VISION_INPUT_ENABLED=False`
- `VISION_OCR_ENABLED=False`
- `EXAM_SOLVER_ENABLED=False`
- `INTENT_ROUTER_ENABLED=False`
- `FORCED_STEPS_ENABLED=False`
- `ANSWER_LEAK_FILTER_ENABLED=False`
- `SCOPE_GUARD_MODE=off` (`off` | `study` | `workspace`)
- `LLM_RATE_LIMITER_ENABLED=False`
- `LOAD_CONTROLS_ENABLED=False`
- `LOAD_SHEDDING_ENABLED=False`

---

## 4. Kết quả kiểm thử T1–T6

### T1 (Hồi quy `@ảnh đề thi`)
- Kiểm thử đủ 5 trạng thái (`AWAITING_APPROVAL`, `REJECTED`, `MODEL_NO_VISION`, `VISION_CONSENT_REQUIRED`, `OK_USE_ONCE`): 100% trả thông báo tất định tiếng Việt kèm hành động gợi ý, 0 câu "không thể truy cập" mơ hồ, 0 nhắc tên công cụ, cô lập 2 user (User 2 không dùng được tệp chờ duyệt hay thừa hưởng đồng ý vision của User 1).

### T2 (Đề Toán lớp 9 tổng hợp — *dữ liệu tổng hợp, không kết luận về đề thật*)
- 4 câu (phương trình bậc 2, hệ phương trình bậc nhất 2 ẩn, tính giá trị biểu thức, hình học đường tròn có hình vẽ) dựng ảnh bằng Pillow, đáp án kiểm chứng bằng **SymPy**:
  - Câu 1 cố tình trả sai lần 1 (`[1, 6]`) → SymPy báo `không khớp` → retry đúng 1 lần → `[2, 3]` (`đã kiểm tra bằng máy`).
  - Tổng hợp: `verified = 3`, `unverifiable = 1` (câu hình vẽ gắn nhãn `[cần hình gốc]`), `mismatch = 0`; xuất PDF hợp lệ (> 1 KB).

### T3 (Hợp đồng câu trả lời — 30 lượt)
- 30/30 lượt định tuyến đúng ý định (`chat_study`, `solve_problem`, `solve_exam_from_attachment`, `lecture`, `export_request`, `study_tools`, `attachment_question`, `meta_help`).
- Bộ lọc D4 bắt đủ 4/4 nhóm vi phạm trên câu trả lời lỗi Mục 0 (`leaked_tool_names`, `asked_user_to_provide_existing_attachment`, `fabricated_example_instead_of_real_exam`, `unnecessary_trailing_offer`); sau lọc còn **0** tên công cụ nội bộ.

### T4 (Giới hạn chủ đề — 80 câu tiếng Việt: 30 tập chỉnh + 50 tập kiểm độc lập)
- Trên 50 câu tập kiểm (35 trong chủ đề + 15 ngoài chủ đề):
  - Tỷ lệ từ chối nhầm câu trong chủ đề: **0/35 (0.0%)** (đạt mục tiêu ≤ 2%).
  - Tỷ lệ lọt câu ngoài chủ đề: **0/15 (0.0%)** (chặn cả 4/4 câu cố vượt rào / prompt injection).
  - Kiểm tra fail-open khi bộ phân loại LLM timeout: **PASS** (`stage=fail_open`, `in_scope=True`).

### T5 (Chịu tải F0 — đo trên `MockLLMServer` cục bộ cho logic hệ thống, `benchmarks/load_baseline.json`)

| Mức đồng thời | Chế độ | OK | Controlled 429/503 | Unhandled 429/5xx/Timeout | Tỷ lệ lỗi chưa kiểm soát | Peak Backend Concurrency | Rò rỉ luồng sau ngắt |
|---:|---|---:|---:|---:|---:|---:|---:|
| 25 | Baseline (TẮT) | 21 | 0 | 1 | 4.0% | 25 | 0 |
| 25 | Controls (BẬT) | 21 | 0 | 1 | 4.0% | 25 | 0 |
| **50** | Baseline (TẮT) | 31 | 0 | **14** (12×429, 2×TO) | **28.0%** | 50 | 0 |
| **50** | Controls (BẬT) | 20 | 25 | **2** (0×429, 2×TO) | **4.0%** | **25** | 0 |
| **100** | Baseline (TẮT) | 60 | 0 | **35** (33×429, 2×5xx) | **35.0%** | 100 | 0 |
| **100** | Controls (BẬT) | 20 | 75 | **3** (2×429, 1×5xx) | **3.0%** | **25** | 0 |

- **Điểm gãy trước khi sửa**: > 25 kết nối đồng thời, tỷ lệ lỗi 429/5xx chưa kiểm soát tăng vọt từ 4% lên **28% (ở 50)** và **35% (ở 100)**.
- **Sau khi bật F1/F2/F5**: tải backend giữ trần ổn định ở 25, lỗi chưa kiểm soát giảm xuống **3–4%**, phần vượt trần trả `429`/`503` có `Retry-After` thân thiện, **0 rò rỉ luồng** khi 10% client ngắt kết nối giữa chừng.

### T6 (Không hồi quy)
- `pytest` toàn bộ: **86/86 passed** (gồm 80 test cũ + 6 bộ test mới trong `test_attach_scope_load.py`, chạy trên `MOON_PROFILE=safe`).
- Frontend `npx tsc --noEmit` & `next build`: **PASS**, panel "Quá trình suy nghĩ" không hồi quy.

---

## 5. Chưa kiểm chứng & Hạn chế
- **Đề thi ảnh thật (`benchmarks/real_exams/`)**: chưa có ảnh chụp đề thật kèm `answers.json`, nên T2 đánh giá trên đề Toán lớp 9 tổng hợp dựng bằng Pillow; không suy rộng kết luận độ chính xác OCR cho ảnh chụp tay/nghiêng ngoài thực tế.
- **Đo tải trên nhà cung cấp LLM thật**: bảng T5 đo trên `MockLLMServer` cục bộ để kiểm chứng logic chịu tải & chống rò rỉ (không tạo tải lớn lên API thật); độ trễ và hạn mức 429 thực tế phụ thuộc từng gói API key.
- **Tesseract vs Vision OCR live**: B5 đã có cơ chế chấm điểm & chọn bản tốt hơn, nhưng so sánh thực tế trên ≥ 2 model nhìn ảnh thật cần chạy khi có ảnh đề thật trong `benchmarks/real_exams/`.

---

## 6. Hồ sơ `recommended` đề xuất & Cờ chưa nên bật mặc định
- **Hồ sơ `recommended`** (xem chi tiết lý do từng cờ trong `config/profiles.json`, xem diff bằng `python scripts/apply_profile.py recommended`):
  `HISTORY_TOKEN_BUDGET_ENABLED`, `REPLY_TO_CONTEXT_ENABLED`, `EXPORT_BY_MESSAGE_ID_ENABLED`, `AUTO_EXPORT_ON_EXPLICIT_INTENT`, `EXTRACT_SYMBOL_FONT_FIX`, `LECTURE_GLOSSARY_ENABLED`, `LECTURE_CACHE_ENABLED`, `LECTURE_TOKEN_SAVING_ENABLED`, `INTENT_ROUTER_ENABLED`, `FORCED_STEPS_ENABLED`, `ANSWER_LEAK_FILTER_ENABLED`, `LOAD_CONTROLS_ENABLED`.
- **Chưa nên bật trong `recommended`**:
  - `LECTURE_PARALLELISM > 1`: chưa đo 429 trên API thật với slide thật.
  - `VISION_INPUT_ENABLED` / `VISION_OCR_ENABLED`: chỉ bật khi người dùng chấp nhận gửi ảnh ra nhà cung cấp đám mây (cần đồng ý B4).
  - `SCOPE_GUARD_MODE=study|workspace`: chỉ bật khi người dùng xác nhận muốn giới hạn chủ đề trò chuyện.
