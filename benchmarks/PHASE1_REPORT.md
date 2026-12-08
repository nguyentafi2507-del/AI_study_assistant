# 📊 Báo cáo Giai đoạn 1 — Lost in the Middle (`RAG_CONTEXT_REORDER` & `RAG_CONTEXT_TOP_K`)

> **Dự án:** Moon — AI Study Assistant  
> **Giai đoạn:** Giai đoạn 1 — Liu et al. (2023), *Lost in the Middle*  
> **Ngày thực hiện:** 2026-12-07  
> **Trạng thái:** ✅ Hoàn thành · **Khuyến nghị: GIỮ TẮT `RAG_CONTEXT_REORDER=False`, giữ `RAG_CONTEXT_TOP_K=8`** · Chờ duyệt chuyển sang Giai đoạn 2

---

## 1. Danh sách file đã thêm / sửa & Migration

| File | Trạng thái | Nội dung thay đổi |
|---|---|---|
| `backend/app/ai/retrieval.py` | Đã sửa | Thêm hàm thuần `reorder_lost_in_the_middle(chunks)` đặt hạng 1 ở đầu, hạng 2 ở cuối, các chunk yếu hơn dồn vào giữa (`[1, 3, 5, ..., 6, 4, 2]`). |
| `backend/app/ai/agent/tools.py` | Đã sửa | Trong `search_documents`: dùng `settings.RAG_CONTEXT_TOP_K`, giữ nguyên thứ tự gốc cho `ctx.collected_sources` (`SourceOut`), chỉ sắp xếp lại ngữ cảnh gửi LLM khi `settings.RAG_CONTEXT_REORDER=True`. |
| `backend/app/api/v1/study.py` | Đã sửa | Trong `_prepare_chat`: giữ nguyên thứ tự gốc cho `_build_sources(items)` (`SourceOut`), chỉ sắp xếp lại ngữ cảnh gửi LLM khi `settings.RAG_CONTEXT_REORDER=True`. |
| `backend/tests/test_lost_in_the_middle.py` | **Thêm mới** | 9 unit tests (0, 1, 2, 3, 4, 5, 6, 8 chunks + kiểm tra không mutate danh sách gốc, không trùng/mất phần tử, giữ nguyên thứ tự `SourceOut`). |
| `benchmarks/dataset.json` | Đã cập nhật | Bổ sung `primary_keywords` (từ khóa chính / đồng nghĩa) cho 30 câu có đáp án để chấm song song `v2` + `legacy`. |
| `benchmarks/run_benchmark.py` | Đã cập nhật | Bổ sung bộ chấm kép (`answer_accuracy_v2` + giữ nguyên `answer_accuracy_legacy`), lưu đầy đủ `answer`, hỗ trợ `--rescore`, kiểm tra `grounded_without_gold_chunk`, và tính `compute_status_flips`. |
| `benchmarks/run_phase1_matrix.py` | **Thêm mới** | Script chạy trọn bộ ma trận 8 tổ hợp `{reorder OFF/ON} × {k = 5, 8, 16, 20}` trên cả Offline Retrieval và Live End-to-End. |
| `benchmarks/phase1_matrix_offline.json` | **Thêm mới** | Kết quả ma trận 8 tổ hợp Offline Retrieval. |
| `benchmarks/phase1_matrix_live.json` | **Thêm mới** | Kết quả ma trận 8 tổ hợp Live End-to-End (`ollama:qwen3:8b`, 288 lượt gọi LLM thật). |
| `benchmarks/PHASE1_REPORT.md` | **Thêm mới** | File báo cáo này. |

- **Migration mới:** Không có.
- **Kiểm tra vị trí chỉ thị quan trọng trong `backend/app/ai/agent/graph.py`:** `{language_instruction}`, `{tutor_mode_instruction}`, `{knowledge_policy_instruction}`, `{memory_context}` nằm ngay đầu `AGENT_SYSTEM_PROMPT` (dòng 86–89) và câu hỏi hiện tại nằm ở `HumanMessage` cuối cùng — không bị chôn giữa ngữ cảnh dài.

