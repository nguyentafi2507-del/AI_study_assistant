# 🗺️ Kế hoạch phát triển sản phẩm (Product Roadmap) — Moon AI Study Assistant

> **Trạng thái hiện tại:** Đã hoàn thành toàn bộ **MVP 1.0 → MVP 2.0**, **Kiến trúc Workspace-centric & Authenticated AgentContext (MVP 3.0 Foundation)**, trọn bộ **Phase 1 (AI Quality & UX)** và **Phase 2 (Adaptive Learning System)** cùng giao diện thống nhất **Moon Night-Sky & PWA**. Dự án sẵn sàng bước sang **Phase 3 (Đồng bộ lịch sử Chat Server, Web Search & Cộng tác)**.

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
                      Adaptive Learning Engine, Knowledge Graph SVG tương tác, AI Study Planner,
                      Mock Exam bấm giờ, Interactive Exercises (gợi ý + AI chấm), Smart Notes (LaTeX + 4 lệnh AI)
       │
[ MVP 3.0 Core ]   ✅ Kiến trúc Workspace-centric & Authenticated AgentContext:
                      StudyWorkspace, WorkspaceDocument (chia sẻ & gỡ an toàn), Conversations thuộc Workspace,
                      AgentContext (`selected` / `workspace` / `all_allowed` + `allow_external`),
                      Account Profile Modal & Pytest Authorization Suite
       ▼
[ Phase 3 ]        🚧 TIẾP THEO: Lưu lịch sử Chat & LangGraph Postgres Checkpointer,
                      Web Search Tool, Kiểm thử tự động (Pytest + E2E CI), Học nhóm & Chia sẻ công khai
       │
[ Phase 4 ]        ⏳ Quy mô lớn: Audio Briefing Podcast, Offline-first IndexedDB Sync,
                      Browser Extension, Semantic Cache (Redis), Kubernetes Autoscaling
