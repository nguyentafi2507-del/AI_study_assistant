# 📋 PROGRESS — Moon Papers Final Integration (`integration/papers-final`)

> **Nhánh tích hợp:** `integration/papers-final` (KHÔNG merge vào `main`)  
> **Snapshot gốc:** `cff3c96` (`pytest 34/34`, `tsc 0 lỗi`, offline benchmark khớp `baseline.json` `+0.0 pp`)  
> **Môi trường kiểm chứng thực tế:**
> - PostgreSQL 16 (Docker `postgres`) — ✅ Có sẵn
> - Redis 7 (Docker `redis`) — ✅ Có sẵn
> - Qdrant (`http://localhost:6333`) — ✅ Có sẵn (`200 OK`)
> - Ollama (`http://localhost:11434`) — ✅ Có sẵn: **`qwen3-embedding:0.6b`** (1024-dim) + **`qwen3:8b`**

---

## Bảng trạng thái từng bước

| Bước | Bài báo / Hạng mục | Trạng thái | Nhánh | Commit | Kết quả cổng / Quyết định |
|---:|---|---|---|---|---|
| 0 | Chuẩn bị, nhánh tích hợp & xác nhận môi trường/baseline | `DONE` | `integration/papers-final` | `cff3c96` | Qdrant + `qwen3-embedding:0.6b` + `qwen3:8b` + Postgres OK; `tsc 0`, benchmark `+0.0 pp` |
| 1 | Sửa tồn đọng BKT (Corbett & Anderson) + đo gắn nhãn trên KG sinh tự động | `DONE` | `paper/1-bkt-fixes` | `a913c92` | `pytest 36/36`, `tsc 0`, `next build` OK, benchmark `+0.0 pp`. Auto-KG (`qwen3:8b`, 18–20 node/WS): 14/30 đúng, 12/30 null, **4/30 sai** (`ml_04`, `ml_08`, `ml_10`, `sys_10`); ngoài phạm vi 6/6 null (0 sai). `BKT_ENABLED=False`. |
| 2 | Benchmark v3 (`--real` Qdrant + `qwen3-embedding:0.6b`, 349 chunks, 66 câu RAG, 24 câu leak, 12 câu global) | `DONE` | `paper/2-benchmark-v3` | `1fb4ade` | `baseline_real.json`: **Hit@8=98.3%**, **MRR=0.7390**, p95=85.5ms. `baseline_real_live.json` (3 runs, `temp=0.3`, `qwen3:8b`): v2=90.9%±1.5%, v3=92.4%±1.5%, p50/p95=4.28s/6.40s. |
| 3 | Cross-encoder (Nogueira & Cho) — CÓ ĐIỀU KIỆN theo `baseline_real.json` | `DECIDED-SKIP (số liệu)` | — | — | **Không code** (đạt điều kiện dừng §3): truy xuất thật Qdrant + `qwen3-embedding:0.6b` trên 349 chunks (kèm nhiễu OCR) đạt **Hit@8=98.3% ≥ 90%** và **MRR=0.7390 ≥ 0.60** (chỉ trượt 1/60 câu `ml_v3_07`). Điều kiện xem lại: tài liệu thực tế hàng trăm trang cho Hit@8 < 90% hoặc MRR < 0.60. |
| 4 | Kiểm tra bám nguồn NHẸ (ISSUP Self-RAG, không thêm LLM) + leak set | `DONE` | `paper/4-lightweight-grounding` | `merge` | **ĐẠT CỔNG §3:** phát hiện **9/12 (75.0% ≥ 70%)** ca leak (`missed`: `leak_ml_01`, `leak_math_01`, `leak_math_04`), báo nhầm **0/12 (0.0% ≤ 10%)**, p50/p95 = **1.39 / 3.08 ms** (≤ 100 ms), 0 LLM thêm. `SELF_RAG_GROUNDING_CHECK=False` mặc định. |
| 5 | GraphRAG-lite (Edge et al.) + global set | `DECIDED-SKIP (số liệu)` | `paper/5-graphrag-lite` (không merge) | `9c7b40c` | 10/12 câu hoàn tất phủ 82.9% vs 51.4%, nhưng **2/12 câu timeout 60s** (`global_ws_ml_g4`, `global_ws_sys_g4`) → toàn bộ chỉ **+17.86 pp** (< +20 pp) và p50/p95 tăng lên **98.6s / 133.4s** (vs 36.8s / 54.5s). Không merge; lưu `benchmarks/step5_graphrag_eval.json`. |
| 6 | Semantic Cache / GPTCache | `DESIGN-ONLY` | `integration/papers-final` | — | Không code; đã cập nhật thiết kế & điều kiện làm (≥ 15% câu hỏi lặp trên dữ liệu thật) trong `ROADMAP.md`. |
| 7 | Kiểm tra tổng, ma trận cờ, cập nhật tài liệu & `benchmarks/PAPERS_FINAL_REPORT.md` | `DONE` | `integration/papers-final` | — | `pytest 40/40`, `tsc 0`, `next build` OK, Alembic `j0f7b4c28a96` upgrade/downgrade/upgrade Postgres 16 OK, offline benchmark `+0.0 pp`. Ma trận live (`SELF_RAG_GROUNDING_CHECK=True`): p95 `+342 ms` (≤ +1.5s budget), 0 LLM thêm. Hoàn tất báo cáo `benchmarks/PAPERS_FINAL_REPORT.md`. |

