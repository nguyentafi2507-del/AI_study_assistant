# 📊 Báo cáo Giai đoạn 0 — Nền tảng Đo lường & Cờ Cấu hình

> **Dự án:** Moon — AI Study Assistant  
> **Giai đoạn:** Giai đoạn 0 (theo `MOON_RESEARCH_INTEGRATION_PROMPT.md`)  
> **Ngày thực hiện:** 2026-12-07  
> **Trạng thái:** ✅ Hoàn thành · Chờ duyệt chuyển sang Giai đoạn 1

---

## 1. Mục tiêu Giai đoạn 0

Xây dựng hệ thống **feature flags** mặc định tắt để kiểm soát độc lập các kỹ thuật nghiên cứu ở các giai đoạn 1–4, đồng thời thiết lập **bộ benchmark tái lập được** và lưu kết quả **baseline chuẩn** (`benchmarks/baseline.json`) để mọi giai đoạn sau có thước đo đối chiếu khách quan mà không làm thay đổi hành vi hiện tại của hệ thống.

---

## 2. Toàn bộ thay đổi đã thực hiện

### 2.1. Các file đã thêm mới
| File | Vai trò |
|---|---|
| `benchmarks/dataset.json` | Bộ dữ liệu chuẩn gồm **36 câu hỏi** tiếng Việt (30 câu có đáp án + trang nguồn kỳ vọng, 18 câu có công thức LaTeX, 6 câu ngoài tài liệu để đo chống bịa) trên **3 Workspace mẫu** (6 tài liệu, 60 chunks): *Machine Learning & Deep Learning*, *Giải tích & Đại số tuyến tính*, *Mạng máy tính & Hệ điều hành*. |
| `benchmarks/run_benchmark.py` | Script chạy benchmark bằng 1 lệnh duy nhất, nhận toàn bộ feature flags qua CLI, đo riêng độ trễ truy xuất & sinh câu trả lời (`p50`/`p95`), số lần gọi LLM, xuất cả JSON lẫn bảng Markdown, hỗ trợ `--compare benchmarks/baseline.json` và chế độ `--live` gọi LLM thật. |
| `benchmarks/baseline.json` | File kết quả baseline chuẩn (chạy thực tế với toàn bộ cờ ở trạng thái mặc định). |
| `backend/tests/test_research_flags_and_benchmark.py` | 3 bài test Pytest kiểm tra: (1) 6 cờ cấu hình mặc định TẮT, (2) tính toàn vẹn của 36 câu hỏi & ánh xạ đúng workspace/tài liệu/trang nguồn, (3) chạy runner với override cờ và kiểm tra schema `baseline.json`. |

### 2.2. Các file đã chỉnh sửa
| File | Nội dung thay đổi |
|---|---|
| `backend/app/config.py` | Bổ sung 6 cờ cấu hình vào `Settings` (tất cả mặc định TẮT / giữ nguyên giá trị hiện tại). |
| `.env.example` | Khai báo đầy đủ 6 biến môi trường mẫu tương ứng. |
| `STRUCTURE.md` | Cập nhật thư mục `benchmarks/` và file test mới (`5 files · 16 tests`). |
| `WORKFLOW.md` | Bổ sung mục 9 mô tả luồng đo lường & cờ cấu hình Giai đoạn 0. |
| `ROADMAP.md` | Ghi nhận hoàn thành Giai đoạn 0 và bổ sung mục thiết kế (chưa code) cho **GraphRAG-lite** (§8) và **Semantic Cache / GPTCache** (§9). |

### 2.3. Migration cơ sở dữ liệu
- **Không có migration mới** (Giai đoạn 0 không thay đổi schema PostgreSQL).

---

## 3. Danh sách Feature Flags & Giá trị mặc định

| Cờ cấu hình | Kiểu | Mặc định | Ý nghĩa |
|---|---|---|---|
| `RAG_CONTEXT_REORDER` | `bool` | `False` | Bật/tắt sắp xếp lại thứ tự chunk kiểu *Lost in the Middle* (Giai đoạn 1). |
| `RAG_CONTEXT_TOP_K` | `int` | `8` | Số lượng chunk truy xuất đưa vào ngữ cảnh (khớp `total_k=8` hiện tại của `search_documents` và `rerank_candidates`). |
| `BKT_ENABLED` | `bool` | `False` | Bật/tắt theo dõi mức nắm vững từng khái niệm bằng Bayesian Knowledge Tracing (Giai đoạn 2). |
| `RERANKER_MODE` | `"rule" \| "cross_encoder"` | `"rule"` | Chọn bộ reranker: giữ nguyên reranker luật đa tín hiệu làm mặc định & fallback (Giai đoạn 3). |
| `SELF_RAG_RELEVANCE_GRADING` | `bool` | `False` | Bật/tắt bước LLM chấm độ liên quan theo batch & viết lại truy vấn tối đa 1 lần (Giai đoạn 4). |
| `SELF_RAG_GROUNDING_CHECK` | `bool` | `False` | Bật/tắt mở rộng `MAGiCore Reviewer` kiểm tra bám nguồn và gắn số trang (Giai đoạn 4). |

---

## 4. Kết quả kiểm thử & Benchmark thực tế

### 4.1. Kết quả Pytest
Lệnh chạy: `pytest tests/ -v` (tại `backend/`)
- **Kết quả:** **16/16 tests PASSED** (`13` test cũ giữ nguyên đều qua + `3` test mới của Giai đoạn 0).
- **Thời gian chạy:** `57.12s`.

### 4.2. Kết quả Baseline (`benchmarks/baseline.json`)
Lệnh chạy: `.venv\Scripts\python.exe benchmarks\run_benchmark.py --output benchmarks\baseline.json`  
Chế độ chạy: `offline_retrieval_extractive` (mọi cờ cấu hình ở trạng thái mặc định).

