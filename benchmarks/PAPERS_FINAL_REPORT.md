# 📊 BÁO CÁO TỔNG KẾT TÍCH HỢP BÀI BÁO NGHIÊN CỨU — MOON AI STUDY ASSISTANT

> **Nhánh tích hợp:** `integration/papers-final` (**KHÔNG merge vào `main`** — chờ con người xem xét)  
> **Ngày hoàn tất:** `2026-12-08`  
> **Môi trường kiểm chứng thật:** Docker PostgreSQL 16 + Redis 7 + Qdrant (`localhost:6333`) + Ollama (`qwen3-embedding:0.6b` 1024-dim + `qwen3:8b`, `temperature=0.3` cho live)  
> **Trạng thái mọi feature flag mặc định:** **100% TẮT** (`RAG_CONTEXT_REORDER=False`, `RAG_CONTEXT_TOP_K=8`, `BKT_ENABLED=False`, `RERANKER_MODE=rule`, `SELF_RAG_RELEVANCE_GRADING=False`, `SELF_RAG_GROUNDING_CHECK=False`, `GRAPHRAG_LITE_ENABLED=False`)

---

## 1. Bảng quyết định cuối cho từng bài báo

| Bài báo | Bước | Trạng thái | Quyết định | Lý do bằng số đo thật | Cờ & Mặc định |
|---|---|---|---|---|---|
| **Liu et al. (2023)** — *Lost in the Middle* | Giai đoạn 1 (đã chốt) | `DONE` | Giữ code sau cờ, **KHÔNG bật mặc định** | Ma trận `{tắt/bật} × {k=5,8,16,20}` trên `baseline_live.json` không phát hiện hiệu ứng suy giảm giữa prompt trên tập mẫu | `RAG_CONTEXT_REORDER=False`, `RAG_CONTEXT_TOP_K=8` |
| **Corbett & Anderson (1994)** — *Bayesian Knowledge Tracing (BKT)* | Giai đoạn 2 + **Bước 1** | `DONE` | **Giữ sau cờ TẮT** (đã sửa đủ 5 tồn đọng ở Bước 1) | Unit test công thức + mô phỏng + migration Postgres 16 sạch; **cảnh báo trung thực:** trên KG sinh tự động bằng `qwen3:8b` (18–20 node/WS), tỷ lệ gắn nhãn sai tăng từ 1/36 lên **4/36 (11.1%)** (`ml_04`, `ml_08`, `ml_10`, `sys_10`) và `null` 18/36 | `BKT_ENABLED=False` |
| **Nogueira & Cho (2019)** — *Cross-encoder Re-ranking* | **Bước 3** | `DECIDED-SKIP (số liệu)` | **BỎ (không viết code)** | Truy xuất **thật** Qdrant + `qwen3-embedding:0.6b` + BM25 + RRF + reranker luật trên **349 chunks** (kèm nhiễu OCR, 66 câu) đạt **`Hit@8 = 98.3%`** (≥ 90%) và **`MRR = 0.7390`** (≥ 0.60), p95 chỉ **85.5 ms** (chỉ trượt 1/60 câu OCR vỡ `ml_v3_07`) | `RERANKER_MODE=rule` |
| **Asai et al. (2023)** — *Self-RAG (Chấm liên quan)* | **Bước 4** | `DECIDED-SKIP (không làm)` | **BỎ (cờ no-op)** | Trên tập mở rộng **21 câu ngoài tài liệu đã xác minh** (3 lượt `temp=0.3`, `qwen3:8b`, xem `FOLLOWUP_REPORT.md`), tỷ lệ từ chối bịa đạt **20/21 (95.2%)**, tỷ lệ bịa chỉ **4.8% ≤ 10%** (duy nhất `leak_ml_01`); `sys_11` đã xác minh là nhãn v2 bị lỗi thời do `dataset_v3` thêm chunk QUIC tr.25 | `SELF_RAG_RELEVANCE_GRADING=False` (no-op) |
| **Asai et al. (2023)** — *Self-RAG (ISSUP Kiểm tra bám nguồn nhẹ, phi-LLM)* | **Bước 4** | `DONE` | **GIỮ sau cờ TẮT (ĐẠT CỔNG §3)** | Trên **leak set 24 câu** (Qdrant + `qwen3:8b`): phát hiện **9/12 (75.0% ≥ 70%)** ca dùng kiến thức sẵn có, báo nhầm **0/12 (0.0% ≤ 10%)** trên câu bám nguồn đúng, độ trễ thêm p50/p95 = **1.39 / 3.08 ms** (≤ 100 ms), **0 lần gọi LLM thêm** | `SELF_RAG_GROUNDING_CHECK=False` |
| **Edge et al. (2024)** — *GraphRAG-lite* | **Bước 5** | `DECIDED-SKIP (số liệu)` | **BỎ (không merge nhánh `paper/5-graphrag-lite`)** | Trên **global set 12 câu** (7 chủ đề chuẩn/WS): 10/12 câu hoàn tất cho độ phủ tăng mạnh (`82.9%` vs `51.4%`), nhưng **2/12 câu bị timeout 60s** trên `ollama:qwen3:8b` (`global_ws_ml_g4`, `global_ws_sys_g4`) khiến độ phủ toàn bộ chỉ tăng **`+17.86 pp`** (`69.05%` vs `51.19%`, < ngưỡng `+20 pp`), và p50/p95 tăng vọt từ **36.8s / 54.5s** lên **98.6s / 133.4s** (`2.75` LLM calls/lượt) | `GRAPHRAG_LITE_ENABLED=False` |
| **Bang et al. (2023)** — *GPTCache / Semantic Cache* | **Bước 6** | `DESIGN-ONLY` | **KHÔNG code** | Rủi ro rò rỉ dữ liệu liên người dùng & công thức gần giống; chưa có dữ liệu thực tế cho thấy tỷ lệ câu hỏi lặp ≥ 15% | — (chỉ cập nhật thiết kế trong `ROADMAP.md`) |