---

## 2. Cờ cấu hình & Giá trị mặc định

- `RAG_CONTEXT_REORDER = False` (mặc định **TẮT** — giữ nguyên hành vi cũ).
- `RAG_CONTEXT_TOP_K = 8` (mặc định giữ nguyên `8`).

---

## 3. Chấm lại Baseline bằng bộ chấm mới (`v2`) vs. bộ chấm cũ (`legacy`)

Chạy `.venv\Scripts\python.exe benchmarks\run_benchmark.py --rescore` trên 2 file baseline đã lưu ở Giai đoạn 0.5:

| File Baseline | `answer_accuracy_legacy` (≥60% từ khóa) | `answer_accuracy_v2` (từ khóa chính/đồng nghĩa) | `grounded_without_gold_chunk` |
|---|---:|---:|---|
| `benchmarks/baseline.json` (Offline) | 41.7% | 41.7% | `math_05` |
| `benchmarks/baseline_live.json` (Live `qwen3:8b`) | 83.3% | **94.4%** (34/36) | `math_05` |

> **Lưu ý phương pháp luận:** Trong `baseline_live.json` (lưu từ Giai đoạn 0.5), câu trả lời chỉ được lưu dạng `answer_preview[:240]`. Ở câu `ml_06`, các từ khóa `Precision`/`Recall`/`F1` nằm sau ký tự 240 nên `baseline_live.json` bị chấm `0.0` cho `ml_06`, trong khi ở ma trận Giai đoạn 1 (đã lưu toàn văn `answer`), `ml_06` đạt `1.0` ở **tất cả 8 tổ hợp** (kể cả `k=8, reorder=OFF` = `97.2%`). Do đó, so sánh trực tiếp công bằng nhất là so **từng cặp `reorder=OFF` vs `reorder=ON` ở cùng mức `k`** trong bảng Live bên dưới.

---

## 4. Kết quả Ma trận `{reorder OFF/ON} × {k = 5, 8, 16, 20}`

### 4.1. Offline Retrieval (`benchmarks/phase1_matrix_offline.json`, 199 chunks)

| Cấu hình | Hit@k / Recall@k | MRR | Ret p50 / p95 (ms) | LLM calls | `grounded_without_gold` |
|---|---:|---:|---:|---:|---|
| `k=5, reorder=OFF` | 96.7% | 0.6944 | 1.8 / 2.2 | 0 | `math_05` |
| `k=5, reorder=ON` | 96.7% | 0.6944 | 1.8 / 2.2 | 0 | `math_05` |
| `k=8, reorder=OFF` (baseline) | 96.7% | 0.6944 | 1.9 / 2.2 | 0 | `math_05` |
| `k=8, reorder=ON` | 96.7% | 0.6944 | 1.9 / 2.2 | 0 | `math_05` |
| `k=16, reorder=OFF` | **100.0%** | **0.6972** | 1.9 / 2.3 | 0 | *(không có)* |
| `k=16, reorder=ON` | **100.0%** | **0.6972** | 1.9 / 2.3 | 0 | *(không có)* |
| `k=20, reorder=OFF` | **100.0%** | **0.6972** | 1.9 / 2.3 | 0 | *(không có)* |
| `k=20, reorder=ON` | **100.0%** | **0.6972** | 1.9 / 2.3 | 0 | *(không có)* |

*Xác nhận:* `RAG_CONTEXT_REORDER=ON` **không hề làm đổi** `Hit@k`, `MRR`, hay thứ tự `SourceOut`, và không tăng độ trễ truy xuất.

---

### 4.2. Live End-to-End (`benchmarks/phase1_matrix_live.json`, `ollama:qwen3:8b`, 288 lượt gọi LLM)

