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
- [x] **Bộ kiểm thử tự động Pytest (7 files · 31 tests)**: `test_workspace_architecture.py`, `test_document_classification.py`, `test_study_manual_and_srs.py`, `test_e2e_and_benchmark.py`, `test_research_flags_and_benchmark.py`, `test_lost_in_the_middle.py`, `test_bkt_mastery.py`.
- [x] **Tích hợp nghiên cứu — Giai đoạn 0 & 0.5 (Nền tảng đo lường & Feature Flags)**: 6 cờ cấu hình mặc định TẮT, bộ benchmark v2.0 (199 chunks / 3 Workspace / 36 câu hỏi), `benchmarks/baseline.json` (offline) và `benchmarks/baseline_live.json` (live `ollama:qwen3:8b`, 3 runs).
- [x] **Tích hợp nghiên cứu — Giai đoạn 1 (Lost in the Middle)**: Hàm thuần `reorder_lost_in_the_middle` trong `retrieval.py`, gắn cờ `RAG_CONTEXT_REORDER` & `RAG_CONTEXT_TOP_K` ở tầng build prompt (giữ nguyên `SourceOut`), ma trận 8 tổ hợp Offline + Live (`benchmarks/PHASE1_REPORT.md`); **giữ tắt mặc định** theo kết quả đo thực tế.
- [x] **Tích hợp nghiên cứu — Giai đoạn 2 / 2.1 / 2.2 (BKT — Bayesian Knowledge Tracing)**: Migration `j0f7b4c28a96` đã kiểm chứng `upgrade/downgrade/upgrade` trên PostgreSQL 16, `bkt_service.py` (chống lặp 1 lần/mục/ngày, gắn nhãn ràng buộc theo KG giảm nhãn sai còn 1/36 = 2.8%, giữ lịch sử & đánh dấu `is_legacy_node` khi tạo lại KG, `hard=skip`, ngưỡng ≥3 lần thử), `parse_llm_json` chịu lỗi backslash LaTeX đơn, API `GET /api/v1/adaptive/concept-mastery`, gợi ý tạo KG trên trang Adaptive & tô màu node Knowledge Graph kèm ghi chú ước lượng (`benchmarks/PHASE2_REPORT.md`, `PHASE2_1_REPORT.md`, `PHASE2_2_REPORT.md`); mặc định `BKT_ENABLED=False`.

### 5. Các giai đoạn nghiên cứu TẠM DỪNG / KHÔNG LÀM (dựa trên số liệu thực tế)
- **Giai đoạn 3 — Cross-encoder Re-ranking (Nogueira & Cho 2019): KHÔNG LÀM.**
  - *Lý do bằng số liệu:* Trên bộ benchmark v2.0 (199 chunks có nhiễu gần nghĩa + 19/30 câu diễn đạt khác từ vựng), reranker luật hiện tại đã đạt **`Hit@8 = 96.7%` (29/30)** với độ trễ truy xuất chỉ **`1.86 ms` p50 / `2.21 ms` p95** (không cần tải model nặng ~1–2 GB hay tăng độ trễ CPU ~300–1500 ms/lượt).
  - *Điều kiện xem lại:* Chỉ triển khai nếu khi mở rộng lên tài liệu thật dài hàng trăm trang/nhiều file trong 1 Workspace mà **`Hit@8 < 90%`** hoặc **`MRR < 0.60`** trên tập câu hỏi thật của người dùng.
- **Giai đoạn 4 — Self-RAG bản mô phỏng (Asai 2023): KHÔNG LÀM.**
  - *Lý do bằng số liệu:* Trên LLM thật `ollama:qwen3:8b` (`benchmarks/baseline_live.json`, 3 runs = 108 lượt), hệ thống hiện tại đã đạt **`100.0% ± 0.0%` từ chối bịa (6/6 câu ngoài tài liệu)** và **`97.2% ± 0.0%` bám nguồn** với đúng **`1.00` lượt gọi LLM/lượt** (`p95 = 3.77s`). Việc thêm 1–2 lượt gọi LLM chấm relevance/grounding sẽ đẩy p95 lên ~6–8s mà lợi ích biên rất nhỏ.
  - *Điều kiện xem lại:* Chỉ triển khai nếu chuyển sang model LLM khác có tỷ lệ bịa đặt trên câu ngoài tài liệu **> 10%**, hoặc ghi nhận nhiều trường hợp rò rỉ kiến thức tiền huấn luyện (như `math_05` khi trượt truy xuất) trên dữ liệu sử dụng thật.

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
- [ ] **GraphRAG-lite (chỉ triển khai khi có yêu cầu riêng)**: Nhóm khái niệm trong Knowledge Graph thành cụm, tóm tắt từng cụm, dùng cho câu hỏi tổng hợp toàn Workspace và cải thiện Learning Path/Mock Exam. *Điều kiện:* chỉ đáng khi Workspace có nhiều tài liệu; chi phí gọi LLM cao nên phải chạy theo yêu cầu người dùng và lưu cache kết quả.
- [ ] **Semantic Cache / GPTCache (chỉ ghi thiết kế, chưa code)**: Ràng buộc bắt buộc nếu sau này triển khai:
  - Khóa cache bắt buộc gồm `user_id`, `workspace_id`, phạm vi tài liệu, `tutor_mode`, ngôn ngữ, `allow_external`.
  - **Tuyệt đối không dùng chung cache giữa các user.**
  - Xóa/invalidate cache ngay khi tài liệu được thêm, gỡ, duyệt hoặc xóa.
  - Không cache lượt có gọi tool, câu hỏi phụ thuộc Agent Memory cá nhân, hoặc nội dung cần tính ngẫu nhiên (Quiz/Flashcards/Exercises).
  - Đặt ngưỡng độ giống cosine cao; đặc biệt cẩn trọng với câu hỏi chứa số liệu hoặc công thức toán học.
- [ ] Triển khai Kubernetes & autoscaling.
