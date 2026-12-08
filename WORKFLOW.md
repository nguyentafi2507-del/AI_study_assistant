# 🔄 Luồng hoạt động chi tiết (System Workflows) — Moon AI Study Assistant

> Mô tả toàn bộ luồng hoạt động End-to-End của **Moon — AI Study Assistant** hiện tại: Khởi động hạ tầng → Xác thực JWT & Account Profile → Điều hướng Workspace-First & Authenticated AgentContext → Phân loại & duyệt tài liệu AI + Hybrid Search → LangGraph Multi-Agent (MAGiCore + Self-Refine + HITL + Evaluation) → Luồng Quiz, Flashcards 4 mức SRS & Learning Path (AI & Thủ công) → Phòng học thích ứng → Trung tâm quản lý & Xuất file.

---

## 0. Kiến trúc tổng thể & Khởi động hệ thống

```mermaid
flowchart LR
    U[Người dùng Web / Mobile PWA] --> FE["Frontend Moon (Next.js 16 · :3000)"]
    FE -- "REST + SSE (JWT Bearer)" --> BE["Backend API (FastAPI · :8000)"]
    BE --> PG[("PostgreSQL 16\n10 Alembic Migrations\n21 ORM Models")]
    BE --> QD[("Qdrant Vector DB\nEmbeddings + page_number")]
    BE --> RD[("Redis\nCelery Broker")]
    RD --> CW["Celery Worker\nPhase 1: OCR + AI Classify\nPhase 2: Chunk + Embed"]
    CW --> PG
    CW --> QD
    BE --> LLM["LLM Providers\nOllama / Gemini / OpenAI"]
```

1. `docker compose up` khởi động PostgreSQL, Redis, Qdrant.
2. Backend chạy `entrypoint.sh` → `alembic upgrade head` (áp dụng đủ **10 migrations**, gồm `study_workspaces`, `workspace_documents`, `conversations`, và `document_classification`) → khởi chạy FastAPI với `/health` kiểm tra đồng thời DB, Redis, Qdrant.
3. Frontend phục vụ ứng dụng Next.js 16, đăng ký Service Worker `/sw.js` + `/manifest.json` để cài đặt như ứng dụng PWA.

---

## 1. Luồng Xác thực & Bảo mật (JWT + Auto-refresh)

1. `POST /api/v1/auth/register` hoặc `/login` xác thực bằng `bcrypt`, trả cặp `access_token` (30 phút) + `refresh_token` (7 ngày).
2. `api.ts` (Axios) và `useChat.ts` (SSE fetch) tự động gắn `Authorization: Bearer <token>`. Khi gặp `401`, tự gọi `POST /auth/refresh` và gửi lại request ban đầu không gián đoạn.
3. Mọi truy vấn dữ liệu ở backend đều khóa chặt theo `current_user.id` và `deleted_at IS NULL` (không bao giờ hiển thị không gian hoặc tài liệu đã xóa mềm).
4. **Account Profile Modal (`UserAvatarButton.tsx`)**: Nhấn vào avatar ở mọi trang gọi `GET /api/v1/auth/me/summary` để xem thông tin tài khoản, tổng quan học tập toàn hệ thống, hồ sơ Agent Memory và đổi tên hiển thị trực tiếp (`PUT /api/v1/auth/me`).

---

## 2. Luồng Điều hướng Workspace-First & Authenticated AgentContext

```mermaid
flowchart TD
    HOME["Trang chủ (/chat)\nHiển thị Các không gian học tập của bạn\n(Tóm tắt tài liệu · số phiên · tiến độ)"] --> CHECK{"Đã vào 1 Workspace?\n(workspaceStore.activeWorkspaceId)"}
    CHECK -- "Chưa vào" --> LOCK["Khóa chat & tính năng bên trong\nThông báo chọn/tạo không gian học tập\nSidebar hiển thị Các phiên gần đây (+ menu 3 chấm)"]
    CHECK -- "Đã vào" --> ENTER["Lưu bền vững activeWorkspaceId\nSidebar hiển thị Không gian đang học + nút Thoát\nChỉ liệt kê các phiên trong không gian này"]
    ENTER --> REQ["Chat / Study Request\n(JWT + workspace_id + conversation_id + document_scope + allow_external)"]
    REQ --> AUTH["Xác thực user_id từ JWT"]
    AUTH --> VAL["workspace_service.validate_conversation_workspace()\nKiểm tra workspace & conversation thuộc user"]
    VAL --> RES["workspace_service.resolve_authorized_document_ids()\nPostgreSQL là nguồn chuẩn (chỉ doc APPROVED)"]
    RES --> CTX["build_agent_context() → AgentContext"]
    CTX --> AGENT["LangGraph Multi-Agent\nChỉ truy xuất trong authorized_document_ids"]
```