| Cấu hình | Hit@k | `Acc_v2` | `Acc_legacy` | Ground | Abstain (6 câu ngoài TL) | Gen p50 / p95 (ms) | LLM calls/lượt | Đổi trạng thái (`v2` vs `baseline_live`) |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `k=5, reorder=OFF` | 96.7% | 94.4% | 86.1% | 97.2% | 100.0% | 2165.6 / 3754.1 | 1.00 | `-1 (ml_08)` / `+1 (ml_06)` |
| `k=5, reorder=ON` | 96.7% | 94.4% | 86.1% | 97.2% | 100.0% | 2254.9 / 3561.6 | 1.00 | `-1 (math_05)` / `+1 (ml_06)` |
| `k=8, reorder=OFF` | 96.7% | 97.2% | 83.3% | 97.2% | 100.0% | 2460.1 / 3592.9 | 1.00 | `-0` / `+1 (ml_06)` |
| `k=8, reorder=ON` | 96.7% | **100.0%** | 83.3% | 97.2% | 100.0% | 1956.2 / 3914.7 | 1.00 | `-0` / `+2 (ml_06, sys_09)` |
| `k=16, reorder=OFF` | 100.0% | 97.2% | 83.3% | 97.2% | 100.0% | 2600.5 / 4066.6 | 1.00 | `-0` / `+1 (ml_06)` |
| `k=16, reorder=ON` | 100.0% | 94.4% | 77.8% | 97.2% | 100.0% | 2430.4 / 4519.4 | 1.00 | `-1 (sys_05)` / `+1 (ml_06)` |
| `k=20, reorder=OFF` | 100.0% | 97.2% | 86.1% | 97.2% | 100.0% | 3094.5 / 5046.2 | 1.00 | `-0` / `+1 (ml_06)` |
| `k=20, reorder=ON` | 100.0% | 94.4% | 80.6% | 94.4% | 100.0% | 3003.2 / 5119.5 | 1.00 | `-2 (math_03, sys_03)` / `+2 (ml_06, sys_09)` |

---

## 5. Danh sách chi tiết các câu đổi trạng thái (`v2`) kèm trích đoạn

### So sánh `đúng → sai` khi thay đổi cấu hình:
1. **`k=5, reorder=OFF` — `ml_08`** (`gold_rank=3`, `prompt_pos=3`):
   - Trích đoạn: *"Nếu không chia cho $\sqrt{d_k}$ trước khi tính softmax trong cơ chế chú ý, gradient sẽ gặp trục trặc..."* (không nêu rõ từ khóa `bão hòa` / `phương sai` như ở `k=8`).
2. **`k=5, reorder=ON` — `math_05`** (`gold_rank=None`, trượt truy xuất):
   - Trích đoạn: *"Điều kiện về công bội để tổng vô hạn cấp số nhân không bị phân kỳ là $|q| < 1$..."* (LLM dùng kiến thức ngoài và viết `$|q| < 1$` thay vì `$|r| < 1$`).
3. **`k=16, reorder=ON` — `sys_05`** (`gold_rank=1`, `prompt_pos=1`):
   - Trích đoạn: *"OSPF sử dụng thuật toán định tuyến trạng thái liên kết (Link-State), trong khi RIP sử dụng thuật toán..."* (thiếu tên `Dijkstra` / `Bellman-Ford`, trong khi `k=16, reorder=OFF` trả lời đủ).
4. **`k=20, reorder=ON` — `math_03` và `sys_03`**:
   - `math_03` (`gold_rank=3`, `prompt_pos=2`): *"Áp dụng quy tắc tích phân từng phần (Integration by Parts) với thứ tự ưu tiên chọn $u$ theo quy tắc LIATE..."* (bị hút sang chunk nhiễu về quy tắc LIATE, bỏ sót công thức).
   - `sys_03` (`gold_rank=2`, `prompt_pos=20`): *"Trong giai đoạn khởi đầu kết nối, bên gửi dò băng thông bằng cách tăng nhanh kích thước cửa sổ gửi..."* (khi chunk hạng 2 bị đẩy ra tận vị trí 20, LLM lại bám chunk nhiễu gần đầu và không nêu tên `Slow Start` / `Congestion Avoidance`).

