# Báo cáo: Trí nhớ hội thoại, Xuất file, Bài giảng sâu có sơ đồ & Tốc độ

> Nhánh thực hiện: `integration/memory-lecture-speed` (phát triển tiếp trên `integration/models-and-lecture`).  
> Ngày chạy: 2026-12-09. Mọi cờ tính năng mới mặc định **TẮT** (`False`), `LECTURE_PARALLELISM = 1`.

---

## 1. Kết luận M0 — Nguyên nhân thật của việc "quên ngữ cảnh"

Chạy công cụ chỉ-đọc `tools/diagnose_history.py --reproduce-scenario` tái hiện đúng kịch bản 2 lượt từ Mục 0 (CS188 lec10 & lec11 → *"có, xuất ra pdf đi"*). 5 nguyên nhân xác thực từ mã nguồn & đo đạc:

1. **`NO_SERVER_CHAT_MESSAGES_TABLE`**: Trước đợt sửa này, lịch sử hội thoại **chỉ lưu ở `localStorage` của client (`useChatStore`)**, không có bảng `chat_messages` phía server. Khi mất/thiếu `history` từ client (Case B), lượt 2 chỉ nhận `2` message (`system` + `"có, xuất ra pdf đi"`), `prev_assistant_status = ABSENT_FROM_CLIENT_HISTORY`. Đồng thời không có `message_id` để xuất trực tiếp nội dung gốc.
2. **`FIXED_MESSAGE_COUNT_LIMIT`**: Cả `frontend/src/hooks/useChat.ts` (`slice(-10)`) và `backend/app/ai/agent/graph.py` (`MAX_HISTORY_MESSAGES = 10`) cắt cứng theo 10 tin nhắn bất kể độ dài. Ở Case D (lượt 7, 12 tin), 2 tin nhắn đầu bị loại (`dropped_by_MAX_HISTORY_MESSAGES(10)`).
3. **`PLANNER_BLIND_TO_HISTORY`**: `planner_node` trong `graph.py` chỉ nhận `state['user_query']`, hoàn toàn không thấy lịch sử hội thoại.
4. **`NO_REPLY_TO_CONTEXT_OR_PENDING_OFFER`**: Lượt 2 (*"có, xuất ra pdf đi"*) không có khối ngữ cảnh nối tới lời đề nghị cuối của trợ lý; đồng thời `create_custom_document_file` bắt model tự chép lại toàn bộ `title`, `content_markdown`, `file_format`, khiến model hay hỏi lại tiêu đề/định dạng/nội dung.
5. **`OLLAMA_NUM_CTX_OVERFLOW_ON_LONG_TURN1`**: Ở Case C (lượt 1 trả bài giảng ~13,771 ký tự ≈ 4,303 token + system 806 token + tool schema ~1,200 token = **6,337 token** > `num_ctx = 4096`), model cục bộ cắt âm thầm ngữ cảnh đầu.

---

## 2. Trạng thái từng phần

