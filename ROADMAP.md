# 🗺️ Kế hoạch phát triển sản phẩm (Product Roadmap) — Moon AI Study Assistant

> **Trạng thái hiện tại:** Đã hoàn thành toàn bộ **MVP 1.0 → MVP 2.0**, trọn bộ **Phase 1 (AI Quality & UX)**, **Phase 2 (Adaptive Learning System)**, và **MVP 3.0 Core (Kiến trúc Workspace-First, Authenticated AgentContext, AI Document Classification & Approval Gate, Quiz/Flashcards/Learning Path AI & Manual + 4-level Leitner SRS, Pytest Suite 13/13)**. Dự án sẵn sàng bước sang **Phase 3 (Đồng bộ lịch sử Chat Server, Web Search & Cộng tác)**.

---

## 🧭 Tổng quan lộ trình

```
[ MVP 1.0 / 1.1 ]  ✅ Nền tảng cốt lõi: Auth JWT, Celery + Qdrant RAG, 3 LLM Providers,
                      Quiz, Flashcards 3D (Leitner SRS 5 hộp), Interactive Roadmap theo chặng
       │
[ MVP 2.0 & Ph.1 ] ✅ LangGraph Multi-Agent (Planner → Solver → MAGiCore Reviewer → Self-Refine → Evaluator),
                      5 AI Tutor Modes, Agent Memory, Multi-language, Hybrid Search (Vector+BM25) + Rerank,
                      HITL Approval, Agent Evaluation, KaTeX LaTeX, Voice STT/TTS, Export PDF/Word/Excel/CSV/Anki,
                      Global Search (Ctrl+K), Trash, Notification Center, Calendar, Study Goals, Bookmarks, Backup, PWA
       │
[ Phase 2 ]        ✅ Hệ thống học tập thích ứng (Adaptive Studio):
                      Adaptive Learning Engine, Knowledge Graph SVG tương tác tự giãn không gian, AI Study Planner,
                      Mock Exam bấm giờ, Interactive Exercises (gợi ý + AI chấm), Smart Notes (LaTeX + 4 lệnh AI)
       │
[ MVP 3.0 Core ]   ✅ Workspace-First Architecture & Moon Study Spec:
                      StudyWorkspace + WorkspaceDocument (chia sẻ & gỡ an toàn), Persistent Active Workspace UX,
                      Authenticated AgentContext (`selected` / `workspace` / `all_allowed` + `allow_external`),
                      AI Document Classification 2 giai đoạn + Approval Gate,
                      Quiz (AI + Manual MCQ/TRUE_FALSE + Flag + 1-click Flashcards từ câu sai),
                      Flashcards (AI + Manual + Inline CRUD + 4-level Leitner SRS + Study Modes),
                      Learning Path (AI + Manual + Inline Step CRUD & Re-index + Status Badges),
                      Account Profile Modal & Pytest Suite (4 files · 13 tests + E2E & Benchmarks)
       ▼
[ Phase 3 ]        🚧 TIẾP THEO: Lưu lịch sử Chat & LangGraph Postgres Checkpointer,
                      Web Search Tool, GitHub Actions CI, Học nhóm & Chia sẻ công khai
       │
[ Phase 4 ]        ⏳ Quy mô lớn: Audio Briefing Podcast, Offline-first IndexedDB Sync,
                      Browser Extension, Semantic Cache (Redis), Kubernetes Autoscaling
```

---

## ✅ Đã hoàn thành

### 1. Nền tảng & Học liệu cốt lõi (MVP 1.0 & 1.1)
- [x] Kiến trúc FastAPI async + SQLAlchemy 2.0 + **10 Alembic migrations (21 ORM models)** trên PostgreSQL 16.
- [x] Nạp tài liệu đa định dạng (**PDF, DOCX, TXT/MD, EPUB, ảnh scan / PDF scan** với Tesseract OCR `vie+eng`) xử lý nền bằng Celery + Redis + Qdrant kèm `page_number`.
- [x] Hỗ trợ 3 LLM Providers (**Ollama Local / Google Gemini / OpenAI GPT**) qua Factory Pattern.
- [x] Dashboard tiến độ học tập 6 phân khu (`/progress`).