```

---

## ✅ Đã hoàn thành

### 1. Nền tảng & Học liệu cốt lõi (MVP 1.0 & 1.1)
- [x] Kiến trúc FastAPI async + SQLAlchemy 2.0 + 10 Alembic migrations (21 models) trên PostgreSQL 16.
- [x] Nạp tài liệu đa định dạng (**PDF, DOCX, TXT/MD, EPUB, ảnh scan / PDF scan** với Tesseract OCR `vie+eng`) xử lý nền bằng Celery + Redis + Qdrant kèm `page_number`.
- [x] Hỗ trợ 3 LLM Providers (**Ollama Local / Google Gemini / OpenAI GPT**) qua Factory Pattern.
- [x] Quiz Generator, Flashcards 3D + Leitner SRS 5 hộp, Interactive Learning Path (bài giảng stream + hỏi đáp chặng), Dashboard tiến độ (`/progress`).

### 2. Phase 1 — Chất lượng AI & Trải nghiệm học tập (6/6 + Multi-Agent + UX)
- [x] **LangGraph Multi-Agent (5 tác tử)**: `Planner` → `Solver (10 tools)` → `MAGiCore Reviewer` → `Self-Refine` → `Evaluator`.
- [x] **5 AI Tutor Modes**: Gia sư chuẩn, Socratic gợi mở, Giải thích đơn giản (ELI5), Chuyên gia luyện thi, Phản biện nghiêm khắc.
- [x] **Agent Memory & Multi-language**: Ghi nhớ hồ sơ người học (`user_memories`) + hỗ trợ 5 ngôn ngữ (`VI / EN / JA / KO / ZH`).
- [x] **Hybrid Search + Reranking**: Qdrant Vector + BM25 tiếng Việt (RRF) + Reranker đa tín hiệu.
- [x] **Human-in-the-loop (HITL)** & **Agent Evaluation** (`agent_evaluations` + badge điểm + biểu đồ đánh giá).
- [x] **LaTeX / KaTeX chuẩn toán học**, **Voice Interaction (STT / TTS)**, **Streaming SSE + Dừng tạo**.
- [x] **Xuất file đa định dạng** (PDF, Word, Excel, CSV, Anki) + **Xuất file nội dung tùy chỉnh** (lời giải, đề cương...) có **Modal xem PDF trực tiếp** ngay trong chat.
- [x] **Quản lý & UX**: Global Search (`Ctrl+K`), Thùng rác khôi phục (Soft-delete), Notification Center, Calendar, Study Goals (ngày/tuần/tháng), Bookmarks, Data Backup/Restore JSON, Giao diện **Moon Night-Sky** thống nhất & **Responsive / PWA**.

### 3. Phase 2 — Hệ thống học tập thích ứng (6/6)
- [x] **Adaptive Learning Engine**: Phân tích điểm Quiz & thẻ Leitner Hộp 1–2 tự điều chỉnh độ khó và đề xuất hành động ôn bù.
- [x] **Knowledge Graph**: Đồ thị khái niệm SVG tương tác trích xuất từ tài liệu, bấm từng nút để xem giải thích.
- [x] **AI Study Planner**: Tự xếp lịch học chi tiết theo từng ngày với checkbox theo dõi hoàn thành.
- [x] **Mock Exam (Phòng thi thử)**: Đồng hồ đếm ngược, khóa đáp án trong lúc thi, tự nộp khi hết giờ, báo cáo điểm & giải thích.
- [x] **Interactive Exercises**: Bài tập điền khuyết & tự luận có gợi ý từng mức (Hint 1 → Hint 2) và AI chấm điểm 0–10 chuẩn LaTeX.
- [x] **Smart Notes**: Trình soạn thảo Markdown/LaTeX có xem trước KaTeX + 4 lệnh AI (*Mở rộng ý, Tóm gọn, Chuẩn hóa LaTeX, Tạo Flashcards từ ghi chú*).

### 4. Kiến trúc Workspace-centric & Authenticated AgentContext (MVP 3.0 Foundation)
- [x] **Database & Migration**: `StudyWorkspace`, `WorkspaceDocument` (N–N), `Conversation`, thêm `workspace_id` cho dữ liệu học tập + Alembic migration backfill tự động (`h8d5f2a06e74`).
- [x] **Workspace Document Library API (`/api/v1/workspaces`)**: CRUD không gian học tập, upload trực tiếp, gắn tài liệu từ thư viện cá nhân dùng chung nhiều workspace, gỡ liên kết an toàn không xóa file gốc, quản lý nhiều cuộc trò chuyện & thống kê tiến độ theo Workspace.
- [x] **Authenticated `AgentContext` & Document Scope Selector**: Xác thực quyền sở hữu từ JWT + PostgreSQL trước khi gọi Qdrant/LangGraph; chọn phạm vi (`Toàn bộ Workspace`, `Tài liệu đã chọn (@)`, `Toàn bộ thư viện`) và bật/tắt `allow_external` ngay trong khung chat.
- [x] **Active Workspace UI & High-Contrast Typography**: Thẻ **"Không gian đang học"** trên Sidebar, breadcrumb hiển thị Workspace trên Topbar (`GET /workspaces/by-conversation/{id}`) và bảng màu chữ tương phản cao dễ đọc.
- [x] **Analytics Dashboard 6 phân khu (P0 + P1)**: **Overview**, **Quiz Performance** (điểm TB/cao nhất/tỷ lệ đạt & biểu đồ xu hướng), **Learning Activity** (theo ngày + phân bổ hoạt động), **Learning Path Progress**, **Knowledge Mastery** (Leitner 5 hộp + theo chủ đề), và **Weakness Analysis** kèm nút hành động 1-click.
- [x] **Account Profile Modal**: Nhấn vào avatar ở mọi trang để xem thông tin chi tiết, đổi tên hiển thị trực tiếp, xem tổng quan học tập & hồ sơ Agent Memory.
- [x] **AI-powered Document Classification & Approval Gate**: Quy trình 2 giai đoạn `Upload (SHA-256 chống trùng) → Extract/OCR → Calibrated Classification (Lexical + Embedding + LLM Rubric → RELEVANT / POSSIBLY_RELEVANT / IRRELEVANT + gợi ý Workspace) → User Approval (Duyệt / Từ chối / Thử lại) → Chunking & Qdrant`; chặn tuyệt đối Agent truy xuất tài liệu chưa duyệt.
- [x] **Interactive Knowledge Graph v2**: Đồ thị phân tầng không chồng lấn hỗ trợ đủ 7 tính năng (Zoom & Pan, Filter by Status, Search Node, Highlight Prerequisites, Highlight Related Concepts, Node Details & Learning Recommendation).
- [x] **Authorization & Architecture Pytest**: Bộ test tự động (`test_workspace_architecture.py`, `test_document_classification.py`) kiểm chứng cô lập user/workspace, phân loại hiệu chuẩn, duyệt/từ chối và chặn truy xuất tài liệu chưa duyệt.

---

## 🚧 Giai đoạn tiếp theo (Phase 3 & Phase 4)

### Phase 3 — Độ bền dữ liệu, Kiểm thử & Cộng tác
- [ ] Lưu lịch sử hội thoại (`conversations`, `chat_sessions`, `chat_messages`) và **LangGraph Postgres Checkpointer** (`AsyncPostgresSaver`) trên server để đồng bộ đa thiết bị.
- [ ] Thêm tool **`web_search`** (Tavily / DuckDuckGo) cho Multi-Agent khi cần tra cứu thông tin cập nhật.
- [ ] Bộ kiểm thử tự động **Pytest** (Auth, Documents, Hybrid Retrieval, Export, Adaptive APIs) + GitHub Actions CI.
- [ ] Chia sẻ công khai Quiz / Flashcards / Roadmap / Knowledge Graph qua Public Share URL & Phòng thi đấu **Live Quiz Battle** (WebSocket).
- [ ] Gửi email nhắc lịch ôn thẻ đến hạn tự động qua **Celery Beat**.

### Phase 4 — Hệ sinh thái & Quy mô lớn
- [ ] **Audio Briefing**: Chuyển tài liệu / tóm tắt thành podcast ngắn 3–5 phút.
- [ ] **Offline-first PWA**: Ôn Flashcards ngoại tuyến bằng IndexedDB và tự đồng bộ khi có mạng.
- [ ] **Browser Extension (Chrome/Edge)**: Đẩy bài báo web / YouTube transcript thẳng vào cuộc trò chuyện Moon.
- [ ] **Semantic Caching (Redis)** & **Cross-Encoder Re-ranking** nâng cao + triển khai Kubernetes.