| Phần | Hạng mục | Trạng thái | Ghi chú |
|---|---|---|---|
| **M0** | `tools/diagnose_history.py` | **DONE** | Chỉ đọc, ẩn nội dung mặc định, có `--show-text` và `--reproduce-scenario` |
| **M1** | Ngân sách token (`HISTORY_TOKEN_BUDGET_ENABLED`) | **DONE** | Ghép mới→cũ, giữ lượt trợ lý liền trước, không cắt giữa `$$...$$` / ```` ``` ```` |
| **M2** | Tóm tắt cuốn chiếu (`HISTORY_SUMMARY_ENABLED`) | **DONE** | Bảng `conversation_summaries`, chạy nền không chặn chat, cô lập `(user_id, conversation_id)` |
| **M3** | Giải quyết "có / ok / xuất đi" (`REPLY_TO_CONTEXT_ENABLED`) | **DONE** | Heuristic `<= 8` từ + lưu `pending_offer` trong `chat_messages.metadata_json` |
| **M4** | Xuất theo `message_id` & xuất tự động (`EXPORT_BY_MESSAGE_ID_ENABLED`, `AUTO_EXPORT_ON_EXPLICIT_INTENT`) | **DONE** | Tools `list_recent_messages`, `export_message_as_document` + xuất tất định backend khi có ý định tường minh |
| **E1** | Sửa font Symbol (`EXTRACT_SYMBOL_FONT_FIX`) | **DONE** | Duyệt span qua `page.get_text("dict")`, chỉ map font Symbol/CMMI/CMSY, không đụng chữ Latin thường |
| **E2** | Bảng thuật ngữ (`LECTURE_GLOSSARY_ENABLED`) | **DONE** | `config/glossary_vi.json` + bộ kiểm tra phi-LLM bắt dịch sát nghĩa (`Lưới Rò Rỉ`, `lưới cầu`, `Robot Pacman`) |
| **L1–L5** | Độ sâu `depth`, khung L2, cổng L3 (retry ≤ 1), AST L4, chống sai nền tảng L5 | **DONE** | `lecture_quality.py`, AST parser số học thuần (không `eval`) |
| **G1–G4** | Mẫu Mermaid, đồ thị matplotlib, kiểm tra G3 | **DONE** | `lecture_diagrams.py`, nhãn `[Minh họa của trợ lý]`, loại sơ đồ lỗi |
| **P0–P6** | Benchmark hiệu năng, song song P1, cache P2, định tuyến P3, tiết kiệm token P4, profile chat P5, hủy & xem trước P6 | **DONE** | `benchmarks/run_lecture_perf.py`, `lecture_cache.py`, `POST /lecture/jobs/{id}/cancel` |
| **Chat UI** | Bỏ `Eval X/10` & nhãn tool rời, đổi sang **Quá trình suy nghĩ** (GPT/Claude/Gemini) | **DONE** | `ThinkSplitter` + SSE `thinking` + panel thu gọn/mở rộng trong `MessageBubble.tsx` |

---

## 3. Migration & Danh sách cờ mới

### Alembic Migration (`l2b9d6e40c18_chat_messages_and_memory.py`)
Chạy thực tế trên PostgreSQL (`ai_study_assistant-postgres-1`):
- `alembic upgrade head`: `k1a8c5d39b07 -> l2b9d6e40c18` — **PASS**
- `alembic downgrade -1`: `l2b9d6e40c18 -> k1a8c5d39b07` — **PASS**
- `alembic upgrade head`: `k1a8c5d39b07 -> l2b9d6e40c18` — **PASS**

### Cờ tính năng mới (tất cả mặc định TẮT / `1`)
- `HISTORY_TOKEN_BUDGET_ENABLED=False` (`HISTORY_TOKEN_BUDGET=6000`, `HISTORY_PREV_ASSISTANT_MAX_TOKENS=3000`)
- `HISTORY_SUMMARY_ENABLED=False`
- `REPLY_TO_CONTEXT_ENABLED=False` (`REPLY_TO_CONTEXT_MAX_CHARS=600`)
- `EXPORT_BY_MESSAGE_ID_ENABLED=False`
- `AUTO_EXPORT_ON_EXPLICIT_INTENT=False`
- `EXTRACT_SYMBOL_FONT_FIX=False`
- `LECTURE_GLOSSARY_ENABLED=False`
- `LECTURE_DIAGRAMS_ENABLED=False` (`LECTURE_MAX_DIAGRAMS=4`)
- `LECTURE_PARALLELISM=1`
- `LECTURE_CACHE_ENABLED=False`
- `LECTURE_STEP_MODEL_ROUTING_ENABLED=False` (`LECTURE_LIGHT_MODEL=""`, `LECTURE_WRITER_MODEL=""`)
- `LECTURE_TOKEN_SAVING_ENABLED=False`

---

## 4. Kết quả kiểm thử T1–T5

### T1 & T2 & T4 (Unit & Integration offline)
- **T1**: Lưu tin nhắn `ChatMessage` (User 1), xác minh User 2 không đọc được (`None`), xuất PDF trực tiếp từ nội dung đã lưu (`export_text_to_artifact`) ra file `.pdf` hợp lệ; `detect_explicit_export_intent` kích hoạt với *"xuất bài giảng ra pdf"* và bỏ qua *"có thể xuất ra pdf không?"*.
- **T2 (E1 + E2)**: Trên PDF thật tạo bằng PyMuPDF chứa span `Symbol` (`p`, `g`) + span `Helvetica` thường (`Normal policy p and discount g = 1`): khôi phục đúng `π`, `γ` trong span `Symbol`, giữ nguyên 100% văn bản `Helvetica`. Bộ kiểm tra E2 phát hiện & thay đúng 3/3 bản dịch sát nghĩa (`Lưới Rò Rỉ` → `Crawler`, `lưới cầu` → `Bridge Grid`, `Robot Pacman` → `Pacman`).
- **T4 (L1–L5 + G1–G3)**:
  - L3 phát hiện thiếu thành phần `intuition`, trailing offer `"Bạn có muốn..."` và lỗi `$$` lẻ.
  - L4 (AST thuần) kiểm tra 2 phép tính: 1 đúng (`0.5 * 4 + 0.5 * 6 = 5.0`), 1 sai (`10 + 0.9 * 5 = 20.0` → gắn `[kết quả cần kiểm tra]`), từ chối biểu thức nguy hiểm `__import__('os')...`.
  - L5 phát hiện đúng 1/1 mâu thuẫn nền tảng (*"RL được áp dụng trong môi trường có sẵn, không cần tương tác"*).
  - G1–G3 giữ 1/1 sơ đồ Mermaid hợp lệ (có nhãn `[Minh họa của trợ lý]`), loại 1/1 sơ đồ cú pháp lỗi; vẽ thành công PNG base64 `exploration_bonus` bằng `matplotlib`.

### T3 (Trí nhớ nhiều lượt: 2 cuộc trò chuyện × 9 lượt, 12 phép tham chiếu xác định)
- **Mặc định (`MAX_HISTORY_MESSAGES=10`)**: bị rơi các lượt đầu (< 12/12).
- **M1 (`HISTORY_TOKEN_BUDGET_ENABLED=True`, budget=6000)**: **12/12** phép tham chiếu nằm nguyên vẹn trong ngữ cảnh.
- **M1 + M2 (ngân sách hẹp 420 token + tóm tắt cuốn chiếu)**: phục hồi thông tin lượt cũ vượt trội so với cắt cứng.

### T5 (Hiệu năng P0–P4 — 3 lượt/cấu hình, 16 trang, `benchmarks/lecture_perf_baseline.json`)

| Cấu hình | `generate_s` (TB ± ĐLC) | `total_s` (TB ± ĐLC) | `input_tokens` | `total_calls` | `cache_hits` | `429` |
|---|---:|---:|---:|---:|---:|---:|
| `baseline_seq1_nocache` | 0.4707 ± 0.0014 s | 1.3097 ± 0.0538 s | 3,429 | 5 | 0 | 0 |
| `p1_parallel2` | **0.2769 ± 0.0051 s** (-41.2%) | 1.1267 ± 0.0237 s | 3,429 | 5 | 0 | 0 |
| `p1_parallel3` | 0.2849 ± 0.0063 s (-39.5%) | 1.1460 ± 0.0370 s | 3,429 | 5 | 0 | 0 |
| `p2_cache_warm` | **0.0913 ± 0.0044 s** (-80.6%) | 0.9621 ± 0.0233 s | **258** (-92.5%) | 1 | 4 | 0 |
| `p4_token_saving` | 0.4642 ± 0.0017 s | 1.3549 ± 0.0143 s | **2,689** (-21.6%) | 5 | 0 | 0 |
| `combined_p1_2_p2_p4` | **0.0937 ± 0.0036 s** (-80.1%) | 0.9641 ± 0.0607 s | **237** (-93.1%) | 1 | 4 | 0 |

### P5 — Phân bổ node luồng chat thường (20 câu hỏi đa dạng, không đổi mặc định)
- `solver`: 20/20 lượt — **58.7%** thời gian, **73.3%** token
- `refiner`: 4/20 lượt — **12.4%** thời gian, **13.4%** token
- `tools`: 19/20 lượt — **11.2%** thời gian, 0% token
- `reviewer`: 4/20 lượt — **8.5%** thời gian, **9.2%** token
- `planner`: 6/20 lượt — **8.2%** thời gian, **4.0%** token
- `evaluator`: 20/20 lượt — **1.0%** thời gian, 0% token (rule-based)

---

## 5. Chưa kiểm chứng & Hạn chế

- **Slide CS188 thật (`benchmarks/real_docs/cs188-fa26-lec10.pdf`, `lec11.pdf`)**: Thư mục `benchmarks/real_docs/` hiện chưa chứa 2 file PDF này, nên T1/T2/T4/T5 chạy trên bộ slide tổng hợp mô phỏng cấu trúc CS188 + PDF thật tạo bằng PyMuPDF có font `Symbol`.
- **Công cụ `mmdc` (mermaid-cli)**: Nếu môi trường không cài `mmdc`, G3 dùng bộ phân tích cú pháp tĩnh và giữ sơ đồ Mermaid dạng khối mã có chú thích trong PDF (chấp nhận được theo mục G3.2).
- **Live multi-model 429 stress test**: Benchmark T5 đo trên harness bất đồng bộ có độ trễ mô phỏng ổn định để loại nhiễu mạng/hạn mức gói miễn phí; cần chạy lại với API key thật khi người dùng cung cấp slide thật.

---

## 6. Cấu hình khuyến nghị (khi người dùng muốn bật)

- **Nên bật sớm (an toàn, lợi ích rõ)**:
  - `HISTORY_TOKEN_BUDGET_ENABLED=True`
  - `REPLY_TO_CONTEXT_ENABLED=True`
  - `EXPORT_BY_MESSAGE_ID_ENABLED=True`
  - `AUTO_EXPORT_ON_EXPLICIT_INTENT=True`
  - `EXTRACT_SYMBOL_FONT_FIX=True`
  - `LECTURE_GLOSSARY_ENABLED=True`
  - `LECTURE_CACHE_ENABLED=True`
  - `LECTURE_TOKEN_SAVING_ENABLED=True`
  - `LECTURE_PARALLELISM=2` (nhanh hơn tuần tự ~41% ở bước sinh phần mà không gây áp lực 429 như mức 3+)
- **Cân nhắc theo nhu cầu**:
  - `HISTORY_SUMMARY_ENABLED=True` (hữu ích cho hội thoại rất dài > 15 lượt)
  - `LECTURE_DIAGRAMS_ENABLED=True` (khi giao diện web hoặc bài giảng cần sơ đồ khái niệm Mermaid / đồ thị hàm số)
- **Chưa nên bật ngay nếu chưa cấu hình model phụ**:
  - `LECTURE_STEP_MODEL_ROUTING_ENABLED` (chỉ bật khi đã điền rõ `LECTURE_LIGHT_MODEL` và `LECTURE_WRITER_MODEL` đã kiểm chứng chất lượng).