### 2. Phase 1 — Chất lượng AI & Trải nghiệm học tập
- [x] **LangGraph Multi-Agent (5 tác tử)**: `Planner` → `Solver (10 tools)` → `MAGiCore Reviewer` → `Self-Refine` → `Evaluator` (an toàn với công thức LaTeX trong prompt).
- [x] **5 AI Tutor Modes**: Gia sư chuẩn, Socratic gợi mở, Giải thích đơn giản (ELI5), Chuyên gia luyện thi, Phản biện nghiêm khắc — chuyển đổi linh hoạt ngay trong cùng phiên chat.
- [x] **Agent Memory & Multi-language**: Ghi nhớ hồ sơ người học (`user_memories`) + hỗ trợ 5 ngôn ngữ (`VI / EN / JA / KO / ZH`).
- [x] **Hybrid Search + Reranking**: Qdrant Vector + BM25 tiếng Việt (RRF) + Reranker đa tín hiệu.
- [x] **Human-in-the-loop (HITL)** & **Agent Evaluation** (`agent_evaluations` + badge điểm + biểu đồ đánh giá).
- [x] **LaTeX / KaTeX chuẩn toán học**, **Voice Interaction (STT / TTS với chỉ báo trạng thái Micro rõ ràng)**, **Streaming SSE + Dừng tạo**.
- [x] **Xuất file đa định dạng** (PDF, Word, Excel, CSV, Anki) + **Xuất file nội dung tùy chỉnh** có **Modal xem PDF trực tiếp** ngay trong chat.
- [x] **Quản lý & UX**: Global Search (`Ctrl+K`), Thùng rác khôi phục (Soft-delete), Notification Center, Calendar, Study Goals (ngày/tuần/tháng), Bookmarks, Data Backup/Restore JSON, Giao diện **Moon Night-Sky** thống nhất & **Responsive / PWA**.

### 3. Phase 2 — Hệ thống học tập thích ứng (Adaptive Studio)
- [x] **Adaptive Learning Engine**: Phân tích điểm Quiz & thẻ Leitner Hộp 1–2 tự điều chỉnh độ khó và đề xuất hành động ôn bù.
- [x] **Interactive Knowledge Graph v2**: Đồ thị phân tầng không chồng lấn tự mở rộng khi nhiều khái niệm, cô lập theo từng Workspace, hỗ trợ đủ 7 tính năng (Zoom & Pan, Filter by Status, Search Node, Highlight Prerequisites, Highlight Related Concepts, Node Details & Learning Recommendation).
- [x] **AI Study Planner**: Tự xếp lịch học chi tiết theo từng ngày với checkbox theo dõi hoàn thành.
- [x] **Mock Exam (Phòng thi thử)**: Đồng hồ đếm ngược, khóa đáp án trong lúc thi, tự nộp khi hết giờ, báo cáo điểm & giải thích.
- [x] **Interactive Exercises**: Bài tập điền khuyết & tự luận có gợi ý từng mức (Hint 1 → Hint 2) và AI chấm điểm 0–10 chuẩn LaTeX.
- [x] **Smart Notes**: Trình soạn thảo Markdown/LaTeX có xem trước KaTeX + 4 lệnh AI (*Mở rộng ý, Tóm gọn, Chuẩn hóa LaTeX, Tạo Flashcards từ ghi chú*).

