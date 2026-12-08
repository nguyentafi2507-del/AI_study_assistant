# 🔬 BÁO CÁO KIỂM CHỨNG `num_ctx` & CẮT NGẦM PROMPT — `benchmarks/NUMCTX_FOLLOWUP_REPORT.md`

> **Nhánh thực thi:** `fix/numctx-followup` (tách từ `integration/real-doc-quality` tại `e992a88`; **KHÔNG merge vào `main`**)  
> **Ngày hoàn tất:** `2026-12-08`  
> **Cấu hình mặc định giữ nguyên:** **100% cờ nghiên cứu TẮT** (`RAG_CONTEXT_REORDER=False`, `BKT_ENABLED=False`, `SELF_RAG_GROUNDING_CHECK=False`, `RAG_LOG_PROMPT_STATS=False`, `RAG_WARN_PROMPT_TRUNCATION=False`), **`OLLAMA_NUM_CTX=None`** (không đổi hành vi mặc định).  
> **Cấu hình đo live:** Ollama local `qwen3:8b`, Qdrant thật (`localhost:6333`), embedding `qwen3-embedding:0.6b` (1024-dim), **`temperature = 0.0`** cố định (xác định tuyệt đối; không nhiễu ngẫu nhiên).

---

## 1. Bảng trạng thái 7 hạng mục

| Việc | Hạng mục | Trạng thái | Tóm tắt kết quả |
|---:|---|---|---|
| 1 | Dùng số token **thật** (`prompt_eval_count` / `eval_count`) của Ollama | `DONE` | Đọc & lưu `last_usage` trong `ollama_provider.py`; `prompt_stats.py` & `diagnose_rag.py` ưu tiên số thật, fallback ước lượng; sai số ước lượng cũ TB **23.88 token (8.40%)**, tối đa **114 token (18.07%)** trên 24 prompt tiếng Việt. |
| 2 | Thử nghiệm kim trong đống rơm (`num_ctx=4096`) | `DONE` | Với prompt `7315` token (`temperature=0.0`, 5 lượt/vị trí): **Đầu 0/5**, **Giữa 0/5**, **Cuối 5/5** (`prompt_eval_count=2050`). Ollama **cắt phần ĐẦU và GIỮA**, chỉ giữ **CUỐI** → **lỗi nghiêm trọng** khi prompt Agent > `4096`. |
| 3 | So sánh chất lượng 66 câu v3 (`4096` vs `8192`) + tác động cắt ngầm trên prompt dài + VRAM/độ trễ | `DONE` | 66 câu v3 (chunk ngắn): **0/66 bị cắt** (`pec` max `1068`), accuracy giống hệt (`v3 = 93.94%`), độ trễ p95 tăng từ `4.17s` (`4096`) lên `7.45s` (`8192`). Trên **12 câu prompt dài ~6650 token** (12/12 bị cắt ở `4096`): `v3` tăng từ **9/12 (75.0%) → 12/12 (100.0%)** (**+3 câu** đổi `sai→đúng`, 0 câu `đúng→sai`). VRAM `16384` tràn `1.47 GB` sang RAM. |
| 4 | Chạy lại ma trận Phase 1 (`num_ctx=8192`), kiểm tra grounding FP, rà soát toàn bộ file live & kết luận bài báo | `DONE` | Ma trận Phase 1 ở `8192`: **0/36 câu bị cắt** ở cả 8 ô (`k=20` max `pec=1936`); chênh lệch reorder cao nhất chỉ `+1` câu (`k=16`). Grounding FP trên 57 câu đúng có nguồn ở `8192`: **2/57 (3.51% ≤ 10%)**. **Toàn bộ kết luận các bài báo trước đều GIỮ NGUYÊN.** |
| 5 | Mặc định an toàn cho Ollama, cảnh báo khởi động & đề xuất cho con người quyết | `DONE` | Giữ `OLLAMA_NUM_CTX=None`; thêm cảnh báo khởi động **log đúng 1 lần** (`warn_ollama_default_num_ctx_once`); cập nhật `.env.example` & `ROADMAP.md`; lập đề xuất chọn `6144` / `8192` kèm đối chiếu Gemini/OpenAI/Groq. |
| 6 | Đo baseline tầng lỗi đầu tiên trên tài liệu thật (`benchmarks/real_docs/`) | `SKIPPED (chưa có tài liệu/câu hỏi thật)` | `benchmarks/real_docs/` và `benchmarks/real_questions.json` chưa tồn tại; không tự bịa dữ liệu. |
| 7 | Đối soát số test `40 → 41 → 49 → 51` | `DONE` | Khớp chính xác theo từng commit (`151b6ba` = 40 → `a42c9c6` = 41 → `0601e4b` = 49 → nhánh này = **51**). **0 test cũ bị sửa hoặc xóa.** Đã cập nhật ghi chú trong `benchmarks/REAL_DOC_REPORT.md`. |

