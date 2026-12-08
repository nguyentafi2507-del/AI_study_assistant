# 📊 Báo cáo Giai đoạn 0.5 — Củng cố Benchmark (Corpus 199 Chunks + Live LLM 3 Runs)

> **Dự án:** Moon — AI Study Assistant  
> **Giai đoạn:** Giai đoạn 0.5 (Củng cố benchmark trước Giai đoạn 1)  
> **Ngày thực hiện:** 2026-12-07  
> **Trạng thái:** ✅ Hoàn thành · Không bật cờ nào · Không sửa logic RAG · Chờ duyệt chuyển sang Giai đoạn 1

---

## 1. Mục tiêu Giai đoạn 0.5

Khắc phục 2 hạn chế của Giai đoạn 0:
1. Mở rộng corpus từ 60 chunks lên **199 chunks** (nằm trong khoảng 150–300 chunks) kèm **chunk nhiễu gần nghĩa** (distractors) và **19/30 câu hỏi diễn đạt khác từ vựng tài liệu** (paraphrased), đảm bảo có câu mà chunk đáp án nằm ở **hạng 3–7** sau truy xuất.
2. Chạy chế độ **`--live` với LLM thật** (`ollama:qwen3:8b`), lặp **3 lần** (`108` lượt gọi LLM thật), báo cáo **trung bình ± độ lệch chuẩn (mean ± std)** và tách bạch hoàn toàn giữa **Offline Retrieval** và **Live End-to-End**.

---

## 2. Danh sách file đã thêm / sửa

| File | Trạng thái | Mô tả |
|---|---|---|
| `benchmarks/dataset.json` | Đã nâng cấp (`v2.0`) | Mở rộng lên **199 chunks** (66–67 chunks/Workspace trên 3 Workspace, 6 tài liệu), bổ sung 139 chunk nhiễu gần nghĩa (bài tập, ghi chú ôn tập, biến thể thuật toán, bảng so sánh không chứa đáp án) và 19 câu hỏi diễn đạt khác từ vựng tài liệu; giữ 6 câu ngoài tài liệu. |
| `benchmarks/run_benchmark.py` | Đã nâng cấp | Hỗ trợ `--runs N` tính `mean ± std`, thống kê phân bố thứ hạng chunk đáp án (`rank_1`, `rank_2`, `rank_3_to_7`, `rank_8_plus_or_miss`), gọi trực tiếp `build_provider(settings.LLM_PROVIDER)` ở chế độ `--live`, và tách rõ nhãn `offline_retrieval` vs `live_end_to_end`. |
| `benchmarks/baseline.json` | Đã cập nhật | Kết quả **Offline Retrieval Baseline** trên `dataset.json` v2.0 (199 chunks, mọi cờ tắt). |
| `benchmarks/baseline_live.json` | **Thêm mới** | Kết quả **Live End-to-End Baseline** (`ollama:qwen3:8b`, 3 lần chạy = 108 lượt gọi LLM thật, mọi cờ tắt). |
| `backend/tests/test_research_flags_and_benchmark.py` | Đã cập nhật | Bổ sung kiểm tra `150 <= total_chunks <= 300`. |
| `benchmarks/PHASE0_5_REPORT.md` | **Thêm mới** | File báo cáo này. |

- **Migration mới:** Không có.
- **Logic RAG & Feature flags:** Giữ nguyên 100% (`RAG_CONTEXT_REORDER=False`, `RAG_CONTEXT_TOP_K=8`, `BKT_ENABLED=False`, `RERANKER_MODE=rule`, `SELF_RAG_RELEVANCE_GRADING=False`, `SELF_RAG_GROUNDING_CHECK=False`).

---

## 3. Kết quả tách riêng: Offline Retrieval vs. Live End-to-End

### 3.1. Phần A — Offline Retrieval (`benchmarks/baseline.json`, 199 chunks)
Lệnh chạy: `.venv\Scripts\python.exe benchmarks\run_benchmark.py --output benchmarks\baseline.json`