### 4. MVP 3.0 Core — Kiến trúc Workspace-First, Document Gate & Moon Study Spec
- [x] **Workspace-First UX & Bền vững trạng thái (`workspaceStore.ts`)**: Lưu giữ không gian đang học, chỉ thoát khi người dùng chủ động bấm **Thoát**; trang chủ hiển thị gọn **Các không gian học tập của bạn** và khóa thao tác bên trong khi chưa chọn không gian; Sidebar theo ngữ cảnh (chỉ hiển thị các phiên trong Workspace khi đang mở, và hiển thị **Các phiên gần đây** kèm tên không gian + menu 3 chấm khi đã thoát); lược bỏ dải tab ngang lặp lại trên Topbar.
- [x] **Workspace Document Library API (`/api/v1/workspaces`)**: CRUD không gian học tập (lọc mềm `deleted_at IS NULL`), upload trực tiếp, gắn tài liệu dùng chung nhiều workspace, gỡ liên kết an toàn không xóa file gốc, quản lý nhiều cuộc trò chuyện & thống kê tiến độ theo Workspace.
- [x] **Authenticated `AgentContext` & Document Scope Selector**: Xác thực quyền sở hữu từ JWT + PostgreSQL trước khi gọi Qdrant/LangGraph; chọn phạm vi (`Toàn bộ Workspace`, `Tài liệu đã chọn (@)`, `Toàn bộ thư viện`) và bật/tắt `allow_external`.
- [x] **AI-powered Document Classification & Approval Gate**: Quy trình 2 giai đoạn `Upload (SHA-256 chống trùng) → Extract/OCR → Calibrated Classification (RELEVANT / POSSIBLY_RELEVANT / IRRELEVANT + gợi ý Workspace) → User Approval (Duyệt / Từ chối / Thử lại) → Chunking & Qdrant`; chặn tuyệt đối Agent truy xuất tài liệu chưa duyệt.
- [x] **Hoàn thiện Moon Quiz, Flashcards & Learning Path**:
  - **Quiz**: Tạo bằng AI hoặc thủ công (`MCQ` & `TRUE_FALSE`), đánh dấu **Xem lại (Flag)** từng câu, 1-click **Tạo Flashcards từ câu trả lời sai**.
  - **Flashcards**: Tạo bằng AI hoặc thủ công, thêm/sửa/xóa từng thẻ inline, chế độ học (*Tất cả / Đến hạn / Xáo trộn*), **4 mức đánh giá Leitner SRS** (`forgot` / `hard` / `good` / `easy` → Box 1–5).
  - **Learning Path**: Tạo bằng AI hoặc thủ công, thêm/sửa/xóa chặng inline (tự đánh số lại, giữ nguyên lịch sử hoàn thành), nhãn trạng thái (*Hoàn thành / Đang học / Sắp tới*).
- [x] **Account Profile Modal & Analytics Dashboard 6 phân khu (P0 + P1)**.
- [x] **Bộ kiểm thử tự động Pytest (14 files · 68 tests)**: 51 test nền tảng + `test_models_and_gemini_compat.py` (5), `test_output_integrity_and_pdf.py` (6), `test_lecture_mode.py` (6).
- [x] **Tương thích Gemini 3.x, Toàn vẹn đầu ra, Xuất PDF KaTeX & Chế độ Soạn bài giảng (`integration/models-and-lecture`):**
  - **Sửa lỗi bật mặc định:** ghi nhận meta mỗi lượt gọi (A1, không lộ key/nội dung), `ModelUnavailableError` tiếng Việt thân thiện cho model ngừng hỗ trợ như `gemini-2.5-pro` (A2), phát hiện cụt đầu ra kèm chú thích (B1), xuất PDF chuẩn Markdown + KaTeX qua Chromium/Edge headless + lọc chữ giao diện/U+2011/emoji + bọc lệnh LaTeX trần (B2, 22/22 công thức qua kiểm tra trực quan).
  - **Tính năng mới (mặc định TẮT sau cờ):** danh sách model động có TTL cache `GET /api/v1/llm/models` (`DYNAMIC_MODEL_LIST_ENABLED`), tự chuyển model dự phòng cùng provider có thông báo rõ (`LLM_AUTO_FALLBACK`), tự viết tiếp khi cụt tối đa 3 lần (`AUTO_CONTINUE_ON_TRUNCATION`), chế độ Soạn bài giảng từ tài liệu theo trang kèm Celery job `lecture_jobs` (migration `k1a8c5d39b07`), kiểm chứng công thức/trích dẫn phi-LLM (C3), phát hiện trang ít chữ (C5) và chế độ đọc PDF gốc có xác nhận quyền riêng tư (`LECTURE_MODE_ENABLED`, `LECTURE_NATIVE_PDF_ENABLED`). Chi tiết tại `benchmarks/LECTURE_MODEL_FIX_REPORT.md`.
