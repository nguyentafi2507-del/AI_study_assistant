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
| 2 | Benchmark v3 (`--real` Qdrant + `qwen3-embedding:0.6b`, 300–500 chunks, leak set, global set) | `IN_PROGRESS` | `paper/2-benchmark-v3` | — | — |
| 3 | Cross-encoder (Nogueira & Cho) — CÓ ĐIỀU KIỆN theo `baseline_real.json` | `PENDING` | — | — | — |
| 4 | Kiểm tra bám nguồn NHẸ (ISSUP Self-RAG, không thêm LLM) + leak set | `PENDING` | — | — | — |
| 5 | GraphRAG-lite (Edge et al.) + global set | `PENDING` | — | — | — |
| 6 | Semantic Cache / GPTCache | `DESIGN-ONLY` | — | — | Chỉ cập nhật thiết kế + điều kiện làm trong `ROADMAP.md` |
| 7 | Kiểm tra tổng, ma trận cờ, cập nhật tài liệu & `benchmarks/PAPERS_FINAL_REPORT.md` | `PENDING` | — | — | — |

---

## DECISIONS

- **D0:** Snapshot trạng thái hiện có (Phase 0–2.2 + chọn model & xoay vòng 3 key) lên nhánh `integration/papers-final` (`cff3c96`) để giữ `main` sạch.
- **D0.1:** Mọi tính năng mới giữ mặc định **TẮT** (`RAG_CONTEXT_REORDER=False`, `BKT_ENABLED=False`, `RERANKER_MODE=rule`, `SELF_RAG_RELEVANCE_GRADING=False`, `SELF_RAG_GROUNDING_CHECK=False`, `GRAPHRAG_LITE_ENABLED=False`).