### So sánh `sai → đúng`:
1. **`ml_06`** (tất cả 8 tổ hợp): Do lưu toàn văn `answer` thay vì cắt 240 ký tự như ở `baseline_live.json`.
2. **`sys_09`** (`k=8, reorder=ON` và `k=20, reorder=ON`, `gold_rank=2`, đẩy xuống cuối prompt): Trả lời đúng ý `không mắc nghịch lý Belady` / `stack algorithm` (tuy nhiên ở `k=20, reorder=ON` lại nhầm tên thành `OPT/Belady` thay vì `LRU`).

---

## 6. Kiểm tra chỉ số bám nguồn (`grounded_without_gold_chunk`)

- **`k=5` và `k=8` (cả OFF lẫn ON):** **`math_05`** là câu duy nhất được chấm `grounded = 1.0` mặc dù chunk đáp án (`calculus_1`, trang 7) **KHÔNG nằm trong top-k ngữ cảnh gửi LLM** (`gold_rank = None`). Nguyên nhân: `qwen3:8b` trả lời đúng công thức chuỗi hình học từ kiến thức tiền huấn luyện, và câu trả lời vô tình trùng token phổ biến với các chunk Giải tích khác (`hội tụ`, `phân kỳ`, `tổng`, `chuỗi`).
- **`k=16` và `k=20`:** Không còn câu nào rơi vào `grounded_without_gold_chunk` (`[]`) vì `Hit@k = 100.0%` (`math_05` lọt vào ngữ cảnh ở hạng 12), nhưng phải đánh đổi độ trễ p95 tăng thêm `+470 ms` (ở `k=16`) đến `+1450 ms` (ở `k=20`).

---

## 7. Kết quả `pytest` & Đánh giá thẳng thắn

- **Pytest:** **25/25 tests PASSED** (`16` test cũ + `9` unit tests Giai đoạn 1) trong `56.23s`.
- **Đánh giá thẳng thắn:**
  - **Có đáng bật `RAG_CONTEXT_REORDER` không? → KHÔNG (giữ mặc định `False`).**
  - Lý do từ dữ liệu thực: Ở `k=8`, `reorder=ON` chỉ tăng +1 câu trên `v2` (`sys_09`, giữ nguyên `Acc_legacy=83.3%`, p95 tăng `+322 ms`), nhưng khi đưa vào bài kiểm tra áp lực `k=16` và `k=20` (nơi lý thuyết *Lost in the Middle* đáng lẽ phải tỏa sáng nhất), `reorder=ON` lại **giảm cả `Acc_v2` (-2.8 pp) lẫn `Acc_legacy` (-5.5 pp)** trên `qwen3:8b` vì đẩy chunk hạng 2 xuống tận cuối prompt khiến LLM bám vào chunk nhiễu ở đầu.
  - **Có nên tăng `RAG_CONTEXT_TOP_K` lên 16 hoặc 20 không? → KHÔNG (giữ mặc định `8`).** Tăng `k` lên 16–20 giúp nhặt thêm đúng 1 câu (`math_05`, `Hit@k` từ `96.7%` → `100%`), nhưng làm p95 tăng thêm `+0.5s` đến `+1.5s` mỗi lượt và không tăng `Acc_v2` so với `k=8, reorder=OFF` (`97.2%`).
  - **Hạn chế còn lại:** Bộ chấm `v2` nhạy với ký hiệu toán học (như `$|q|<1$` vs `$|r|<1$`), và `runs=1` trên LLM có thể có dao động nhỏ ở 1 câu biên (`sys_09`).

---

## 8. Đề xuất bước tiếp theo

- Giữ nguyên `RAG_CONTEXT_REORDER = False` và `RAG_CONTEXT_TOP_K = 8`.
- Chuyển sang **Giai đoạn 2: BKT (Bayesian Knowledge Tracing)** — độc lập với RAG, không ảnh hưởng độ trễ chat: thêm migration bảng `concept_mastery`, hàm BKT thuần + tham số cấu hình, cập nhật sau Quiz/Flashcards/Exercises, API `GET /api/v1/adaptive/concept-mastery`, tích hợp Adaptive Engine khi `BKT_ENABLED=True`, và tô màu node Knowledge Graph theo `p_known`.

Chờ xác nhận của bạn để chuyển sang **Giai đoạn 2**.