- **Bền vững trạng thái Workspace (`workspaceStore.ts`)**: Không gian học tập đang mở được lưu bền vững; khi chuyển sang `/workspaces` hay `/workspace`, ứng dụng **không tự động thoát** — chỉ thoát khi người dùng chủ động bấm nút **Thoát**.
- **Sidebar theo ngữ cảnh**:
  - Đang trong Workspace: hiện thẻ trạng thái không gian đang mở, nút **Thoát**, và chỉ hiện các phiên trò chuyện thuộc không gian đó.
  - Đã thoát Workspace: hiện mục **Các phiên gần đây** (ghi rõ tên phiên + tên không gian tương ứng + nút 3 chấm đổi tên/xóa).
- **Document Library cấp Workspace (`/workspaces/[workspaceId]`)**: Một tài liệu thuộc `user_id` có thể gắn vào nhiều Workspace qua `WorkspaceDocument`. Gỡ tài liệu khỏi 1 Workspace (`DELETE /workspaces/{id}/documents/{doc_id}`) chỉ xóa liên kết mà không xóa file gốc/Qdrant nếu vẫn dùng ở nơi khác.
- **Document Scope & Tutor Mode động**: Ngay trên `ChatWindow.tsx`, người dùng có thể đổi chế độ gia sư (`tutor_mode`), phạm vi tài liệu (`Toàn bộ Workspace` / `Tài liệu đã chọn (@)` / `Toàn bộ thư viện`) và bật/tắt **Nguồn ngoài** (`allow_external`) ở từng tin nhắn trong cùng 1 phiên — mỗi thay đổi có hiệu lực ngay từ lượt gửi kế tiếp mà vẫn giữ lịch sử hội thoại.

---

## 3. Luồng Nạp Tài liệu, Phân loại AI 2 giai đoạn & Hybrid Search

```mermaid
flowchart TD
    A["Upload file ở Workspace Library / RightPanel\n(PDF, DOCX, TXT/MD, EPUB, ảnh scan)"] --> B["POST /api/v1/workspaces/{id}/documents hoặc /documents/upload\nTính SHA-256 chống trùng + lưu Document (PENDING, approval=PENDING)"]
    B --> C["Celery Giai đoạn 1: classify_document_task\nEXTRACTING (PyMuPDF/OCR) → CLASSIFYING (Lexical + Embedding + LLM Rubric)"]
    C --> D{"Kết quả phân loại\nRELEVANT / POSSIBLY_RELEVANT / IRRELEVANT"}
    D --> E["Dừng ở AWAITING_APPROVAL\n(Chưa chunk/embed · Agent KHÔNG thể truy xuất)"]
    E -- "User bấm Duyệt & Nạp AI\nPOST /documents/{id}/approve" --> F["Celery Giai đoạn 2: index_document_task\nChunking (page_number) → Embedding → Qdrant + DocumentChunk → READY"]
    E -- "User bấm Từ chối\nPOST /documents/{id}/reject" --> G["REJECTED (Giữ file an toàn · AI không dùng)"]

    Q["Truy vấn RAG từ Agent / Quiz / Graph"] --> H1["Vector Search (Qdrant · chỉ doc APPROVED)"]
    Q --> H2["BM25 Tiếng Việt (DocumentChunk DB)"]
    H1 --> RRF["Reciprocal Rank Fusion (RRF, k=60)"]
    H2 --> RRF
    RRF --> RR["Reranker đa tín hiệu\n(RRF + Term Coverage + Exact Phrase Boost)"]
    RR --> CTX["Top-k chunks kèm số trang (SourceOut)"]
```

---

## 4. Luồng LangGraph Multi-Agent (MAGiCore + Self-Refine + HITL + Evaluation)

