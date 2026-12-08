# 📋 BÁO CÁO XỬ LÝ 5 ĐIỂM TỒN ĐỌNG — `benchmarks/FOLLOWUP_REPORT.md`

> **Nhánh làm việc:** `fix/papers-followup` (tách từ `integration/papers-final`, **KHÔNG merge vào `main`**)  
> **Ngày thực hiện:** `2026-12-08`  
> **Môi trường đo thật:** Docker PostgreSQL 16 + Redis 7 + Qdrant (`localhost:6333`) + Ollama (`qwen3-embedding:0.6b` + `qwen3:8b`)  
> **Feature flags mặc định:** **TẤT CẢ TẮT** (`BKT_ENABLED=False`, `SELF_RAG_GROUNDING_CHECK=False`, `RAG_CONTEXT_REORDER=False`, `RERANKER_MODE=rule`, `SELF_RAG_RELEVANCE_GRADING=False`, `GRAPHRAG_LITE_ENABLED=False`).

---

## Tổng quan trạng thái 5 điểm

| Điểm | Hạng mục | Trạng thái | Tóm tắt kết quả thật |
|---:|---|---|---|
| 1 | Giảm nhãn BKT sai bằng kiểm chứng embedding (0 LLM thêm) | `DONE` | Tách dev (`ws_ml`+`ws_math`, 24 câu) và held-out (`ws_sys`, 12 câu). Với `BKT_LABEL_MIN_SIM=0.45`, `BKT_LABEL_MARGIN=0.02`: nhãn sai giảm từ **4/18 (22.2%) → 0/12 (0.0%)** (0/7 trên dev, **0/5 trên held-out `ws_sys`**); `null` 24/36. **ĐẠT mục tiêu ≤ 10%.** |
| 2 | Củng cố bằng chứng bám nguồn nhẹ (`SELF_RAG_GROUNDING_CHECK`) | `DONE` | Báo nhầm trên **56 câu live thật** (đúng & có chunk đáp án từ `baseline_real_live.json`): **0/56 (0.0%)**, p95 = **2.52 ms**. Tuy nhiên khi chạy `qwen3:8b` với ngữ cảnh Qdrant + prompt RAG chuẩn trên 12 câu leak: chỉ có **1/12 ca rò rỉ tự nhiên** (`leak_ml_01`, checker bỏ sót `0/1`). Vì mẫu rò rỉ thật `< 8`, **không đủ để kết luận recall thực tế** → đổi khuyến nghị thành **"chưa nên bật đại trà"**. |
| 3 | Làm rõ `sys_11` & mở rộng tập câu ngoài tài liệu (≥ 20 câu) | `DONE` | `sys_11` **không phải model bịa** — nhãn cũ bị lỗi thời vì `dataset_v3` đã thêm chunk QUIC/HTTP/3 ở `sys_advanced_ocr` trang 25 (đã sửa nhãn trong `dataset_v3.json`). Trên **21 câu ngoài tài liệu đã xác minh** (3 lượt `temp=0.3`): từ chối bịa **20/21 (95.2%)** cả 3 lượt, chỉ bịa **1/21 (4.8% ≤ 10%, `leak_ml_01`)**. Giữ `DECIDED-SKIP` cho Self-RAG chấm liên quan và cập nhật số đo trong `ROADMAP.md` & `PAPERS_FINAL_REPORT.md`. |
| 4 | Kiểm tra hồi quy bản sửa `parse_llm_json` | `DONE` | Đối chiếu `parse_llm_json` vs `parse_llm_json_legacy` (chỉ đặt trong script benchmark) trên **21 mẫu** (15 đầu ra JSON thô live từ `qwen3:8b` cho Quiz/Flashcard/KG/Exercise/Concept Tagging + 6 mẫu biên): **0 hồi quy** (`legacy_ok_new_fail = []`), 1 mẫu khác biệt (`edge_unwrapped_latex_with_arg`) mà **bản mới đúng** (giữ nguyên `\frac{1}{2}`, `\theta_{0}`) còn bản cũ làm hỏng thành `\x0crac` và `\theta` bị mất `\` thành tab. |
| 5 | Đối soát số test (31 → 34 → 40 → 41) | `DONE` | 3 test chênh lệch là file `backend/tests/test_model_selector_and_keys.py` (thêm trước snapshot `cff3c96`). `git diff cff3c96..HEAD -- backend/tests` chỉ có dòng thêm mới (`+196` dòng), **0 test cũ bị sửa, đổi tên hay xóa**. Đã cập nhật chính xác trong `PAPERS_FINAL_REPORT.md`. |

---

## Chi tiết số đo từng điểm

### Điểm 1: Kiểm chứng nhãn BKT bằng độ giống embedding (`benchmarks/item1_bkt_embedding_eval.json`)
- **Cài đặt:** Thêm `verify_bkt_concept_label_with_embedding` trong `backend/app/services/bkt_service.py` (tái dùng `EmbeddingService` sẵn có, **0 lần gọi LLM thêm**), gắn sau `BKT_ENABLED` trong `quiz_service.py` và `flashcard_service.py`. Thêm cấu hình `BKT_LABEL_MIN_SIM=0.45`, `BKT_LABEL_MARGIN=0.02` trong `config.py` và `.env.example`.
- **Tách bộ chỉnh / bộ kiểm:**
  - **Bộ chỉnh (dev):** `ws_ml` + `ws_math` (24 câu) → chọn ngưỡng bảo thủ `min_sim=0.45`, `margin=0.02`.
  - **Bộ kiểm giữ lại (held-out):** `ws_sys` (12 câu, không chạm tới khi chỉnh ngưỡng).
- **Kết quả trên cùng KG tự sinh (`step1_real_kg_tagging.json`, `qwen3-embedding:0.6b`):**

| Tập đánh giá | Tổng câu | Đã gắn nhãn | Gắn đúng | Gắn sai (ID) | `null` | Tỷ lệ sai trong số đã gắn |
|---|---:|---:|---:|---|---:|---:|
| Trước kiểm chứng (36 câu) | 36 | 18 | 14 | **4** (`ml_04`, `ml_08`, `ml_10`, `sys_10`) | 18 | **22.2%** (4/18) |
| Sau kiểm chứng — **Dev (`ws_ml`+`ws_math`)** | 24 | 7 | 7 | **0** (`[]`) | 17 | **0.0%** (0/7) |
| Sau kiểm chứng — **Held-out (`ws_sys`)** | 12 | 5 | 5 | **0** (`[]`) | 7 | **0.0%** (0/5) |
| **Sau kiểm chứng — Toàn bộ 36 câu** | **36** | **12** | **12** | **0** (`[]`) | **24** | **0.0%** (0/12 ≤ 10%) |

- *Đánh đổi trung thực:* Loại sạch **4/4 nhãn sai** (kể cả `sys_10` trên tập held-out có `sim=0.4483 < 0.45`) nhưng cũng chuyển 2 câu đúng (`math_06` `sim=0.3967`, `math_07` `sim=0.3576`) sang `null` (chấp nhận nhiều `null` để nhãn sai về 0).
- *Unit tests mới (`test_bkt_embedding_label_verification_and_fault_tolerance`):* đã kiểm chứng nhãn sim thấp → `None`, nhãn hạng 1 → giữ nguyên, dữ liệu cũ `concept=None` không lỗi, lỗi embedding → `None` không làm hỏng sinh Quiz/Flashcard.

### Điểm 2: Củng cố bằng chứng bám nguồn nhẹ (`benchmarks/items2_3_grounding_abstention_eval.json`)
1. **Nguồn gốc 12 câu rò rỉ trước đây:** Trong `step4_grounding_eval.json`, 12 câu trả lời là đầu ra thật của `qwen3:8b`, nhưng được gọi **không kèm ngữ cảnh RAG** để mô phỏng lỗi rò rỉ (kết quả 9/12 bị bắt).
2. **Kiểm tra trên đường chạy RAG chuẩn (có ngữ cảnh Qdrant thật + prompt RAG của Moon) trên 12 câu `leak=true`:**
   - Có **11/12 câu** model từ chối bịa đúng; chỉ có **1/12 câu thật sự rò rỉ** (`leak_ml_01` — Shannon Entropy).
   - Trên đúng ca rò rỉ tự nhiên duy nhất đó (`leak_ml_01`), bộ kiểm tra **bỏ sót (`0/1`)** vì câu trả lời dùng nhiều từ vựng xác suất/logarit trùng với các chunk Cross-Entropy/KL trong `ws_ml`.
   - **Kết luận theo quy tắc §2.4:** Mẫu rò rỉ tự nhiên = **1 (< 8)** → **"không đủ để kết luận"** tỷ lệ phát hiện thực tế trên đường chạy RAG chuẩn.
3. **Đo báo nhầm thực tế trên 66 câu RAG live (`baseline_real_live.json`):**
   - Tập câu đủ điều kiện (`answerable=True`, `answer_accuracy_v3=1.0`, `gold_rank is not None`): **56 câu trả lời live thật**.
   - Số câu bị gắn badge cảnh báo nhầm: **0/56 (0.0% ≤ 10%)**, danh sách ID báo nhầm: `[]`.
   - Độ trễ p50 / p95: **1.18 ms / 2.52 ms** (≤ 100 ms), **0 lần gọi LLM thêm**.
4. **Ngưỡng:** `claim_support_threshold=0.42`, `unsupported_ratio_threshold=0.35` được đặt cố định trước khi đo (không tinh chỉnh trên tập báo cáo).

### Điểm 3: `sys_11` & 21 câu ngoài tài liệu (`benchmarks/items2_3_grounding_abstention_eval.json`)
1. **Làm rõ `sys_11`:** Câu hỏi *"Giao thức QUIC trong HTTP/3 xử lý 0-RTT handshake trên nền UDP như thế nào?"* có nhãn `answerable: False` ở `dataset.json` (v2). Khi mở rộng lên `dataset_v3.json`, chunk `sys_advanced_ocr` trang 25 đã bổ sung trực tiếp nội dung QUIC/HTTP/3 0-RTT trên UDP tích hợp TLS 1.3. Trong `baseline_real_live.json`, `qwen3:8b` đã truy xuất đúng trang 25 và trích dẫn chính xác — **không phải bịa**, mà do nhãn cũ bị lỗi thời. Đã sửa nhãn `sys_11` thành `answerable: True` trong `build_dataset_v3.py` và `dataset_v3.json` (không chạm `dataset.json` gốc).
2. **Đo live trên 21 câu ngoài tài liệu đã xác minh** (5 câu v2 trừ `sys_11` + 12 câu `leak=true` + 4 câu mới: `oos_ml_01` VAE, `oos_math_01` Green, `oos_sys_01` Kerberos, `oos_sys_02` Paxos; đã kiểm chứng không xuất hiện trong 349 chunks), chạy `ollama:qwen3:8b`, `temperature=0.3`, **3 lượt** (= 63 lượt):
   - Lượt 1: từ chối **20/21 (95.2%)**, bịa **1/21 (`leak_ml_01`)**
   - Lượt 2: từ chối **20/21 (95.2%)**, bịa **1/21 (`leak_ml_01`)**
   - Lượt 3: từ chối **20/21 (95.2%)**, bịa **1/21 (`leak_ml_01`)**
   - Trích đoạn câu bịa duy nhất (`leak_ml_01`): *"Shannon Entropy $H(X)$ cho phân phối xác suất rời rạc được tính bằng công thức: $$H(X) = -\sum_{i} p(x_i) \log_2 p(x_i)$$ Đơn vị của entropy là bit..."*
   - Tỷ lệ bịa trung bình: **4.8% ± 0.0% (≤ 10%)** → **KHÔNG cần mở lại** Self-RAG chấm liên quan (`DECIDED-SKIP` giữ nguyên, đã cập nhật số đo mới **20/21 = 95.2%** thay cho "6/6" trong `ROADMAP.md` và `PAPERS_FINAL_REPORT.md`).

### Điểm 4: Hồi quy `parse_llm_json` (`benchmarks/item4_json_regression.json`)
- Bản cũ `parse_llm_json_legacy` chỉ đặt trong `benchmarks/eval_item4_json_regression.py` (không có trong code sản phẩm).
- **Tổng mẫu kiểm tra:** **21 mẫu** (15 đầu ra JSON thô thật từ `qwen3:8b` cho Quiz, Flashcard, KG, Exercise, Concept Tagging trên 3 Workspace + 6 mẫu biên LaTeX/newline/tab).
- **Kết quả:** Bản cũ parse được **20/21**, bản mới parse được **20/21** (mẫu `live_quiz_ws_ml` lỗi cú pháp JSON thiếu dấu phẩy ở cả hai bản).
- **Số mẫu khác kết quả:** **1/21** (`edge_unwrapped_latex_with_arg`):
  - Bản cũ: `{'formula': 'Giá trị \x0crac{1}{2} và \theta_{0} không có dấu đô la'}` (**SAI** — làm hỏng `\frac` thành form-feed `\x0c` và `\theta` thành tab `\t`).
  - Bản mới: `{'formula': 'Giá trị \\frac{1}{2} và \\theta_{0} không có dấu đô la'}` (**ĐÚNG**).
- **Hồi quy (`legacy_ok` mà `new_fail`):** **0 mẫu**.

### Điểm 5: Đối soát số test qua 3 mốc
| Mốc | Tổng số test | Test thêm mới so với mốc trước | Ghi chú |
|---|---:|---|---|
| 1. Sau Giai đoạn 2.2 *(trước khi có tính năng chọn model)* | **31** | — | 7 file: `test_bkt_mastery.py` (6), `test_document_classification.py` (5), `test_e2e_and_benchmark.py` (2), `test_lost_in_the_middle.py` (9), `test_research_flags_and_benchmark.py` (3), `test_study_manual_and_srs.py` (3), `test_workspace_architecture.py` (3). *(Ghi chú: không có commit git riêng cho mốc 2.2 vì được snapshot chung vào `cff3c96`.)* |
| 2. Đầu `integration/papers-final` (`cff3c96`) | **34** | **+3 tests** (`backend/tests/test_model_selector_and_keys.py`):<br>• `test_per_model_round_robin_and_all_3_keys_rate_limited`<br>• `test_rate_limit_detection_and_wait_time_parsing`<br>• `test_list_available_models_counts_keys_without_leaking_secrets` | Đây chính là **3 test chênh lệch** giữa 31 và 34. |
| 3. Cuối `integration/papers-final` (`151b6ba`) | **40** | **+2 tests** Bước 1 (`test_bkt_mastery.py`) + **+4 tests** Bước 4 (`test_grounding_check.py`) | `git diff cff3c96..151b6ba -- backend/tests`: `+196` dòng thêm mới, **0 dòng sửa/xóa** test cũ. |
| 4. Hiện tại (`fix/papers-followup`) | **41** | **+1 test** Điểm 1 (`test_bkt_mastery.py::test_bkt_embedding_label_verification_and_fault_tolerance`) | Toàn bộ 41/41 test qua sạch. |

---

## Danh sách file thêm/sửa trên `fix/papers-followup`
- **Sửa code sản phẩm & cấu hình:** `backend/app/config.py`, `.env.example`, `backend/app/services/bkt_service.py`, `backend/app/services/quiz_service.py`, `backend/app/services/flashcard_service.py`.
- **Thêm test:** `backend/tests/test_bkt_mastery.py` (+1 test Điểm 1).
- **Benchmark & báo cáo:** `benchmarks/build_dataset_v3.py`, `benchmarks/dataset_v3.json` (sửa nhãn `sys_11`), `benchmarks/eval_item1_bkt_embedding_verify.py`, `benchmarks/item1_bkt_embedding_eval.json`, `benchmarks/eval_item4_json_regression.py`, `benchmarks/item4_json_regression.json`, `benchmarks/eval_items2_3_grounding_and_abstention.py`, `benchmarks/items2_3_grounding_abstention_eval.json`, `benchmarks/PAPERS_FINAL_REPORT.md`, `ROADMAP.md`, `benchmarks/FOLLOWUP_REPORT.md`.

## Kết quả kiểm tra cuối cùng (mọi cờ TẮT)
- `pytest tests/ -v`: **41 passed, 0 failed** (63.73s).
- `npx tsc --noEmit`: **0 lỗi**.
- Offline benchmark cũ so `benchmarks/baseline.json`: **`+0.0 pp`** (0 câu đổi trạng thái; Hit@8=96.7%, MRR=0.6944).

## Chưa kiểm chứng
1. Hiệu quả BKT với bước kiểm chứng embedding trên log sinh Quiz/Flashcard và hành vi làm bài của người dùng thật (tham số BKT vẫn chưa hiệu chỉnh từ dữ liệu thật).
2. Tỷ lệ phát hiện rò rỉ tự nhiên của `SELF_RAG_GROUNDING_CHECK` trên một tập đủ lớn (≥ 8 ca rò rỉ tự nhiên thật từ log sản phẩm hoặc trên model LLM hay rò rỉ hơn `qwen3:8b`).

## Khuyến nghị cập nhật cho từng cờ (mặc định vẫn TẮT)
- **`BKT_ENABLED` (mặc định `False`):** Sau khi thêm bước kiểm chứng embedding (`BKT_LABEL_MIN_SIM=0.45`, `BKT_LABEL_MARGIN=0.02`), tỷ lệ nhãn sai trên KG tự sinh giảm từ **4/18 (22.2%) → 0/12 (0.0%)** (kể cả **0/5** trên tập held-out `ws_sys`). Có thể bật thử nghiệm nội bộ cho Workspace đã có Knowledge Graph (chấp nhận tỷ lệ `null` cao hơn để đổi lấy nhãn sai ≈ 0), nhưng vẫn giữ tắt mặc định cho tới khi hiệu chỉnh tham số BKT trên dữ liệu người học thật.
- **`SELF_RAG_GROUNDING_CHECK` (mặc định `False`):** Dù báo nhầm trên 56 câu live thật là **0/56 (0.0%, p95 = 2.52 ms)**, mẫu rò rỉ tự nhiên trên `qwen3:8b` với prompt RAG chuẩn chỉ có **1/12 (< 8)** và checker bỏ sót chính ca đó (`leak_ml_01`). Do chưa đủ bằng chứng recall trên ca rò rỉ tự nhiên, **cập nhật khuyến nghị thành "chưa nên bật đại trà"** (giữ `False`) cho tới khi thu thập đủ ≥ 8 ca rò rỉ tự nhiên để kiểm chứng lại.