| Chỉ số Truy xuất (Offline Retrieval) | Giá trị |
|---|---:|
| Tổng số chunks / câu hỏi | **199 chunks** · **36 câu** (30 có đáp án / 6 ngoài tài liệu) |
| **Hit@8 / Recall@8** | **96.7%** (29/30) |
| **MRR (Mean Reciprocal Rank)** | **0.6944** (giảm từ `1.0000` trên corpus sạch 60 chunks) |
| **Phân bố thứ hạng chunk đáp án (30 câu)** | Hạng 1: **14** · Hạng 2: **11** · **Hạng 3–7: 4** (`ml_06`, `ml_08`, `math_03`, `math_08` đều hạng 3) · Trượt top-8: **1** (`math_05`) |
| Độ trễ truy xuất p50 / p95 (ms) | **1.855 / 2.210 ms** |
| Số lần gọi LLM | **0** |

> **Ghi chú nguyên tắc:** Số liệu sinh câu trả lời extractive ở chế độ `offline_retrieval` (như `41.7%` accuracy hay `0.0%` từ chối bịa) **chỉ phản ánh bộ trích xuất cơ học, KHÔNG dùng để kết luận hiệu quả của các kỹ thuật tác động lên LLM (Giai đoạn 1, 4)**.

---

### 3.2. Phần B — Live End-to-End (`benchmarks/baseline_live.json`, `ollama:qwen3:8b`, 3 runs = 108 lượt gọi LLM)
Lệnh chạy: `$env:OLLAMA_BASE_URL='http://localhost:11434'; .venv\Scripts\python.exe benchmarks\run_benchmark.py --live --runs 3 --output benchmarks\baseline_live.json`

| Chỉ số Live End-to-End (`ollama:qwen3:8b`, `runs=3`) | Trung bình ± Độ lệch chuẩn |
|---|---:|
| Hit@8 / Recall@8 | **96.7% ± 0.0%** |
| MRR (Mean Reciprocal Rank) | **0.6944** |
| **Độ chính xác câu trả lời (tổng 36 câu)** | **83.3% ± 0.0%** (30/36) |
| **Độ chính xác câu công thức LaTeX (18 câu)** | **90.0% ± 0.0%** |
| **Tỷ lệ bám nguồn (Grounding / Faithfulness)** | **97.2% ± 0.0%** (35/36) |
| **Tỷ lệ từ chối bịa (6 câu ngoài tài liệu)** | **100.0% ± 0.0%** (**6/6** ở cả 3 lần chạy) |
| Độ trễ truy xuất p50 / p95 (ms) | **3.19 ± 0.86 / 7.03 ± 0.33 ms** |
| **Độ trễ sinh câu trả lời p50 / p95 (ms)** | **2224.53 ± 172.49 / 3773.02 ± 573.89 ms** |
| **Tổng độ trễ p50 / p95 (ms)** | **2227.82 ± 171.90 / 3778.11 ± 574.63 ms** |
| **Số lần gọi LLM trung bình / lượt** | **1.00** (tổng **108** lượt cho 3 runs) |

---

## 4. So sánh trọng tâm & Phân tích lỗi thực tế

### 4.1. Tỷ lệ từ chối bịa: Live LLM thật vs. Offline Extractive
| Chế độ | Tỷ lệ từ chối bịa (6 câu ngoài tài liệu) | Diễn giải |
|---|---:|---|
| Offline extractive (`baseline.json`) | **0.0%** (0/6) | Do bộ trích xuất cơ học luôn lấy `retrieved[0]` khi có bất kỳ từ khóa chung nào trùng. |
| **Live LLM `ollama:qwen3:8b` (`baseline_live.json`)** | **100.0% ± 0.0%** (**6/6** cả 3 runs) | Khi dùng LLM thật kèm prompt ràng buộc bám tài liệu, `qwen3:8b` **từ chối bịa hoàn hảo 6/6** ngay cả khi retriever trả về các chunk nhiễu có từ khóa chung! |