---

## 2. Việc 1 — Số token thật của Ollama vs ước lượng cũ (`benchmarks/numctx_items1_2_eval.json`)

### 2.1. Thay đổi kỹ thuật
- `backend/app/ai/ollama_provider.py`: ghi `self.last_usage = {"prompt_eval_count": ..., "eval_count": ...}` cho cả `generate()`, `stream()` (chunk cuối `done=True`), và `generate_structured()`. Khi Ollama không trả (hoặc phiên bản khác), `last_usage` rỗng và hệ thống fallback an toàn không gây lỗi.
- `backend/app/ai/prompt_stats.py`: `inspect_prompt_stats()` nhận thêm `prompt_eval_count` và `eval_count` làm **nguồn chính** (`token_source="ollama_actual"`), chỉ dùng ước lượng `ceil(chars / 3.2)` (`token_source="estimated"`) khi không có số thật. Phát hiện cắt prompt khi `prompt_eval_count >= effective_num_ctx - 8` hoặc `estimated_tokens > effective_num_ctx` (ghi nhận thêm hiện tượng thực tế ở Việc 2: khi tràn `4096`, Ollama `qwen3:8b` thậm chí trả `prompt_eval_count = 2050` — tức cắt xuống ~50% `num_ctx`, nên kết hợp kiểm tra `estimated_tokens > effective_num_ctx` là thiết yếu).
- `tools/diagnose_rag.py` & `benchmarks/run_benchmark.py`: cập nhật dùng số thật và lưu `num_ctx`, `prompt_eval_count`, `eval_count` cho **mọi câu** khi chạy benchmark live.

### 2.2. Sai số của bộ ước lượng cũ trên 24 prompt tiếng Việt (`temperature=0.0`)