- [x] **Chẩn đoán tài liệu thật (`tools/diagnose_rag.py`) & Kiểm chứng `OLLAMA_NUM_CTX` (`integration/real-doc-quality`, `fix/numctx-followup`):** Công cụ chẩn đoán 5 tầng (`EXTRACT_FAIL` → `CHUNK_SPLIT` → `RETRIEVE_*` → `PROMPT_TRUNCATED` → `GENERATION_FAIL`, cô lập user, mặc định ẩn text), ưu tiên đọc `prompt_eval_count` thật của Ollama, cấu hình `RAG_LOG_PROMPT_STATS`, `OLLAMA_NUM_CTX`, `RAG_WARN_PROMPT_TRUNCATION` (mặc định tắt/rỗng) kèm cảnh báo khởi động log 1 lần khi chạy Ollama chưa đặt `OLLAMA_NUM_CTX`. Đã chứng minh Ollama cắt phần **đầu & giữa** (mất `AGENT_SYSTEM_PROMPT` & chunk rank 1–4) khi vượt `4096` và làm giảm chất lượng trên prompt dài (`9/12 → 12/12` ở `8192`); **khuyến nghị đặt `OLLAMA_NUM_CTX=6144` (GPU 6 GB) hoặc `8192` (tài liệu dài / GPU ≥ 8 GB)** trong `.env` (tránh `16384` trên GPU 6 GB vì tràn `1.47 GB` RAM). Toàn bộ kết luận các bài báo trước đều được xác nhận **GIỮ NGUYÊN** sau khi chạy lại ma trận Phase 1 ở `8192` (`benchmarks/NUMCTX_FOLLOWUP_REPORT.md`, `benchmarks/REAL_DOC_REPORT.md`). Các Bước 3–6 tài liệu thật đánh dấu `SKIPPED` chờ `benchmarks/real_docs/` & `benchmarks/real_questions.json`.
- [x] **Tích hợp nghiên cứu — Giai đoạn 0 & 0.5 & Benchmark v3 (`--real`)**: 7 cờ cấu hình mặc định TẮT, bộ benchmark v2.0 (199 chunks / 36 câu) và **Benchmark v3** (`benchmarks/dataset_v3.json`: **349 chunks** kèm nhiễu OCR giả lập, **66 câu RAG**, **24 câu leak set**, **12 câu global set** + 7 chủ đề chuẩn/WS), chạy trên pipeline **Qdrant + `qwen3-embedding:0.6b` thật** (`benchmarks/baseline_real.json`, `benchmarks/baseline_real_live.json`).
- [x] **Lost in the Middle (Liu et al. 2023) — `DONE` (giữ cờ `RAG_CONTEXT_REORDER=False`):** Hàm thuần `reorder_lost_in_the_middle` trong `retrieval.py`, ma trận 8 tổ hợp Offline + Live (`benchmarks/PHASE1_REPORT.md`); **không phát hiện hiệu ứng** trên tập mẫu nên giữ tắt mặc định.
- [x] **BKT — Bayesian Knowledge Tracing (Corbett & Anderson 1994) — `DONE` (giữ cờ `BKT_ENABLED=False`):** Migration `j0f7b4c28a96` đã kiểm chứng `upgrade/downgrade/upgrade` trên PostgreSQL 16; Bước 1 hoàn tất sửa tồn đọng (test âm parser LaTeX giữ nguyên `\n`/`\t` thật, loại node `legacy` khỏi đề xuất, sửa đúng 2 chiều cạnh tiên quyết, thêm mũi tên tiên quyết & nâng tương phản ghi chú ≥ 4.5:1 trong `KnowledgeGraphViewer.tsx`, đo lại gắn nhãn trên KG sinh tự động `qwen3:8b`: 14/30 đúng, 12/30 null, 4/30 sai, 6/6 ngoài phạm vi null).
- [x] **Kiểm tra bám nguồn nhẹ (ý tưởng ISSUP của Self-RAG, Asai et al. 2023) — `DONE` (giữ cờ `SELF_RAG_GROUNDING_CHECK=False`):** Bộ kiểm tra phi-LLM `backend/app/ai/grounding_check.py` (0 lần gọi LLM, xử lý riêng công thức LaTeX & văn bản bỏ dấu cho chunk OCR), phát sự kiện SSE tương thích ngược `grounding_note` và hiện badge nhỏ trong `MessageBubble.tsx` (chỉ khi `allow_external=False`). Đạt cổng trên leak set 24 câu: phát hiện **9/12 (75.0% ≥ 70%)** ca leak, báo nhầm **0/12 (0.0% ≤ 10%)**, p95 thêm **3.08 ms** (≤ 100 ms).