```mermaid
flowchart TD
    START([User Prompt + History + Tutor Mode + Document Scope + HITL Flag]) --> MEM["Nạp Agent Memory & Ngôn ngữ (user_memories)"]
    MEM --> GATE{"Yêu cầu đa bước?"}
    GATE -- "Có" --> PLAN["1. Planner Agent\nLập kế hoạch 2–4 bước → SSE: plan"]
    GATE -- "Không" --> SOLVER
    PLAN --> SOLVER["2. Solver Agent (5 AI Tutor Modes + 10 Tools)"]
    SOLVER -- "Có tool_calls & bật HITL cho tool nhạy cảm" --> HITL["Dừng chờ duyệt → SSE: approval_required\n(User bấm Duyệt & Thực hiện)"]
    SOLVER -- "Có tool_calls thường" --> TOOLS["ToolNode (Hybrid Search, Quiz, Flashcards,\nCustom Export, Save Memory...)"]
    TOOLS --> SOLVER
    SOLVER -- "Đã xong bản nháp & là bài giảng/giải bài" --> REV["3. MAGiCore Reviewer Agent\nKiểm tra logic, LaTeX & từng bước"]
    SOLVER -- "Câu hỏi ngắn" --> EVAL
    REV -- "REFINE" --> REF["4. Refiner Agent (Self-Refine)\nTinh chỉnh chi tiết từng bước & stream token"]
    REV -- "PASS" --> EVAL["5. Evaluator Agent\nChấm điểm → lưu agent_evaluations → SSE: evaluation"]
    REF --> EVAL
    EVAL --> DONE([SSE: done → Hiển thị KaTeX + Audio TTS + Bookmark + Eval Badge])
```

- **5 AI Tutor Modes**: `default` (MAGiCore từng bước), `socratic` (gợi mở), `eli5` (đơn giản), `exam_coach` (luyện thi), `strict_critic` (phản biện).
- **Voice Interaction**: Nút Micro trên `ChatInput` (Web Speech API STT) hiển thị trạng thái đang nghe rõ ràng; nút **Nghe** trên `MessageBubble` (`speechSynthesis` TTS) đọc to câu trả lời.
- **Toán học chuẩn LaTeX**: Backend chèn biến an toàn không dùng `str.format()` để tránh đụng ngoặc nhọn LaTeX (`\frac{a}{b}`); Frontend `Markdown.tsx` tự chuẩn hóa `\[...\]`/`\(...\)` và render bằng **KaTeX**.

---

## 5. Luồng Quiz, Flashcards (SRS 4 mức) & Learning Path (AI & Thủ công)

### 5.1. Quiz (`/chat/[chatId]/quiz`)
1. Người dùng chọn **AI tạo Quiz** (từ tài liệu Workspace/chat) hoặc **Tự tạo Quiz thủ công** (`POST /study/quiz/manual`, hỗ trợ cả trắc nghiệm `MCQ` và Đúng/Sai `TRUE_FALSE`).
2. Khi làm bài: hỗ trợ **Đánh dấu xem lại (Flag)** từng câu và điều hướng nhanh.
3. Khi nộp bài: hệ thống chấm điểm, lưu `QuizAttempt`, hiển thị giải thích từng câu và cung cấp nút **Tạo Flashcards từ X câu trả lời sai** (`POST /study/flashcards/from-mistakes`) để ôn bù ngay lập tức.

### 5.2. Flashcards 3D & Leitner SRS 4 mức (`/chat/[chatId]/flashcards`)
1. Tạo bộ thẻ bằng **AI** hoặc **Tự tạo thủ công** (`POST /study/flashcards/manual`).
2. Quản lý thẻ trực tiếp inline: **+ Thêm thẻ** (`POST /study/flashcard-sets/{id}/cards`), **Sửa thẻ** (`PUT /study/flashcards/{id}`), **Xóa thẻ** (`DELETE /study/flashcards/{id}`).
3. Chọn chế độ học: **Tất cả** / **Chỉ thẻ đến hạn** / **Xáo trộn**.
4. Lật thẻ 3D và tự đánh giá 4 mức qua `POST /study/flashcards/review`:
   - `forgot` (*Không nhớ*) → về **Box 1** (ôn lại sau 1 ngày).
   - `hard` (*Khó nhớ*) → lùi 1 box (tối thiểu Box 1, ôn sau 1–2 ngày).
   - `good` (*Nhớ được*) → lên **+1 box** (chu kỳ Leitner chuẩn 1 / 2 / 4 / 7 / 14 ngày).
   - `easy` (*Nhớ rất tốt*) → nhảy **+2 box** (tối đa Box 5, chu kỳ tối thiểu 4 ngày).