> **Kết luận quan trọng:** Nếu trước đó chỉ dựa vào số liệu offline (`0/6`), ta đã đánh giá sai mức độ cấp thiết của Self-RAG Relevance Grading. Trên LLM thật, tỷ lệ từ chối bịa với câu hoàn toàn ngoài phạm vi đã đạt `100%` (6/6).

### 4.2. Phân tích 6 câu bị chấm `0.0` ở Live End-to-End (`30/36 = 83.3%`)
Kiểm tra trực tiếp `per_question` trong `benchmarks/baseline_live.json`:
1. **`math_05` (`gold_rank = None` — Trượt truy xuất thật):** Retriever không đưa được chunk đáp án vào top-8 (`Hit@8 = 29/30`), nhưng `qwen3:8b` **vẫn trả lời đúng công thức chuỗi hình học `$|r| < 1$` từ kiến thức tiền huấn luyện (pretraining leakage)** dù prompt cấm dùng kiến thức ngoài. Đây là trường hợp thực tế đáng chú ý cho **Giai đoạn 4 (`SELF_RAG_GROUNDING_CHECK`)** và **Giai đoạn 3 (Cross-encoder)**.
2. **`math_03`, `sys_03`, `sys_04`, `sys_09`, `sys_10` (5 câu bị chấm chặt bởi bộ chấm từ khóa):** `qwen3:8b` thực tế đã trả lời **đúng bản chất và ngắn gọn** (ví dụ `sys_10`: *"Hiện tượng này được gọi là Thrashing (trích dẫn từ Nguyen_ly_He_Dieu_Hanh.pdf, trang 7)."*), nhưng bộ chấm `required_keywords` hiện yêu cầu khớp ≥ 60% của 3–4 từ khóa (ví dụ bắt phải nhắc thêm cả `paging` và `working set`), dẫn đến bị chấm `0.0`.
3. **Độ lệch chuẩn `std = 0.0%` trên chất lượng giữa 3 lần chạy:** Do Ollama mặc định nhiệt độ thấp / câu trả lời ổn định; độ biến thiên chủ yếu nằm ở độ trễ sinh (`±172 ms` ở p50 và `±574 ms` ở p95).

---

## 5. Đánh giá thẳng thắn & Hạn chế còn lại

- **Chất lượng bộ benchmark v2.0:** Đạt đủ yêu cầu Giai đoạn 0.5 (199 chunks, có distractor gần nghĩa, 19 câu paraphrased, 4 câu ở hạng 3, 1 câu trượt top-8, `MRR = 0.6944`, có baseline live 3 runs với `mean ± std`).
- **Hạn chế của bộ chấm tự động (`required_keywords`):** Chấm từ khóa cứng hơi khắt khe với câu trả lời đúng nhưng súc tích (gây 5 false-negative trong 6 câu `0.0` ở live baseline). Các giai đoạn sau vẫn so sánh công bằng được trên cùng thước đo này, nhưng khi phân tích nên đọc kèm `per_question` thay vì chỉ nhìn duy nhất 1 con số.
- **Hạn chế về retrieval ở offline vs Qdrant thật:** Phần truy xuất trong runner dùng TF-IDF cosine + `bm25_rank` + `rrf_fuse` + `rerank_candidates` (không qua Qdrant embedding server `nomic-embed-text`) để chạy độc lập và tái lập 100%.

---

## 6. Kết quả Pytest & Đề xuất bước tiếp theo

- **Pytest:** **16/16 tests PASSED** (`13` test cũ + `3` test Giai đoạn 0/0.5) trong `56.39s`.
- **Đề xuất bước tiếp theo:** Chuyển sang **Giai đoạn 1: Lost in the Middle** (hàm thuần sắp xếp lại thứ tự chunk trong prompt khi `RAG_CONTEXT_REORDER=true`, giữ nguyên `SourceOut`, hỗ trợ `RAG_CONTEXT_TOP_K`, chạy ma trận benchmark trên cả **Offline Retrieval** và **Live End-to-End** so với `baseline.json` & `baseline_live.json`).

Chờ xác nhận của bạn để bắt đầu **Giai đoạn 1**.