### 5. Các bài báo `DECIDED-SKIP` / `DESIGN-ONLY` (dựa trên số liệu đo thật)
- **Cross-encoder Re-ranking (Nogueira & Cho 2019) — `DECIDED-SKIP (số liệu)`:**
  - *Lý do bằng số liệu:* Trên truy xuất **thật** Qdrant + `qwen3-embedding:0.6b` + BM25 + RRF + reranker luật (`benchmarks/baseline_real.json`, **349 chunks** có nhiễu OCR, 66 câu hỏi), hệ thống đạt **`Hit@8 = 98.3%`** (59/60, vượt ngưỡng 90%) và **`MRR = 0.7390`** (vượt ngưỡng 0.60) với p95 truy xuất chỉ **85.5 ms**.
  - *Điều kiện xem lại:* Chỉ triển khai nếu trên tài liệu thật hàng trăm trang/nhiều file trong 1 Workspace mà **`Hit@8 < 90%`** hoặc **`MRR < 0.60`**.
- **Chấm liên quan Self-RAG (Asai et al. 2023 — `SELF_RAG_RELEVANCE_GRADING`) — `DECIDED-SKIP (không làm)`:**
  - *Lý do bằng số liệu:* Trên tập mở rộng **21 câu ngoài tài liệu đã xác minh** (`benchmarks/items2_3_grounding_abstention_eval.json`, 3 lượt `temp=0.3` trên `ollama:qwen3:8b`, Qdrant thật), tỷ lệ từ chối bịa đạt **20/21 (95.2% ± 0.0%)**, tỷ lệ bịa chỉ **1/21 (4.8% ≤ 10%, duy nhất `leak_ml_01`)** với `1.00` lượt gọi LLM/lượt. (`sys_11` trước đó đã được xác minh là nhãn cũ bị lỗi thời vì `dataset_v3` có chunk QUIC/HTTP/3 ở trang 25). Cờ `SELF_RAG_RELEVANCE_GRADING` giữ ở dạng no-op (`False`).
  - *Điều kiện xem lại:* Chỉ xem xét nếu chuyển sang model LLM có tỷ lệ bịa đặt trên câu ngoài tài liệu **> 10%** (phương án rẻ nhất: kiểm tra ngưỡng độ giống tối thiểu của chunk top-1 trước khi gọi LLM, không thêm lượt gọi LLM).
- **GraphRAG-lite (Edge et al. 2024 — `GRAPHRAG_LITE_ENABLED`) — `DECIDED-SKIP (số liệu)`:**
  - *Lý do bằng số liệu:* Đã thử nghiệm prototype trên nhánh `paper/5-graphrag-lite` (`benchmarks/step5_graphrag_eval.json`, 12 câu hỏi tổng hợp toàn Workspace × 7 chủ đề chuẩn/WS, tái dùng KG tự sinh). Trên 10/12 câu chạy xong, độ phủ chủ đề tăng rõ (`82.9%` vs `51.4%`), **nhưng** có **2/12 câu bị timeout ở ngưỡng 60s** trên `ollama:qwen3:8b` (`global_ws_ml_g4`, `global_ws_sys_g4`) khiến độ phủ toàn bộ chỉ tăng **`+17.86 pp`** (`69.05%` vs `51.19%`, chưa đạt ngưỡng `+20 pp`), đồng thời độ trễ tăng vọt từ **p50 36.8s / p95 54.5s** lên **p50 98.6s / p95 133.4s** (2.75 lần gọi LLM/lượt) — không đạt ngân sách độ trễ tương tác. Nhánh thử nghiệm **không merge** vào `integration/papers-final`.
  - *Điều kiện xem lại:* Xem lại khi triển khai trên LLM cloud tốc độ cao (< 5s/lượt, hỗ trợ gọi map song song) và Workspace chứa nhiều tài liệu dài.

---

## 🚧 Giai đoạn tiếp theo (Phase 3 & Phase 4)

