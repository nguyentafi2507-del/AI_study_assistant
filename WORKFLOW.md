# 🔄 Luồng hoạt động End-to-End — Moon (AI Study Assistant)

> Mô tả chi tiết các luồng xử lý chính trong hệ thống Moon hiện tại.

---

## 1. Luồng Nạp & Duyệt tài liệu 2 giai đoạn (Approval Gate + E1 Symbol Fix)

```
User Upload (PDF / DOCX / TXT / EPUB / Ảnh scan)
   │
   ├─► [A3: UPLOAD_MAGIC_BYTES_CHECK] Kiểm tra magic bytes, chống zip/ảnh bomb & hạn mức trang/file
   ▼ [Giai đoạn 1 — Celery queue: ingest | hoặc InlineTaskRunner khi TASKS_INLINE=true]
Trích xuất văn bản (PyMuPDF + E1 Symbol Font Fix nếu bật | Tesseract OCR nếu trang scan/ảnh)
   │
   ▼
AI Document Classifier (3 tín hiệu: Lexical + Embedding Cosine + LLM Rubric)
   ├── RELEVANT          → approval_status = APPROVED (tự chạy tiếp Giai đoạn 2)
   ├── POSSIBLY_RELEVANT → approval_status = PENDING  (chờ user duyệt)
   └── IRRELEVANT        → approval_status = PENDING  (gợi ý Workspace khác hoặc Từ chối)
   │
   ▼ [Giai đoạn 2 — chỉ chạy sau khi APPROVED]
Chunking (gắn page_number) → Embedding → Qdrant + PostgreSQL → status = READY
```

- Tài liệu chưa `APPROVED` **tuyệt đối không** nằm trong `authorized_document_ids` của Agent (trừ khi người dùng bấm tường minh **"Dùng cho tin nhắn này"** khi bật `ATTACHMENT_USE_ONCE_ENABLED`, chỉ có hiệu lực đúng 1 lượt và không embed vào Qdrant).

---

## 2. Luồng Chat AI Agent (Scope Guard → B1 Attachment → Thinking SSE → Memory/Export)

```
POST /api/v1/study/chat/stream (Bearer JWT)
   │
   ├─► [F2: LOAD_CONTROLS_ENABLED] Kiểm tra Idempotency (client_message_id) & Trần luồng SSE (global/per-user)
   ├─► [E: SCOPE_GUARD_MODE != off] Chuỗi 4 bước (Cho qua luôn → Quy tắc học tập/workspace → Biểu thức → Classifier fail-open)
   │       └── Ngoài chủ đề → trả lời từ chối thân thiện ngắn gọn (kèm nút báo sai /study/scope-feedback)
   ├─► [B1: Mặc định BẬT] Kiểm tra tất định mọi `@tệp` đính kèm
   │       └── Tất cả không dùng được → trả thông báo đúng lý do + hành động 1 chạm (không gọi LLM đoán bừa)
   ├─► [M1–M4] Chuẩn bị lịch sử theo ngân sách token, tóm tắt cuốn chiếu nền, khối nối xác nhận M3, gợi ý message_id M4
   ├─► [D1] Intent Router phân loại 10 ý định & gắn hợp đồng trình bày phù hợp
   │
   ▼ LangGraph Multi-Agent (SSE stream)
Planner (thấy lịch sử + siêu dữ liệu `@tệp`) ──► Solver ⇄ Tools (10–12 tools, khóa chặt AgentContext)
   │                                               │
   │  SSE `thinking`: phát từng bước suy nghĩ      ├── HITL (require_approval) → chờ duyệt
   │  & nội dung `<think>` (ThinkSplitter)         ├── solve_problem → Reviewer → Refiner
   │                                               └── Evaluator (lưu DB ngầm, KHÔNG hiện Eval X/10 trên UI)
   ▼
[D4: ANSWER_LEAK_FILTER_ENABLED] Lọc rò rỉ tên công cụ nội bộ & ví dụ bịa
[M4: AUTO_EXPORT_ON_EXPLICIT_INTENT] Tự xuất file PDF/Word/Excel tất định nếu yêu cầu xuất tường minh
   │
   ▼ Frontend (`MessageBubble.tsx`)
Hiển thị khối "Quá trình suy nghĩ" (thu gọn/mở rộng) → Câu trả lời Markdown/KaTeX → Thẻ Artifact & Modal xem PDF
```