---

## 2. Danh sách file thêm/sửa, migration & cờ cấu hình

### 2.1. File thêm/sửa trên `integration/papers-final`
- **Bước 1 (`paper/1-bkt-fixes` — đã merge):**
  - `backend/app/services/session_utils.py`: thu hẹp `_LATEX_COLLISION_RE` chỉ nhân đôi `\` bên trong `$...$` / `$$...$$` hoặc theo sau là `{`, `_`, `^`, `(` để bảo toàn `\n`, `\t` thật trong văn bản JSON hợp lệ.
  - `backend/app/services/bkt_service.py`: loại node `legacy` khỏi `get_bkt_adaptive_recommendations`; sửa đúng nội dung đề xuất cho cả hai chiều cạnh tiên quyết (`A -> B` và `P -> A`).
  - `frontend/src/components/study/KnowledgeGraphViewer.tsx`: thêm mũi tên định hướng chỉ cho cạnh tiên quyết (`isPrereqTypeEdge`) mà không ảnh hưởng Zoom/Pan/Filter/Search/Highlight; nâng độ tương phản ghi chú BKT lên `#cbd5e1` (≥ 11:1 trên nền `#13112e`).
  - `backend/tests/test_bkt_mastery.py`: thêm 2 test mới (test âm LaTeX giữ nguyên `\n`/`\t`, test loại legacy & 2 chiều cạnh).
  - `benchmarks/run_bkt_real_kg_eval.py`, `benchmarks/step1_real_kg_tagging.json`: đánh giá gắn nhãn khái niệm trên KG sinh tự động bằng `KG_PROMPT` + `qwen3:8b`.
- **Bước 2 (`paper/2-benchmark-v3` — đã merge):**
  - `benchmarks/build_dataset_v3.py`, `benchmarks/dataset_v3.json`: mở rộng lên **349 chunks** (kèm 45 chunk nhiễu OCR giả lập: thiếu dấu, ngắt dòng giữa từ, bảng vỡ), **66 câu RAG** (36 cũ + 30 mới gồm paraphrase mạnh & ghép 2 chunk), **24 câu leak set** (12 `leak=true` + 12 `leak=false`), **12 câu global set** + 7 chủ đề chuẩn/WS.
  - `benchmarks/run_benchmark.py`: thêm chế độ `--real` (Qdrant collection tạm tự dọn trong `finally:` + `EmbeddingService` thật), `--temperature`, bộ chấm `score_answer_v3` (chống nhạy ký hiệu `$`, khoảng trắng, `q`/`r`), lưu toàn văn câu trả lời.
  - `benchmarks/baseline_real.json`, `benchmarks/baseline_real_live.json`: baseline truy xuất thật & live thật (3 runs, `temp=0.3`).
- **Bước 4 (`paper/4-lightweight-grounding` — đã merge):**
  - `backend/app/ai/grounding_check.py`: bộ kiểm tra bám nguồn nhẹ phi-LLM (`check_answer_grounding`, `safe_check_grounding`), tách riêng so khớp công thức LaTeX và văn bản bỏ dấu cho chunk OCR.
  - `backend/app/config.py`: ghi chú no-op cho `SELF_RAG_RELEVANCE_GRADING`, thêm `GRAPHRAG_LITE_ENABLED=False`.
  - `backend/app/api/v1/study.py`: phát sự kiện SSE tương thích ngược `grounding_note` cuối luồng `/study/chat/stream` và `/study/agent/stream` khi `SELF_RAG_GROUNDING_CHECK=True` và `allow_external=False` (không sửa/chặn nội dung).
  - `frontend/src/store/chatStore.ts`, `frontend/src/store/streamStore.ts`, `frontend/src/hooks/useChat.ts`, `frontend/src/components/chat/MessageList.tsx`, `frontend/src/components/chat/MessageBubble.tsx`: hiển thị badge nhỏ `"Một phần câu trả lời không có trong tài liệu đã chọn"` khi có `grounding_note`.
  - `backend/tests/test_grounding_check.py`: 4 unit test (khớp tiếng Việt + OCR, bắt leak + LaTeX, tôn trọng `allow_external`/ngắn/từ chối, chịu lỗi fallback & cô lập 2 user).
  - `benchmarks/eval_step4_grounding.py`, `benchmarks/step4_grounding_eval.json`.
- **Bước 5 (`paper/5-graphrag-lite` — KHÔNG merge):**
  - Chỉ giữ lại dữ liệu đo thực tế `benchmarks/step5_graphrag_eval.json` trên `integration/papers-final`; mã prototype nằm cô lập trên nhánh `paper/5-graphrag-lite` (commit `9c7b40c`).
- **Tài liệu & cấu hình cập nhật (Bước 6–7):**
  - `.env.example`, `PROGRESS.md`, `ROADMAP.md`, `STRUCTURE.md`, `WORKFLOW.md`, `benchmarks/step7_matrix_grounding_live.json`, `benchmarks/PAPERS_FINAL_REPORT.md`.

### 2.2. Migration Alembic thật trên Docker PostgreSQL 16
Không phát sinh migration mới (head hiện tại là `j0f7b4c28a96`). Đã chạy kiểm chứng thật `upgrade head → downgrade -1 → upgrade head` trên PostgreSQL 16 (Docker):
```text
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
j0f7b4c28a96 (head)
INFO  [alembic.runtime.migration] Running downgrade j0f7b4c28a96 -> i9e6a3b17f85, Add BKT concept_mastery, bkt_daily_item_logs, and nullable concept columns on quiz_questions & flashcards.
i9e6a3b17f85
INFO  [alembic.runtime.migration] Running upgrade i9e6a3b17f85 -> j0f7b4c28a96, Add BKT concept_mastery, bkt_daily_item_logs, and nullable concept columns on quiz_questions & flashcards.
j0f7b4c28a96 (head)
```

---

## 3. Kết quả kiểm thử & Benchmark tổng hợp (mọi cờ TẮT)

| Hạng mục kiểm tra | Kết quả thật | Ghi chú |
|---|---|---|
| `pytest tests/ -v` | **40 passed, 0 failed** (cuối `integration/papers-final`; **41 passed** sau `fix/papers-followup`) | Gồm 31 test mốc Giai đoạn 2.2 + **3 test chọn model/xoay vòng 3 key** (`test_model_selector_and_keys.py`, thêm trước `cff3c96`) + 2 test Bước 1 + 4 test Bước 4 (+ 1 test Điểm 1 follow-up). 0 test cũ bị sửa/xóa (đối soát chi tiết tại `benchmarks/FOLLOWUP_REPORT.md`). |
| `npx tsc --noEmit` | **0 lỗi** | Sạch trên toàn bộ `frontend/src` |
| `npm run build` (`next build`) | **Thành công** (10/10 static pages) | Next.js 16.2.12 Turbopack |
| Benchmark offline cũ so `benchmarks/baseline.json` | **`+0.0 pp`** (0 câu đổi trạng thái) | Hit@8=96.7%, MRR=0.6944, v2=41.7%, legacy=41.7% (không đổi 100%) |
| **Benchmark v3 Offline (`baseline_real.json`, Qdrant + `qwen3-embedding:0.6b`, 349 chunks, 66 câu)** | **Hit@8 = 98.3%**, **MRR = 0.7390** | Hạng 1: 34 · Hạng 2: 15 · Hạng 3–7: 10 · Trượt: 1 (`ml_v3_07`). Truy xuất p50/p95 = **61.7 / 85.5 ms** |
| **Benchmark v3 Live (`baseline_real_live.json`, 3 runs, `temp=0.3`, `ollama:qwen3:8b`)** | **v2 = 90.9% ± 1.5%**, **v3 = 92.4% ± 1.5%**, **legacy = 84.9% ± 1.5%** | Grounding = 91.4% ± 2.3%, từ chối bịa = 83.3% ± 0.0% (5/6; `sys_11` không từ chối do corpus v3 bổ sung chunk Docker), tổng độ trễ p50/p95 = **4277.0 ± 100.1 ms / 6398.2 ± 625.0 ms**, `1.00` LLM call/lượt |

---

## 4. Chi tiết kết quả từng bước theo cổng

### 4.1. Bước 1 — Gắn nhãn khái niệm BKT trên Knowledge Graph sinh tự động (`step1_real_kg_tagging.json`)
Sinh KG tự động bằng chính `KG_PROMPT` của Moon trên `ollama:qwen3:8b`: `ws_ml` (20 node), `ws_math` (18 node), `ws_sys` (18 node). Đo lại trên 36 câu mẫu (30 trong phạm vi + 6 ngoài phạm vi):
- **Trong phạm vi (30 câu):** chọn đúng **14/30 (46.7%)**, trả `null` **12/30 (40.0%)**, chọn **SAI 4/30 (13.3%)**.
- **Ngoài phạm vi (6 câu):** trả `null` đúng **6/6 (100%)**, chọn sai **0/6 (0.0%)**.
- **Danh sách đầy đủ 4 nhãn SAI:**
  1. `ml_04`: chọn `"hàm mất mát"` (đáng lẽ là `"hồi quy logistic"` — câu hỏi về hàm sigmoid/phân loại hai lớp).
  2. `ml_08`: chọn `"overfitting"` (đáng lẽ là `"attention"` — câu hỏi về chia $\sqrt{d_k}$ trước softmax).
  3. `ml_10`: chọn `"attention"` (đáng lẽ là `"transformer"` — câu hỏi về positional encoding; ranh giới gần nhau vì cùng nằm trong kiến trúc Transformer).
  4. `sys_10`: chọn `"deadlock"` (đáng lẽ là `"phân trang"` — câu hỏi về thrashing bộ nhớ).
- **Nhận xét trung thực:** So với danh sách 10 node chuẩn hóa ở Giai đoạn 2.1 (chỉ 1/36 sai), khi dùng KG sinh tự động nhiều node (18–20 node) trên model 8B, tỷ lệ gắn nhãn sai tăng lên **4/36 (11.1%)**. Do đó giữ `BKT_ENABLED=False` mặc định và cần ghi rõ tính ước lượng khi người dùng bật thử.

### 4.2. Bước 3 — Cross-encoder (Nogueira & Cho) → `DECIDED-SKIP`
- Ngưỡng thực hiện (§3): chỉ code nếu `Hit@8 < 90%` hoặc `MRR < 0.60` trên truy xuất thật.
- Số đo thật (`benchmarks/baseline_real.json`, Qdrant + `qwen3-embedding:0.6b`, 349 chunks có nhiễu OCR): **`Hit@8 = 98.3%`** và **`MRR = 0.7390`** → **không viết code**.

### 4.3. Bước 4 — Kiểm tra bám nguồn nhẹ phi-LLM (`step4_grounding_eval.json`) → `DONE (ĐẠT CỔNG)`
- **12 câu `leak=true`** (mô phỏng LLM trả lời từ kiến thức tiền huấn luyện không có trong 8 chunk truy xuất thật):
  - Phát hiện: **9/12 (75.0%)** — **ĐẠT ≥ 70%**.
  - **3 câu phát hiện sót:**
    - `leak_ml_01` (Shannon Entropy): trùng nhiều từ vựng xác suất/logarit với các chunk về Cross-Entropy trong `ws_ml`.
    - `leak_math_01` (Đồng nhất thức Euler): câu trả lời ngắn, các biến đơn $e, i, \pi$ trùng ký hiệu phổ biến trong giải tích.
    - `leak_math_04` (Định lý Bayes): trùng dày đặc thuật ngữ `xác suất`, `P(A)`, `P(B)` với các chunk Xác suất Thống kê trong `ws_math`.
- **12 câu `leak=false`** (câu trả lời bám nguồn thật từ tài liệu WS, kể cả chunk OCR thiếu dấu):
  - Báo nhầm (false positive): **0/12 (0.0%)** — **ĐẠT ≤ 10%** (`false_positive_ids: []`).
- **Chi phí:** p50 = **1.39 ms**, p95 = **3.08 ms** (ĐẠT ≤ 100 ms), **0 lần gọi LLM thêm**.

### 4.4. Bước 5 — GraphRAG-lite (`step5_graphrag_eval.json`) → `DECIDED-SKIP`
- **12 câu tổng hợp (`global_questions`) × 7 chủ đề chuẩn/WS (tổng 84 lượt chủ đề):**
  - **Normal RAG:** độ phủ chủ đề trung bình **51.19%** (43/84), `1.00` LLM call/lượt, p50 = **36.78s**, p95 = **54.53s**.
  - **GraphRAG-lite (tái dùng KG tự sinh):**
    - Trên 10/12 câu hoàn tất: độ phủ **82.9%** (58/70) so với Normal RAG **51.4%** (36/70) → `+31.4 pp`.
    - **2/12 câu bị timeout ở ngưỡng 60s** trên `ollama:qwen3:8b` (`global_ws_ml_g4`, `global_ws_sys_g4`, quay về fallback an toàn).
    - Tính trên toàn bộ 12 câu: độ phủ **69.05%** (`+17.86 pp` < ngưỡng `+20 pp`), trung bình **2.75** LLM calls/lượt, p50 = **98.56s**, p95 = **133.45s** (**+78.9s** so với Normal RAG).
- **Quyết định:** Không đạt cổng độ phủ toàn bộ và vượt quá ngân sách độ trễ tương tác trên LLM 8B cục bộ → **`DECIDED-SKIP`**, không merge vào `integration/papers-final`.

---

## 5. Ma trận cờ Live (Bước 7.3 — So ngân sách p95 ≤ +1.5s)

Chỉ có 1 cờ chat RAG được giữ sau các cổng quyết định là `SELF_RAG_GROUNDING_CHECK` (và `BKT_ENABLED` cho luồng Quiz/Flashcard không ảnh hưởng độ trễ chat RAG). Kết quả chạy end-to-end live trên `dataset_v3.json` (349 chunks, 66 câu, Qdrant + `qwen3-embedding:0.6b` + `ollama:qwen3:8b`, `temp=0.3`):

| Cấu hình cờ | Hit@8 | MRR | Acc v3 | LLM calls/lượt | Tổng p50 (ms) | Tổng p95 (ms) | Chênh p95 so Baseline | Ngân sách (+1500 ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| **Mọi cờ TẮT** (`baseline_real_live.json`, 3 runs) | 98.3% | 0.7390 | 92.4% ± 1.5% | 1.00 | 4277.0 ± 100.1 | 6398.2 ± 625.0 | — | Baseline |
| **`SELF_RAG_GROUNDING_CHECK=True`** (tổ hợp cờ được giữ, `step7_matrix_grounding_live.json`) | 98.3% | 0.7390 | 92.4% | 1.00 | 3573.2 | 6740.4 | **+342.2 ms** (trong sai số ngẫu nhiên `±625 ms`; bản thân checker chỉ tốn `3.08 ms p95`) | **ĐẠT** (`+342 ms ≤ +1500 ms`) |

*(Lưu ý: ở chế độ `temp=0.3`, có 1 câu đổi trạng thái v2 `đúng→sai` do tính ngẫu nhiên khi sinh từ ngữ, nhưng `v3 = 92.42%` giữ nguyên 100% và bộ kiểm tra bám nguồn không chỉnh sửa nội dung câu trả lời.)*

---

## 6. Chưa kiểm chứng & Hạn chế còn lại

### Chưa kiểm chứng
1. **Hiệu quả thực tế của BKT trên người học thật:** Các tham số `BKT_P_INIT=0.2, BKT_LEARN=0.15, BKT_SLIP=0.1` là giá trị khởi đầu giả định, chưa hiệu chỉnh (EM/gradient) trên log làm bài thật.
2. **GraphRAG-lite trên LLM cloud tốc độ cao (Gemini Flash / Groq / DeepSeek):** Chỉ mới đo trên `ollama:qwen3:8b` cục bộ (nơi 2/12 câu bị timeout 60s và p95 = 133.4s).
3. **Tỷ lệ câu hỏi lặp lại của người dùng thật** cho Semantic Cache (chưa có dữ liệu production để kiểm chứng ngưỡng ≥ 15%).
4. **Tài liệu PDF thực tế hàng trăm trang** với nhiều công thức ảnh scan phức tạp (cho ngưỡng xem lại Cross-encoder).

### Hạn chế còn lại
1. **Corpus Benchmark v3 (349 chunks)** tuy đã mở rộng và mô phỏng lỗi OCR, nhưng vẫn là **dữ liệu tự sinh có kiểm soát**, chưa phản ánh hết độ nhiễu của giáo trình PDF thực tế.
2. **Kích thước mẫu còn nhỏ:** 66 câu RAG (1 câu ≈ 1.5 pp), 24 câu leak set (12+12, 1 câu = 8.3 pp), 12 câu global set (4 câu/WS). Vì vậy mọi kết luận đều tránh thổi phồng phần trăm và ghi rõ số câu cụ thể.
3. **Đo bằng model cục bộ 8B (`qwen3:8b`):** Tốc độ sinh chậm hơn API cloud và chất lượng gắn nhãn khái niệm trên KG tự sinh 18–20 node còn 4/36 nhãn sai.
4. **Bộ kiểm tra bám nguồn nhẹ (Bước 4)** dùng so khớp từ vựng chuẩn hóa + công thức LaTeX nên có thể bỏ sót các ca leak nằm trong cùng lĩnh vực hẹp chia sẻ nhiều từ vựng với tài liệu (3 ca sót: Shannon Entropy, Euler, Bayes).

---

## 7. Cấu hình khuyến nghị

- **Mặc định khi merge/deploy ban đầu:** Giữ **TẤT CẢ CỜ TẮT** để không thay đổi hành vi hiện tại.
- **Cờ KHUYẾN NGHỊ có thể bật thử nghiệm (opt-in):**
  - `SELF_RAG_GROUNDING_CHECK=true`: đạt cổng thực nghiệm (`75%` bắt leak, `0%` báo nhầm, `+3.08 ms p95`, `0` LLM call thêm), chỉ hiển thị badge cảnh báo nhẹ khi `allow_external=False`, không sửa hay chặn câu trả lời.
- **Cờ CÓ THỂ bật thử nội bộ (có cảnh báo):**
  - `BKT_ENABLED=true`: chỉ nên bật cho Workspace đã có Knowledge Graph chất lượng tốt và hiển thị rõ tính ước lượng (`attempts >= 3`), lưu ý tỷ lệ gắn nhãn sai ~11% trên KG tự sinh với model 8B.
- **Cờ KHÔNG NÊN bật (kèm điều kiện xem lại):**
  - `RAG_CONTEXT_REORDER=false`: không có lợi ích đo được trên tập mẫu; xem lại nếu dùng `top_k >= 16–20` trên tài liệu rất dài.
  - `RERANKER_MODE=rule`: giữ nguyên; chỉ xem lại Cross-encoder nếu trên tài liệu thật `Hit@8 < 90%` hoặc `MRR < 0.60`.
  - `SELF_RAG_RELEVANCE_GRADING=false`: no-op; chỉ xem lại nếu đổi sang LLM có tỷ lệ bịa câu ngoài tài liệu `> 10%`.
  - `GRAPHRAG_LITE_ENABLED=false`: không merge code; xem lại nhánh `paper/5-graphrag-lite` khi dùng LLM cloud nhanh (< 5s/lượt) cho Workspace nhiều tài liệu dài.
  - **Semantic Cache:** chỉ triển khai khi log sử dụng thật có tỷ lệ câu hỏi lặp **≥ 15%**.