| Chỉ số | Giá trị Baseline |
|---|---:|
| Tổng số câu hỏi (có đáp án / ngoài tài liệu) | **36** (30 / 6) |
| Hit@8 / Recall@8 (theo đúng tài liệu & trang nguồn kỳ vọng) | **100.0%** |
| MRR (Mean Reciprocal Rank) | **1.0000** |
| Độ chính xác câu trả lời (tổng 36 câu) | **83.3%** |
| Độ chính xác câu có công thức LaTeX (18 câu) | **100.0%** |
| Tỷ lệ bám nguồn (Grounding / Faithfulness) | **83.3%** |
| Tỷ lệ từ chối bịa (6 câu ngoài tài liệu) | **0.0%** (0/6) |
| Độ trễ truy xuất p50 / p95 (ms) | **0.712 / 0.903 ms** |
| Độ trễ sinh câu trả lời p50 / p95 (ms) | **0.019 / 0.030 ms** |
| Tổng độ trễ p50 / p95 (ms) | **0.731 / 0.926 ms** |
| Số lần gọi LLM trung bình / lượt | **0.00** (tổng 0) |

---

## 5. Đánh giá thẳng thắn

### 5.1. Điểm mạnh đã xác nhận
1. **Không gây hồi quy (Zero regression):** Toàn bộ 13 bài test cũ qua 100%, mọi cờ mặc định tắt nên hành vi hệ thống hiện tại giữ nguyên hoàn toàn.
2. **Truy xuất Hybrid Search hiện tại rất mạnh trên corpus sạch:** Kết hợp Vector + BM25 tiếng Việt → RRF (`k=60`) → Rule Reranker đạt **Hit@8 = 100%, MRR = 1.0000** với độ trễ truy xuất `< 1 ms` trên 3 Workspace mẫu (60 chunks).
3. **Hạ tầng so sánh sẵn sàng:** Từ Giai đoạn 1 trở đi chỉ cần chạy 1 lệnh kèm cờ và `--compare benchmarks/baseline.json` để có ngay bảng so sánh delta.

### 5.2. Điểm yếu lộ rõ từ số liệu Baseline
- **Tỷ lệ từ chối bịa (Unanswerable Abstention) = 0.0% (0/6):** Đây là nguyên nhân duy nhất khiến tổng độ chính xác và độ bám nguồn dừng ở `83.3%`.
- **Nguyên nhân gốc rễ:** Trong `backend/app/ai/retrieval.py`, hàm `rerank_candidates` chuẩn hóa `base_norm = rrf_score / max_rrf`. Do đó, ngay cả khi câu hỏi hoàn toàn nằm ngoài tài liệu (ví dụ hỏi về *Mamba*, *PPO*, *Biến đổi Laplace*, *QUIC*, *Raft*), chỉ cần trùng 1 từ chung chung như *"thuật toán"*, *"định lý"*, *"giao thức"* thì ứng viên đứng đầu vẫn nhận `base_norm = 1.0` và được đưa vào prompt trả lời.
- **Ý nghĩa cho lộ trình:** Số liệu baseline xác nhận **Giai đoạn 4 (`SELF_RAG_RELEVANCE_GRADING`)** nhắm trúng điểm yếu lớn nhất hiện tại của pipeline truy xuất.

### 5.3. Rủi ro & những gì CHƯA kiểm chứng được ở Giai đoạn 0
1. **Chưa chạy chế độ `--live` với LLM thật:** Trong môi trường chạy lệnh hiện tại chưa kết nối tới Ollama (`qwen3:8b`) hay Gemini/OpenAI API nên `generation_p50/p95` và `llm_calls` phản ánh chế độ `offline_retrieval_extractive`. Khi máy có chạy Ollama hoặc cấu hình API key, cần chạy thêm:
   ```bash
   python benchmarks/run_benchmark.py --live --output benchmarks/baseline_live.json
   ```
   để có mốc đo thực cho thời gian sinh LLM và hiệu ứng *Lost in the Middle* trên câu trả lời dài.
2. **Kích thước corpus mẫu (20 chunks/Workspace):** Corpus hiện tại đủ sạch để kiểm tra đường ống và phát hiện lỗ hổng câu ngoài tài liệu, nhưng nhỏ hơn tài liệu thực tế hàng trăm trang. Trước khi quyết định có cần triển khai **Giai đoạn 3 (Cross-encoder)** hay không, cần đánh giá thêm trên tập có nhiều chunk nhiễu/gần nghĩa hơn.

---

## 6. Cách chạy lại Benchmark

```bash
# Chạy baseline mặc định (offline, tái lập được, không cần LLM/mạng)
python benchmarks/run_benchmark.py --output benchmarks/baseline.json

# So sánh một tổ hợp cờ bất kỳ với baseline
python benchmarks/run_benchmark.py --rag-context-reorder --rag-context-top-k 5 --compare benchmarks/baseline.json

# Chạy với LLM thật theo cấu hình trong .env
python benchmarks/run_benchmark.py --live --compare benchmarks/baseline.json
```

---

## 7. Đề xuất bước tiếp theo

- **Giai đoạn 1 — Lost in the Middle:** Viết hàm thuần sắp xếp lại thứ tự chunk trong prompt (hạng 1 ở đầu, hạng 2 ở cuối, chunk yếu dồn vào giữa) khi `RAG_CONTEXT_REORDER=true`, giữ nguyên thứ tự `SourceOut` hiển thị cho người dùng, hỗ trợ chỉnh `RAG_CONTEXT_TOP_K` (thử ma trận `{reorder tắt/bật} × {k = 8, 5}`), viết unit test và đối chiếu với `benchmarks/baseline.json`.