### 5.3. Learning Path (`/chat/[chatId]/learning-path`)
1. Tạo lộ trình bằng **AI** (bám tài liệu / mở rộng nguồn ngoài / kiến thức AI) hoặc **Tự tạo lộ trình thủ công** (`POST /learning-path/manual`).
2. Chỉnh sửa trực tiếp trên lộ trình hiện có: **Thêm chặng** (`POST /learning-path/{id}/steps`), **Sửa chặng** (`PUT /learning-path/steps/{id}`), **Xóa chặng** (`DELETE /learning-path/steps/{id}` — tự đánh số thứ tự `step_index` lại, giữ nguyên tiến độ các chặng đã học).
3. Mỗi chặng hiển thị nhãn trạng thái rõ ràng (**Hoàn thành / Đang học / Sắp tới**), hỗ trợ sinh bài giảng Markdown streaming, hỏi đáp chặng (`StepChatPanel`), và tạo Quiz/Flashcards từ bài giảng chặng.

---

## 6. Luồng Xuất file & Xem PDF trực tiếp trong đoạn chat

1. **Xuất từ trang công cụ (`ExportMenu`)**: `GET /api/v1/export/{quiz|flashcards|learning-path|summary}/{id}?format=pdf|docx|xlsx|csv|apkg`.
2. **Xuất nội dung tùy chỉnh qua AI Agent**: Agent gọi `create_custom_document_file` → `export_service.export_custom_content` render PDF/Word/Excel/CSV UTF-8 → lưu riêng theo `user_id` tại `uploads/generated/<user_id>/<file_id>.<ext>`.
3. Trên thẻ file trong `MessageBubble.tsx`: bấm vào file PDF gọi `GET /export/generated/{id}?inline=true` (kèm JWT) mở **Modal xem PDF trực tiếp**, kèm nút **Tải xuống** độc lập.

---

## 7. Luồng Phòng học thích ứng (`/chat/[chatId]/adaptive`)

1. **Adaptive Learning (`GET /adaptive/recommendations`)**: Đọc `QuizAttempt`, `Flashcard (box <= 2)` và `LearningPathStep` chưa xong → tính mức nắm vững, độ khó đề xuất và danh sách hành động ôn bù.
2. **Knowledge Graph (`POST /adaptive/knowledge-graph/generate`)**: AI trích xuất khái niệm & quan hệ theo đúng tài liệu của Workspace hiện tại → lưu `knowledge_graphs` → `KnowledgeGraphViewer` tự mở rộng kích thước canvas khi có nhiều node, hỗ trợ Zoom/Pan, Filter, Search, Highlight Prerequisites & Related.
3. **Mock Exam (`POST /adaptive/mock-exam/generate`)**: Đề thi bấm giờ đếm ngược (`MM:SS`), khóa đáp án trong lúc thi, tự nộp khi hết giờ và lưu `QuizAttempt`.
4. **Interactive Exercises (`POST /adaptive/exercises/generate` & `/grade`)**: Bài tập điền khuyết/tự luận kèm gợi ý nhiều mức (`Hint 1 → Hint 2`) và AI chấm điểm 0–10 chuẩn LaTeX.
5. **AI Study Planner (`POST /adaptive/planner/generate`)**: Lịch học chi tiết từng ngày (`study_plan_items`) với checkbox đánh dấu hoàn thành.
6. **Smart Notes (`/adaptive/notes`)**: Soạn thảo ghi chú Markdown/LaTeX có xem trước KaTeX + 4 lệnh AI (*Mở rộng ý*, *Tóm gọn*, *Chuẩn hóa LaTeX*, *Tạo Flashcards từ ghi chú*).

---

## 8. Luồng Trung tâm quản lý (`/workspace`) & Thống kê (`/chat/[chatId]/progress`)

- **Global Search (`Ctrl + K`)**: `GET /workspace/search?q=` tìm đồng thời Cuộc trò chuyện, Tài liệu, Quiz, Flashcards, Lộ trình, Bookmarks.
- **Notification Center**: Tự cập nhật thẻ Flashcard đến hạn ôn, mục tiêu ngày chưa đạt, và hạn chót Roadmap sắp tới.
- **Trash / Recycle Bin**: Xóa Tài liệu/Quiz/Flashcards/Roadmap gán `deleted_at` (soft-delete); vào `/workspace?tab=trash` để **Khôi phục** hoặc **Xóa vĩnh viễn**.
- **Calendar, Study Goals, Bookmarks & Data Backup/Restore**: Theo dõi lịch học theo tháng, mục tiêu ngày/tuần/tháng, lưu câu trả lời AI quan trọng, và sao lưu/khôi phục toàn bộ dữ liệu qua file JSON.
- **Progress & Analytics Dashboard (`/chat/[chatId]/progress`)**: `GET /api/v1/progress/dashboard` trả đủ 6 phân khu (*Overview*, *Quiz Performance*, *Learning Activity*, *Learning Path Progress*, *Knowledge Mastery*, *Weakness Analysis*) kèm bộ lọc 7/14/30 ngày và nút thao tác 1-click.