---

## 3. Luồng Soạn bài giảng từ tài liệu (`LectureJob` — Phần C, L, G, P)

```
POST /api/v1/lecture/estimate ──► Kiểm tra tài liệu APPROVED, ước tính số phần, trang ít chữ (C5), token & cảnh báo Native PDF
   │
   ▼
POST /api/v1/lecture/jobs (depth: overview | standard | deep) ──► Celery queue: lecture
   │
   ├── Đọc từng trang PDF (E1 Symbol Fix + P4 lọc đầu/chân trang lặp + P2 cache theo user_id)
   ├── Sinh từng phần độc lập (P1 song song có kiểm soát, kiểm tra hủy `cancelled`, giữ đúng thứ tự ghép)
   │     ├── B1 phát hiện cụt & tự viết tiếp
   │     ├── L3 cổng chất lượng phi-LLM (thiếu thành phần L2 → retry ≤ 1 lần)
   │     ├── L4 kiểm chứng số học bằng AST thuần (không `eval`)
   │     ├── E2/L5 kiểm tra tên riêng cấm dịch & mâu thuẫn định nghĩa chuẩn
   │     ├── G1–G3 chèn/kiểm tra sơ đồ Mermaid (loại sơ đồ lỗi) & đồ thị matplotlib
   │     └── C3 kiểm chứng công thức, trích dẫn trang & loại liên kết giả
   └── Ghép bài giảng + Xuất PDF chuẩn KaTeX (Chromium/Edge headless, fallback PyMuPDF Story)
```

---

## 4. Luồng Giải đề thi & Kiểm chứng bằng SymPy (`ExamJob` — Phần C mới)

```
Tệp ảnh/PDF đề thi (đã duyệt hoặc đồng ý Vision B4)
   │
   ▼
1. Phiên âm đề → JSON cấu trúc (`no`, `text`, `points`, `subparts`, `has_figure`) + kiểm tra cân bằng `$`
2. Giải độc lập từng câu theo bậc học (câu có hình không đọc được → đánh dấu `[cần hình]`, không bịa)
3. Kiểm chứng nghiệm phương trình / hệ / rút gọn bằng SymPy (`đã kiểm tra bằng máy` | `không kiểm tra được` | `không khớp`)
   └── Nếu `không khớp` → sinh lại tối đa 1 lần kèm gợi ý sai lệch; vẫn không khớp thì gắn cảnh báo công khai
4. Ghép: Đề bài (đã phiên âm) → Lời giải chi tiết → Bảng đáp số & Kiểm chứng → Xuất PDF sạch
```

---

## 5. Hồ sơ cấu hình (`MOON_PROFILE`)
- **`MOON_PROFILE=safe`** (mặc định): mọi cờ tính năng mới đều TẮT để bảo toàn hành vi gốc.
- **`MOON_PROFILE=recommended`**: bật nhóm cờ đã qua cổng kiểm tra chất lượng trong [config/profiles.json](config/profiles.json); mọi cờ đặt tường minh trong `.env` luôn ưu tiên ghi đè hồ sơ.
- **`MOON_PROFILE=render_free`**: tối ưu cho Render Free (512 MB RAM, ~0.1 CPU, không Celery worker riêng): bật đủ bảo mật (`SECURITY_HEADERS_ENABLED`, `AUTH_RATE_LIMIT_ENABLED`, `UPLOAD_MAGIC_BYTES_CHECK`), `MEMORY_GUARD_ENABLED=true`, `TASKS_INLINE=true`, `DISABLE_CHROMIUM_PDF=true`, `DB_POOL_SIZE=3`, `MAX_CONCURRENT_STREAMS_GLOBAL=6`.
- Xem khác biệt trước khi áp dụng: `python scripts/apply_profile.py render_free`.