### Phase 3 — Độ bền dữ liệu, CI/CD & Cộng tác
- [ ] Lưu lịch sử tin nhắn hội thoại (`chat_messages`) và **LangGraph Postgres Checkpointer** (`AsyncPostgresSaver`) trên server để đồng bộ lịch sử chat đa thiết bị.
- [ ] Thêm tool **`web_search`** (Tavily / DuckDuckGo) cho Multi-Agent khi cần tra cứu thông tin cập nhật.
- [ ] Thiết lập **GitHub Actions CI** tự động chạy `pytest` + `next build` trên mỗi Pull Request.
- [ ] Chia sẻ công khai Quiz / Flashcards / Roadmap / Knowledge Graph qua Public Share URL & Phòng thi đấu **Live Quiz Battle** (WebSocket).
- [ ] Gửi email nhắc lịch ôn thẻ đến hạn tự động qua **Celery Beat**.

### Phase 4 — Hệ sinh thái & Quy mô lớn
- [ ] **Audio Briefing**: Chuyển tài liệu / tóm tắt thành podcast ngắn 3–5 phút.
- [ ] **Offline-first PWA**: Ôn Flashcards ngoại tuyến bằng IndexedDB và tự đồng bộ khi có mạng.
- [ ] **Browser Extension (Chrome/Edge)**: Đẩy bài báo web / YouTube transcript thẳng vào Workspace Moon.
- [ ] **GraphRAG-lite (Edge et al. 2024 — `DECIDED-SKIP`, xem mục 5)**: Prototype đã lưu trên nhánh `paper/5-graphrag-lite`; chỉ xem xét merge khi dùng LLM cloud tốc độ cao và Workspace có nhiều tài liệu dài.
- [ ] **Semantic Cache / GPTCache (Bang et al. 2023 — `DESIGN-ONLY`, KHÔNG code)**:
  - *Ràng buộc thiết kế bắt buộc:*
    - Khóa cache bắt buộc gồm `user_id`, `workspace_id`, phạm vi tài liệu (`authorized_document_ids`), `tutor_mode`, ngôn ngữ, `allow_external`.
    - **Tuyệt đối không dùng chung cache giữa các user.**
    - Xóa/invalidate cache ngay khi tài liệu được thêm, gỡ, duyệt hoặc xóa.
    - Không cache lượt có gọi tool, câu hỏi phụ thuộc Agent Memory cá nhân, hoặc nội dung cần tính ngẫu nhiên (Quiz/Flashcards/Exercises).
    - Đặt ngưỡng độ giống cosine cao; đặc biệt cẩn trọng với câu hỏi chứa số liệu hoặc công thức toán học (tránh trả nhầm kết quả của bài toán gần giống).
  - *Điều kiện kích hoạt triển khai:* Chỉ code khi có **dữ liệu sử dụng thật cho thấy tỷ lệ câu hỏi lặp lại đủ lớn (≥ 15% tổng số lượt)** VÀ đã có cơ chế xóa cache đồng bộ khi tài liệu thay đổi.
- [ ] Triển khai Kubernetes & autoscaling.

---

## 📊 Đề xuất tối ưu luồng Chat thường (P5 — dựa trên số đo 20 câu hỏi đa dạng)

> Số đo từ `benchmarks/run_lecture_perf.py` (không đổi hành vi mặc định trong lượt hiện tại):
> - `solver`: **58.7%** thời gian / **73.3%** token (20/20 lượt)
> - `refiner`: **12.4%** thời gian / **13.4%** token (4/20 lượt)
> - `tools`: **11.2%** thời gian / 0% token (19/20 lượt)
> - `reviewer`: **8.5%** thời gian / **9.2%** token (4/20 lượt)
> - `planner`: **8.2%** thời gian / **4.0%** token (6/20 lượt)
> - `evaluator`: **1.0%** thời gian / 0% token (20/20 lượt)

Đề xuất cho các đợt tối ưu tiếp theo:
1. **Gộp `reviewer` + `refiner` thành 1 lượt có điều kiện** cho câu hỏi trung bình (tiết kiệm ~8–12% tổng độ trễ ở nhóm câu hỏi chứng minh/giải bài).
2. **Đệm embedding truy vấn (query embedding cache)** theo `(user_id, normalized_query)` trong Redis TTL 10 phút để giảm độ trễ bước `tools` (`search_documents`, hiện chiếm ~11.2% thời gian).
3. **Bổ sung chỉ mục DB composite `(user_id, conversation_id, created_at)`** trên `chat_messages` và `agent_evaluations` khi dữ liệu hội thoại tăng lớn.