---

## 9. Luồng Đo lường & Feature Flags Nghiên cứu (Giai đoạn 0)

- Hệ thống cờ cấu hình trong `backend/app/config.py` & `.env.example` (mặc định **TẮT** để giữ nguyên 100% hành vi hiện tại):
  `RAG_CONTEXT_REORDER=false`, `RAG_CONTEXT_TOP_K=8`, `BKT_ENABLED=false`, `RERANKER_MODE=rule`, `SELF_RAG_RELEVANCE_GRADING=false`, `SELF_RAG_GROUNDING_CHECK=false`.
- Chạy đánh giá chuẩn trên 36 câu hỏi / 3 Workspace (`benchmarks/dataset.json`) và so sánh với `benchmarks/baseline.json` bằng một lệnh:
  `python benchmarks/run_benchmark.py --compare benchmarks/baseline.json` (thêm `--live` để gọi LLM thật).
- **Giai đoạn 1 (Lost in the Middle):** Khi `RAG_CONTEXT_REORDER=true`, tầng build prompt (`tools.py`, `study.py`) sắp xếp lại ngữ cảnh bằng `reorder_lost_in_the_middle` (hạng 1 đầu, hạng 2 cuối) mà giữ nguyên thứ tự `SourceOut`; mặc định giữ **TẮT** theo kết quả ma trận Giai đoạn 1 (`benchmarks/PHASE1_REPORT.md`).
- **Giai đoạn 2 (BKT — Concept Mastery):** Khi `BKT_ENABLED=true`, sau nộp Quiz/Mock Exam, ôn Flashcard (`forgot`=sai, `good`/`easy`=đúng, `hard` mặc định bỏ qua) và chấm Exercise, hệ thống chuẩn hóa `concept` (ưu tiên khớp node Knowledge Graph), chống tính lặp 1 lần/mục/ngày (`bkt_daily_item_logs`), cập nhật `concept_mastery`, cung cấp API `GET /api/v1/adaptive/concept-mastery`, bổ sung khuyến nghị khi `attempts >= 3` và tô màu node Knowledge Graph kèm mũi tên tiên quyết (mặc định giữ **TẮT**, báo cáo tại `benchmarks/PHASE2_REPORT.md` & `benchmarks/PAPERS_FINAL_REPORT.md`).
- **Bước 4 (Kiểm tra bám nguồn nhẹ — ISSUP Self-RAG):** Khi `SELF_RAG_GROUNDING_CHECK=true` và `allow_external=false`, cuối luồng SSE (`/study/chat/stream`, `/study/agent/stream`) hệ thống chạy `safe_check_grounding` (0 lần gọi LLM, < 5 ms p95) so khớp các ý chính & công thức LaTeX với các chunk đã truy xuất; nếu phát hiện ý chưa có tài liệu chống lưng thì phát thêm sự kiện SSE tương thích ngược `{"type": "grounding_note", "message": "Một phần câu trả lời không có trong tài liệu đã chọn"}` để hiển thị badge nhỏ trên `MessageBubble.tsx` mà không sửa hay chặn câu trả lời (mặc định giữ **TẮT**).
- **Benchmark v3 (`--real`):** Chạy đo trực tiếp trên Qdrant + embedding thật (`qwen3-embedding:0.6b`) với 349 chunks (kèm nhiễu OCR), 66 câu RAG, 24 câu leak set và 12 câu global set qua `python benchmarks/run_benchmark.py --real --dataset benchmarks/dataset_v3.json`. Báo cáo tổng kết quyết định mọi bài báo nằm tại `benchmarks/PAPERS_FINAL_REPORT.md`.
- **Chẩn đoán tài liệu thật 5 tầng (`tools/diagnose_rag.py`) & `OLLAMA_NUM_CTX`:** Chạy `python tools/diagnose_rag.py --user-id <UID> --workspace-id <WSID> --questions-file benchmarks/real_questions.json` để xác định `first_failing_layer` (`EXTRACT_FAIL` → `CHUNK_SPLIT` → `RETRIEVE_*` → `PROMPT_TRUNCATED` → `GENERATION_FAIL`), mặc định không in nội dung tài liệu. Khi bật `RAG_LOG_PROMPT_STATS=true`, `OLLAMA_NUM_CTX=8192`, `RAG_WARN_PROMPT_TRUNCATION=true`, hệ thống ghi nhận số token/cắt ngầm và báo SSE tương thích ngược (báo cáo tại `benchmarks/REAL_DOC_REPORT.md`).