---

## DECISIONS

- **D0:** Snapshot trạng thái hiện có (Phase 0–2.2 + chọn model & xoay vòng 3 key) lên nhánh `integration/papers-final` (`cff3c96`) để giữ `main` sạch.
- **D0.1:** Mọi tính năng mới giữ mặc định **TẮT** (`RAG_CONTEXT_REORDER=False`, `BKT_ENABLED=False`, `RERANKER_MODE=rule`, `SELF_RAG_RELEVANCE_GRADING=False`, `SELF_RAG_GROUNDING_CHECK=False`, `GRAPHRAG_LITE_ENABLED=False`).
- **D3 (Bước 3 — Cross-Encoder):** Quyết định **`DECIDED-SKIP (số liệu)`** không viết code vì `baseline_real.json` (Qdrant + `qwen3-embedding:0.6b`, 349 chunks có nhiễu OCR) đạt `Hit@8 = 98.3%` (≥ 90%) và `MRR = 0.7390` (≥ 0.60). Không có căn cứ thêm dependency nặng (`sentence-transformers`/`torch`) và độ trễ suy luận.
- **D4 (Bước 4 — Lightweight Grounding):** Đạt cổng (`75.0%` recall trên 12 ca leak, `0.0%` false positive trên 12 ca bám nguồn, `p95 = 3.08 ms`, `0` LLM thêm) → giữ sau cờ `SELF_RAG_GROUNDING_CHECK=False` mặc định. `SELF_RAG_RELEVANCE_GRADING` giữ no-op không triển khai.
- **D5 (Bước 5 — GraphRAG-lite):** Quyết định **`DECIDED-SKIP (số liệu)`**, **không merge** nhánh `paper/5-graphrag-lite` (giữ `benchmarks/step5_graphrag_eval.json` làm bằng chứng). Lý do: `+17.86 pp` toàn bộ (< `+20 pp` do 2/12 ca timeout 60s trên local 8B) và p95 tăng +78.9s (`133.4s` vs `54.5s`).
- **D6 (Bước 6 — Semantic Cache):** Giữ `DESIGN-ONLY` trong `ROADMAP.md`, bổ sung điều kiện triển khai ≥ 15% câu hỏi lặp lại trên dữ liệu thật + vô hiệu hóa cache khi tài liệu đổi.
- **D7 (Bước 7 — Kết thúc):** Giữ toàn bộ cờ mặc định **TẮT**; giữ nhánh `integration/papers-final` (**KHÔNG merge vào `main`**).