| Chỉ số (n = 24 prompt tiếng Việt, 218–1744 ký tự) | Giá trị đo thật |
|---|---:|
| Sai số tuyệt đối trung bình (`mean_abs_error`) | **23.88 token** |
| Sai số tuyệt đối lớn nhất (`max_abs_error`) | **114 token** (prompt #24: ước lượng `517` vs thật `631`) |
| Sai số tương đối trung bình (`mean_rel_error`) | **8.40%** |
| Sai số tương đối lớn nhất (`max_rel_error`) | **18.07%** (prompt #24) |

> **Kết luận Việc 1:** Bộ ước lượng `chars / 3.2` lệch tới **18.07%** trên tiếng Việt có dấu / ký hiệu toán học. Việc ưu tiên `prompt_eval_count` thật của Ollama và chỉ fallback ước lượng khi thiếu số đếm là cần thiết.

---

## 3. Việc 2 — Thử nghiệm kim trong đống rơm: Ollama cắt phần nào? (`benchmarks/numctx_items1_2_eval.json`)

- **Thiết lập:** `qwen3:8b`, `num_ctx = 4096`, `temperature = 0.0`, 5 lượt/vị trí. Prompt dài **`7315` token thật** (đo ở `num_ctx=8192`), chứa đúng 1 mã bí mật **`XK-4471`** đặt ở **đầu**, **giữa**, hoặc **cuối** văn bản đệm, sau đó hỏi model nhắc lại mã.

| Vị trí đặt kim `XK-4471` | Số token thật (đo ở `8192`) | `prompt_eval_count` trả về ở `4096` | Tỷ lệ thấy kim (5 lượt) | Phản hồi thực tế của model |
|---|---:|---:|---:|---|
| **Đầu (Start)** | `7315` | `2050` | **0 / 5 (0%)** | *"Từ những đoạn văn bạn cung cấp, ta có thể nhận thấy rằng mỗi đoạn đều giống nhau..."* (không thấy mã) |
| **Giữa (Middle)** | `7315` | `2050` | **0 / 5 (0%)** | Giống hệt trên — không thấy mã |
| **Cuối (End)** | `7315` | `2050` | **5 / 5 (100%)** | *"Mã bí mật trong văn bản là: **XK-4471**."* |

### Kết luận & Đối chiếu với `backend/app/ai/agent/graph.py`
1. **Hành vi cắt của Ollama (`qwen3:8b` ở `num_ctx=4096`):** Khi prompt vượt `num_ctx`, Ollama **cắt bỏ phần ĐẦU và phần GIỮA**, chỉ giữ lại phần **CUỐI** (~2050 token khi tràn `4096`).
2. **Đối chiếu cấu trúc prompt Agent thật trong `backend/app/ai/agent/graph.py` (`L81–L86`, `L244–L249`, `L335–L338`):**
   - **Phần ĐẦU (`SystemMessage`):** `AGENT_SYSTEM_PROMPT` + `{language_instruction}` + `{tutor_mode_instruction}` + `{knowledge_policy_instruction}` (chính sách ưu tiên tài liệu / chống bịa) + `{memory_context}` (hồ sơ người học).
   - **Phần GIỮA:** Lịch sử hội thoại cũ và các **chunk truy xuất hạng cao (rank 1–4)** khi chèn vào ngữ cảnh.
   - **Phần CUỐI (`HumanMessage`):** Câu hỏi hiện tại của người dùng.
3. **Mức độ nghiêm trọng:** **LỖI NGHIÊM TRỌNG.** Khi prompt vượt `4096` (xảy ra thường xuyên trên PDF thật với `chunk_size=800` + `top_k=8` + lịch sử chat), toàn bộ **chỉ thị hệ thống, chế độ gia sư, chính sách chống bịa đặt (`allow_external=False`) và các chunk xếp hạng cao nhất đều bị cắt ngầm** mà không có bất kỳ lỗi HTTP nào.

---

## 4. Việc 3 — Cắt prompt có làm câu trả lời tệ hơn không?

### 4.1. Bộ 66 câu RAG của Benchmark v3 (`v3_live_ctx4096.json` vs `v3_live_ctx8192.json`, `temperature=0.0`)

| Chỉ số (66 câu RAG, Qdrant + `qwen3-embedding:0.6b` + `qwen3:8b`) | `num_ctx = 4096` | `num_ctx = 8192` | Chênh lệch (`8192 − 4096`) |
|---|---:|---:|---:|
| Số câu bị cắt (`truncated`) | **0 / 66** | **0 / 66** | `0` |
| `prompt_eval_count` (min / avg / max) | `711 / 862.7 / 1068` | `711 / 862.7 / 1068` | `0` |
| `Hit@8` / `MRR` | `98.36%` / `0.7433` | `98.36%` / `0.7433` | `+0.00 pp` |
| `answer_accuracy_v3` | **93.94% (62/66)** | **93.94% (62/66)** | `+0.00 pp` |
| `answer_accuracy_v2` | **92.42% (61/66)** | **92.42% (61/66)** | `+0.00 pp` |
| `answer_accuracy_legacy` | **87.88% (58/66)** | **87.88% (58/66)** | `+0.00 pp` |
| `grounding_rate` | **93.94%** | **93.94%** | `+0.00 pp` |
| `unanswerable_abstention_rate` (5 câu) | **100.0% (5/5)** | **100.0% (5/5)** | `+0.00 pp` |
| Số câu đổi trạng thái (`v3`) | — | **0 câu** (`[]`) | `0` |
| Độ trễ sinh câu trả lời **p50 / p95** | **2711 ms / 4166 ms** | **4584 ms / 7454 ms** | **`+1873 ms` / `+3288 ms`** |

- **4 câu sai ở cả hai mức (không phải do cắt prompt, `pec ≤ 1008`):** `sys_09` (`pec=798`), `ml_v3_07` (`pec=861`), `math_v3_09` (`pec=1008`), `math_v3_10` (`pec=977`).
- **`sys_11`:** `answerable=True` (sau khi sửa nhãn v3), `score_v2 = 1.0`, `score_v3 = 1.0`, `pec = 846`.
- **Phân tách nhóm câu không bị cắt:** Vì chunk của `dataset_v3.json` ngắn (~200–350 ký tự), **66/66 câu đều nằm trong nhóm không bị cắt (`pec ≤ 1068 ≪ 4096`)** → kết quả chất lượng giống hệt nhau, chỉ lộ rõ chi phí độ trễ khi cấp phát KV-cache lớn hơn trên GPU 6 GB (`+3.29s` ở p95).

### 4.2. Nhóm câu bị cắt thực sự — Thử nghiệm 12 câu prompt dài ~6650 token (`benchmarks/numctx_items3b_4_eval.json`, `temperature=0.0`)
Để kiểm chứng nhóm câu **bị cắt** đúng như kịch bản tài liệu thật (`chunk_size=800` + Agent prompt dài), chạy 12 câu đại diện trên cả 3 lĩnh vực (`ml_01`, `ml_05`, `ml_v3_04`, `ml_v3_05`, `math_01`, `math_04`, `math_v3_03`, `math_v3_05`, `sys_01`, `sys_06`, `sys_v3_04`, `sys_v3_08`) với prompt thật dài `6636–6701` token:

| Cấu hình | Số câu bị cắt | `prompt_eval_count` | `answer_accuracy_v3` | Câu `sai → đúng` (`4096 → 8192`) | Câu `đúng → sai` |
|---|---:|---:|---:|---|---|
| `num_ctx = 4096` | **12 / 12** | `2050` (bị cắt đầu & giữa) | **75.0% (9/12)** | — | — |
| `num_ctx = 8192` | **0 / 12** | `6636 – 6701` | **100.0% (12/12)** | **3 câu:** `ml_v3_04`, `sys_v3_04`, `sys_v3_08` | **0 câu (`[]`)** |

**Đọc thủ công 3 câu đổi trạng thái (`sai → đúng` khi không bị cắt; toàn văn lưu trong `benchmarks/numctx_items3b_4_eval.json`):**
1. **`ml_v3_04` (Công thức kích thước ảnh sau Conv2D):**
   - *Ở `4096` (bị cắt, `score_v3 = 0.0`):* Bị mất chunk chuẩn và chỉ thị hệ thống; trả về công thức từ trí nhớ nội tại viết `W + 2P - K` thay vì chuẩn ký hiệu `O = floor((W - K + 2P)/S) + 1` và thiếu cấu trúc trình bày chuẩn của Moon.
   - *Ở `8192` (không bị cắt, `score_v3 = 1.0`):* Trích đúng công thức `O = floor((W - K + 2P)/S) + 1`, đầy đủ ký hiệu `O, W, K, P, S` và trình bày đúng chuẩn gia sư Moon.
2. **`sys_v3_04` (Copy-on-Write khi gọi `fork()`):**
   - *Ở `4096` (bị cắt, `score_v3 = 0.0`):* Dài dòng lan man từ trí nhớ ngoài, diễn đạt lệch thuật ngữ chuẩn trong tài liệu (*"quá trình cha/con"*, *"tách (split) trang"*), mất chỉ thị ngắn gọn & bám nguồn.
   - *Ở `8192` (không bị cắt, `score_v3 = 1.0`):* Bám sát tài liệu nguồn: *"chia sẻ cùng một bộ nhớ vật lý ở chế độ chỉ đọc ... chỉ khi ghi vào một trang bộ nhớ mới sao chép trang đó sang bộ nhớ riêng"*.
3. **`sys_v3_08` (Vì sao không lưu mật khẩu vào Payload của JWT):**
   - *Ở `4096` (bị cắt, `score_v3 = 0.0`):* Bỏ sót ý cốt lõi trong tài liệu (**mã hóa `Base64Url`**, ai cũng giải mã được), chỉ nói chung chung *"không được mã hóa (trừ khi bạn sử dụng mã hóa nội dung)"*.
   - *Ở `8192` (không bị cắt, `score_v3 = 1.0`):* Nêu đúng điểm mấu chốt từ chunk: *"Payload được mã hóa bằng **Base64Url** (không phải mã hóa bí mật), có thể bị giải mã dễ dàng"*.

> **Kết luận Việc 3:** Cắt ngầm prompt ở `num_ctx=4096` **làm giảm chất lượng trả lời rõ rệt** (**+3 câu** cải thiện trên 12 câu bị cắt, đạt ngưỡng bằng chứng ≥ 3 câu, 0 câu tụt hạng), đồng thời làm mất cấu trúc gia sư Moon vì `AGENT_SYSTEM_PROMPT` ở đầu prompt bị cắt bỏ.

### 4.3. Hồ sơ VRAM thực tế theo `num_ctx` (`GET /api/ps`, `qwen3:8b` trên GPU 6 GB)

| `num_ctx` | `size_vram_mb` | `size_total_mb` | Tỷ lệ chạy trên GPU | Nhận xét |
|---:|---:|---:|---:|---|
| `4096` | `5327.8 MB` | `5327.8 MB` | **100% GPU** | Nhanh nhất (p50 `2.71s`, p95 `4.17s`), nhưng cắt ngầm khi prompt > `4096`. |
| `6144` | `5617.8 MB` | `5617.8 MB` | **100% GPU** | Dư ~380 MB VRAM; đủ cho prompt Agent + top-8 chunk 800 ký tự (`~5113` token). |
| `8192` | `5907.8 MB` | `5907.8 MB` | **100% GPU** | Sát trần VRAM 6 GB; độ trễ p50 `4.58s` / p95 `7.45s` (+3.29s p95 so với `4096`). |
| `16384` | `6002.6 MB` | `7474.2 MB` | **Tràn `1471.6 MB` sang RAM** | **Không khuyến nghị** trên máy 6 GB VRAM (CPU offload làm chậm nặng). |

---

## 5. Việc 4 — Chạy lại ma trận Phase 1, Grounding, Rà soát file live & Kết luận bài báo

### 5.1. Ma trận Phase 1 chạy lại ở `num_ctx = 8192` (`temperature = 0.0`, `benchmarks/numctx_items3b_4_eval.json`)
Toàn bộ **8 tổ hợp × 36 câu** đều có **`0/36` câu bị cắt** (`max_prompt_eval_count` ở `k=20` chỉ là `1936 ≪ 8192`), nên `8192` đã hoàn toàn đủ lớn và loại bỏ hoàn toàn nhiễu cắt prompt:

| Tổ hợp (`k`, `reorder`) | Max `pec` | Bị cắt | `v2` (cũ `phase1_matrix_live.json`) | `v2` mới (`8192`) | `v3` mới (`8192`) | Gen p50 / p95 (`8192`) | Câu đổi trạng thái (`off → on` ở `8192`) |
|---|---:|---:|---:|---:|---:|---:|---|
| `k=5`, `off` | `662` | `0/36` | `94.44%` | `91.67%` | `94.44%` | `1.94s / 3.57s` | — |
| `k=5`, `on` | `662` | `0/36` | `94.44%` | `91.67%` | `94.44%` | `1.99s / 3.45s` | `sai→đúng`: `ml_08`; `đúng→sai`: `sys_05` (**net `0`**) |
| `k=8`, `off` | `901` | `0/36` | `97.22%` | `97.22%` | `97.22%` | `2.26s / 3.60s` | — |
| `k=8`, `on` | `901` | `0/36` | `100.00%` | `97.22%` | `97.22%` | `2.12s / 4.42s` | **0 câu đổi** (**net `0`**) |
| `k=16`, `off` | `1600` | `0/36` | `97.22%` | `97.22%` | `97.22%` | `2.85s / 4.30s` | — |
| `k=16`, `on` | `1600` | `0/36` | `94.44%` | `100.00%` | `100.00%` | `2.63s / 4.71s` | `sai→đúng`: `sys_09`; `đúng→sai`: `[]` (**net `+1`**) |
| `k=20`, `off` | `1936` | `0/36` | `97.22%` | `97.22%` | `97.22%` | `2.80s / 4.64s` | — |
| `k=20`, `on` | `1936` | `0/36` | `94.44%` | `97.22%` | `97.22%` | `2.90s / 4.90s` | `sai→đúng`: `sys_09`; `đúng→sai`: `sys_03` (**net `0`**) |

**Theo dõi 6 câu trọng điểm (`v3` ở `num_ctx=8192`):**
- `math_03`, `math_05`: **1.0** ở cả 8 ô (`off` lẫn `on`).
- `ml_08`: `0.0 → 1.0` khi bật reorder ở `k=5`; ổn định `1.0` ở `k=8, 16, 20`.
- `sys_05`: `1.0 → 0.0` khi bật reorder ở `k=5`; ổn định `1.0` ở `k=8, 16, 20`.
- `sys_03`: ổn định `1.0` ở `k=5, 8, 16` và `k=20 off`, tụt `1.0 → 0.0` ở `k=20 on` (khi gold rank 2 bị đẩy xuống cuối vị trí 20).
- `sys_09`: `0.0` ở `k=5, 8` và `k=16/20 off`; lên `1.0` ở `k=16/20 on`.

> Chênh lệch ròng cao nhất của `reorder` trên cả 4 mức `k` chỉ là **`+1` câu** (`k=16`, `< 3` câu nên **không phải bằng chứng**).

### 5.2. Kiểm tra lại Bám nguồn nhẹ (Lightweight Grounding FP) trên câu trả lời `num_ctx = 8192`
- Trên **57 câu trả lời đúng có nguồn** trong `benchmarks/v3_live_ctx8192.json` (`benchmarks/numctx_items3b_4_eval.json`):
  - Báo nhầm (False Positive): **2 / 57 (3.51% ≤ 10%)** — 2 ID: **`sys_v3_02`**, **`sys_v3_10`**.
  - Độ trễ xử lý grounding: **p50 = `1.29 ms`**, **p95 = `2.69 ms`** (≤ 100 ms).
  - Rò rỉ tự nhiên trên tập 66 câu: vẫn `< 8` ca → giữ nguyên quyết định tắt mặc định `SELF_RAG_GROUNDING_CHECK=False`.

### 5.3. Bảng rà soát độ tin cậy của TOÀN BỘ file benchmark live đã có

| File benchmark live | Lưu `num_ctx` & `prompt_eval_count`? | Trạng thái đánh giá cắt ngầm | Độ tin cậy & Hành động |
|---|---|---|---|
| `benchmarks/baseline_live.json` | ❌ Không | **Không xác định trực tiếp** (không lưu `pec`), nhưng dùng `dataset.json` top-8 (`pec` thực đo ≤ `901 ≪ 4096`) | **Đáng tin** (đã xác nhận lại qua `k=8 off` ở `8192`, `0/36` cắt). |
| `benchmarks/phase1_matrix_live.json` | ❌ Không | **Không xác định trực tiếp** (không lưu `pec`), nhưng tái chạy ở `8192` cho thấy `k=20` max `pec = 1936 ≪ 4096` | **Đáng tin** (đã xác nhận lại bằng ma trận đầy đủ ở `8192`, `0/36` cắt). |
| `benchmarks/baseline_real_live.json` | ❌ Không | **Không xác định trực tiếp** (không lưu `pec`), nhưng tái chạy 66 câu ở `4096` & `8192` đều cho `pec` max `1068 ≪ 4096` | **Đáng tin** (đã thay thế/xác nhận bởi `v3_live_ctx8192.json`). |
| `benchmarks/step4_grounding_eval.json` | ❌ Không | **Không xác định trực tiếp** (prompt leak set ngắn tương đương v3, ước lượng `≪ 4096`) | **Đáng tin** (tỷ lệ FP đã kiểm lại trên `v3_live_ctx8192.json`: `2/57 = 3.51%`). |
| `benchmarks/step5_graphrag_eval.json` | ❌ Không | **Không xác định trực tiếp** (có thể bị ảnh hưởng ở bước reduce nếu tổng hợp dài) | **Cần lưu ý khi mở lại trên cloud** (quyết định SKIP hiện tại do timeout > 60s & p95 `133.4s` trên 8B local, không phải do chất lượng). |
| `benchmarks/step7_matrix_grounding_live.json` | ❌ Không | **Không xác định trực tiếp** (prompt v3 ngắn `≤ 1068`) | **Đáng tin** (đã xác nhận lại qua `v3_live_ctx8192.json`). |
| `benchmarks/items2_3_grounding_abstention_eval.json` | ❌ Không | **Không xác định trực tiếp** (21 câu OOS prompt ngắn `≤ 1068`) | **Đáng tin** (abstention trên v3 ở `8192` vẫn `5/5 = 100%`). |
| `benchmarks/numctx_items1_2_eval.json` | ✅ Có | Đo trực tiếp `prompt_eval_count` & `/api/ps` | **Chuẩn mới — Đáng tin 100%.** |
| `benchmarks/v3_live_ctx4096.json` | ✅ Có | `0/66` bị cắt (`pec` 711–1068) | **Chuẩn mới — Đáng tin 100%.** |
| `benchmarks/v3_live_ctx8192.json` | ✅ Có | `0/66` bị cắt (`pec` 711–1068) | **Chuẩn mới — Đáng tin 100%.** |
| `benchmarks/numctx_items3b_4_eval.json` | ✅ Có | 12 câu dài: `12/12` cắt ở `4096` vs `0/12` ở `8192`; Phase 1: `0/36` cắt ở cả 8 ô | **Chuẩn mới — Đáng tin 100%.** |

> Từ nhánh này trở đi, `benchmarks/run_benchmark.py` **luôn lưu `num_ctx`, `prompt_eval_count`, `eval_count`** cho mọi câu khi chạy live.

### 5.4. Kết luận GIỮ NGUYÊN hay MỞ LẠI cho từng bài báo

| Bài báo / Tính năng | Quyết định cũ | Phán quyết sau khi chạy lại ở `num_ctx=8192` | Căn cứ số đo mới |
|---|---|---|---|
| **Lost in the Middle** (`RAG_CONTEXT_REORDER`) | Giữ `False` | **GIỮ NGUYÊN (`False`)** | 0/36 bị cắt ở mọi ô; chênh lệch ròng cao nhất chỉ `+1` câu ở `k=16` (`< 3` câu), `net = 0` ở `k=5, 8, 20`. |
| **Cross-encoder Re-ranking** | `DECIDED-SKIP` | **GIỮ NGUYÊN (`DECIDED-SKIP`)** | Không bị ảnh hưởng bởi `num_ctx` (tầng retrieval); `Hit@8 = 98.36%`, `MRR = 0.7433`. |
| **Self-RAG Relevance Grading** (`SELF_RAG_RELEVANCE_GRADING`) | `DECIDED-SKIP` | **GIỮ NGUYÊN (`DECIDED-SKIP`)** | Ở `num_ctx=8192`: `unanswerable_abstention_rate = 100.0% (5/5)`, `sys_11 = 1.0`, OOS mở rộng `20/21 (95.2%)`. |
| **Lightweight Grounding** (`SELF_RAG_GROUNDING_CHECK`) | Giữ `False` | **GIỮ NGUYÊN (`False`)** | FP trên câu trả lời mới ở `8192` là `2/57 (3.51% ≤ 10%)`, p95 `2.69 ms`, nhưng số ca rò rỉ tự nhiên vẫn `< 8`. |
| **GraphRAG-lite** (`GRAPHRAG_LITE_ENABLED`) | `DECIDED-SKIP` | **GIỮ NGUYÊN (`DECIDED-SKIP`)** | Nút thắt là độ trễ (p95 `133.4s`, 2/12 timeout > 60s) trên GPU local 6 GB; nâng `num_ctx` còn làm chậm thêm. |

---

## 6. Việc 5 — Mặc định an toàn cho Ollama & Đề xuất cho con người quyết

### 6.1. Triển khai đã làm (không đổi hành vi mặc định)
- Giữ nguyên `OLLAMA_NUM_CTX = None` trong `backend/app/config.py`.
- Thêm `warn_ollama_default_num_ctx_once()` trong `backend/app/ai/prompt_stats.py` và gọi trong `lifespan` của `backend/app/main.py`: khi `LLM_PROVIDER=ollama` và `OLLAMA_NUM_CTX` chưa đặt, hệ thống **log cảnh báo đúng 1 lần lúc khởi động** (có truy vấn `/api/ps` nếu Ollama đang chạy để báo đúng `num_ctx` hiệu lực đo được, không bao giờ gây lỗi khởi động).
- Đã cập nhật hướng dẫn trong `.env.example` và `ROADMAP.md`.

### 6.2. Khuyến nghị `num_ctx` cho `qwen3:8b` trên máy hiện tại (GPU 6 GB VRAM)
- **Khuyến nghị cân bằng cho GPU 6 GB:** **`OLLAMA_NUM_CTX=6144`** (5618 MB VRAM — 100% GPU, dư ~380 MB VRAM, đủ chứa prompt Agent + top-8 chunk 800 ký tự ~5113 token + phần trả lời).
- **Khuyến nghị khi tài liệu rất dài / lịch sử chat nhiều lượt (hoặc GPU ≥ 8 GB):** **`OLLAMA_NUM_CTX=8192`** (5908 MB VRAM — 100% GPU trên 6 GB, nhưng độ trễ p95 tăng `+3.29s` so với `4096`).
- **Tuyệt đối tránh `16384` trên GPU 6 GB:** Tràn `1471.6 MB` sang RAM hệ thống.

### 6.3. Đề xuất bằng văn bản (để con người quyết định)
- **Câu hỏi quyết định:** *Có nên đặt mặc định `OLLAMA_NUM_CTX=6144` (hoặc `8192`) trong `config.py` cho provider Ollama thay vì để `None` không?*
  - **Lý do ỦNG HỘ đặt mặc định (`6144`):** Tránh hẳn lỗi nghiêm trọng cắt ngầm `AGENT_SYSTEM_PROMPT` và chunk rank 1–4 khi người dùng upload PDF thật (`chunk_size=800`); trên 12 câu prompt dài giúp tăng chất lượng `+25 pp` (`9/12 → 12/12`); vẫn chạy 100% trên GPU 6 GB (`5618 MB`).
  - **Lý do CHỐNG / thận trọng:** Trên prompt ngắn (`≤ 1068` token), tăng `num_ctx` lên `8192` làm chậm p95 thêm **`+3.29s`** (`4.17s → 7.45s`) và có thể gây tràn RAM/OOM trên máy người dùng có GPU ≤ 4 GB VRAM.
  - **Đề xuất của AI:** Trước mắt **giữ `OLLAMA_NUM_CTX=None` + cảnh báo khởi động 1 lần** (đúng phạm vi nhánh này). Nếu người dùng đồng ý chấp nhận mức VRAM tối thiểu 6 GB cho Ollama local, khuyến nghị duyệt PR sau đặt mặc định `OLLAMA_NUM_CTX=6144` (hoặc đọc VRAM/opt-in trong `.env`).

### 6.4. Kiểm tra các Cloud Provider (Gemini / OpenAI / Groq / DeepSeek)
- **Gemini 2.5 / 2.0:** cửa sổ ngữ cảnh `1,000,000` token; **OpenAI GPT-4o / Groq Llama 3.3 / OpenRouter:** `128,000` token; **DeepSeek:** `64,000` token.
- Không provider cloud nào gặp hiện tượng cắt ngầm ở mức thấp `4096` như mặc định của Ollama → **không cần thêm cảnh báo khởi động** cho các provider này.

---

## 7. Việc 6 — Tài liệu thật (`benchmarks/real_docs/`)
- Trạng thái: **`SKIPPED (chưa có tài liệu/câu hỏi thật)`**.
- `benchmarks/real_docs/` và `benchmarks/real_questions.json` chưa tồn tại nên không chạy Bước 3 của `MOON_REAL_DOC_QUALITY_PROMPT.md` và không tự bịa số liệu.

---

## 8. Việc 7 — Đối soát số lượng test (`40 → 41 → 49 → 51`)

| Mốc commit / nhánh | Tổng số test (`pytest`) | Test mới thêm ở mốc này | Sửa / xóa test cũ |
|---|---:|---|---:|
| `151b6ba` (cuối `integration/papers-final`) | **40** | Baseline sau Phase 1–2 & Papers Final | `0` |
| `a42c9c6` (`fix/papers-followup`) | **41** (+1) | `test_bkt_mastery.py::test_bkt_embedding_label_verification_and_fault_tolerance` | `0` |
| `0601e4b` (`integration/real-doc-quality`) | **49** (+8) | `test_diagnose_rag.py` (+4) & `test_prompt_stats.py` (+4) | `0` |
| `fix/numctx-followup` (nhánh này) | **51** (+2) | `test_prompt_stats.py::test_prompt_stats_prefers_real_ollama_prompt_eval_count`, `test_startup_ollama_num_ctx_warning_logs_once` | **`0`** |

- Xác nhận bằng `git diff 151b6ba..HEAD -- backend/tests`: **không có bất kỳ test cũ nào bị sửa đổi, đổi tên hay xóa bỏ** (chỉ thêm mới thuần túy). Số `41` trong `benchmarks/REAL_DOC_REPORT.md` là mốc đúng ngay sau `fix/papers-followup` (`40 + 1`).

---

## 9. Chưa kiểm chứng & Hạn chế

### Chưa kiểm chứng
- **Tài liệu PDF thật của người dùng** (bảng phức tạp, 2 cột, công thức scan/OCR) do chưa có `benchmarks/real_docs/` và `benchmarks/real_questions.json`.
- **Độ trễ p50/p95 chi tiết tại `num_ctx=6144` và `16384`** trên toàn bộ 66 câu (mới đo VRAM tại 4 mức `4096/6144/8192/16384` và độ trễ đầy đủ 66 câu tại `4096` vs `8192`).
- **Tác động cắt prompt đối với GraphRAG-lite** trên LLM cloud tốc độ cao.

### Hạn chế
- Bộ 12 câu prompt dài ở Mục 4.2 dùng văn bản đệm ghép thêm vào chunk Benchmark v3 để mô phỏng kích thước prompt Agent thật (`~6650` token), không phải PDF thật của người dùng.
- Toàn bộ phép đo live thực hiện với `temperature=0.0` (1 lượt xác định) trên `ollama:qwen3:8b` (GPU 6 GB); kết quả độ trễ và hành vi cắt có thể khác trên phiên bản Ollama hoặc model khác.
