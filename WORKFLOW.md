# 🔄 Luồng hoạt động chi tiết (System Workflows) — Moon AI Study Assistant

> Mô tả toàn bộ luồng hoạt động End-to-End của **Moon — AI Study Assistant** hiện tại: Khởi động hạ tầng → Xác thực JWT & Account Profile → Study Workspaces & Document Library → Hybrid Search & Authenticated AgentContext → LangGraph Multi-Agent (MAGiCore + Self-Refine + HITL + Evaluation) → Phòng học thích ứng Phase 2 → Trung tâm quản lý Workspace & Xuất file.

---

## 0. Kiến trúc tổng thể & Khởi động hệ thống

```mermaid
flowchart LR
    U[Người dùng Web / Mobile PWA] --> FE["Frontend Moon (Next.js 16 · :3000)"]
    FE -- "REST + SSE (JWT Bearer)" --> BE["Backend API (FastAPI · :8000)"]
    BE --> PG[("PostgreSQL 16\n10 Alembic Migrations\n21 ORM Models")]
    BE --> QD[("Qdrant Vector DB\nEmbeddings + page_number")]
    BE --> RD[("Redis\nCelery Broker")]
    RD --> CW["Celery Worker\nExtract / OCR / Chunk / Embed"]
    CW --> PG
    CW --> QD
    BE --> LLM["LLM Providers\nOllama / Gemini / OpenAI"]
```

1. `docker compose up` khởi động PostgreSQL, Redis, Qdrant.
2. Backend chạy `entrypoint.sh` → `alembic upgrade head` (áp dụng đủ 9 migrations, gồm `study_workspaces`, `workspace_documents`, `conversations`) → khởi chạy FastAPI với `/health` kiểm tra đồng thời DB, Redis, Qdrant.
3. Frontend phục vụ ứng dụng Next.js 16, đăng ký Service Worker `/sw.js` + `/manifest.json` để cài đặt như ứng dụng PWA.

---

## 1. Luồng Xác thực & Bảo mật (JWT + Auto-refresh)

1. `POST /api/v1/auth/register` hoặc `/login` xác thực bằng `bcrypt`, trả cặp `access_token` (30 phút) + `refresh_token` (7 ngày).
2. `api.ts` (Axios) và `useChat.ts` (SSE fetch) tự động gắn `Authorization: Bearer <token>`. Khi gặp `401`, tự gọi `POST /auth/refresh` và gửi lại request ban đầu không gián đoạn.
3. Mọi truy vấn dữ liệu ở backend đều khóa chặt theo `current_user.id` (và `deleted_at IS NULL` cho các bảng có Thùng rác).
4. **Account Profile Modal (`UserAvatarButton.tsx`)**: Nhấn vào avatar ở Sidebar, Header trang chủ hoặc Topbar gọi `GET /api/v1/auth/me/summary` để xem thông tin chi tiết tài khoản, tổng quan học tập toàn hệ thống, hồ sơ Agent Memory và đổi tên hiển thị trực tiếp (`PUT /api/v1/auth/me`).

---

## 1.5. Luồng Study Workspaces & Authenticated AgentContext

```mermaid
flowchart TD
    REQ["Chat / Upload Request\n(JWT + workspace_id + conversation_id + document_scope + allow_external)"] --> AUTH["Xác thực user_id từ JWT\n(Không tin user_id từ client)"]
    AUTH --> VAL["workspace_service.validate_conversation_workspace()\nKiểm tra workspace thuộc user & conversation thuộc đúng workspace"]
    VAL --> RES["workspace_service.resolve_authorized_document_ids()\nPostgreSQL là nguồn chuẩn (WorkspaceDocument + Document)"]
    RES --> CTX["build_agent_context() → AgentContext\n(authorized_document_ids, document_scope, allow_external)"]
    CTX --> AGENT["LangGraph Multi-Agent\nlist_documents & search_documents chỉ lọc trong authorized_document_ids"]
```

- **Active Workspace Indicator**: Khi đang ở bất kỳ màn hình nào trong `/chat/[chatId]/*` hoặc `/workspaces/[workspaceId]`, `Sidebar.tsx` hiển thị thẻ **"KHÔNG GIAN ĐANG HỌC"** (kèm nút **Đổi**) và `WorkspaceTopbar.tsx` hiển thị breadcrumb `Trang chủ › Không gian học tập › Cuộc trò chuyện` thông qua `GET /api/v1/workspaces/by-conversation/{conversation_id}`.
- **Document Library cấp Workspace (`/workspaces/[workspaceId]`)**: Tài liệu thuộc quyền sở hữu người dùng (`Document.user_id`) và được gắn vào một hoặc nhiều Workspace qua `WorkspaceDocument`. Khi gỡ tài liệu khỏi 1 Workspace (`DELETE /workspaces/{id}/documents/{doc_id}`), hệ thống chỉ xóa liên kết `WorkspaceDocument` mà không xóa file gốc/Qdrant nếu vẫn dùng ở nơi khác.
- **Document Scope & External Knowledge**: Ngay trên `ChatWindow.tsx`, người dùng chọn 1 trong 3 phạm vi (`Toàn bộ Workspace` / `Tài liệu đã chọn (@)` / `Toàn bộ thư viện`) và bật/tắt **Nguồn ngoài** (`allow_external`, mặc định Tắt). Khi bật, Agent phân tách rõ phần *Theo tài liệu của bạn* và *Kiến thức bổ sung bên ngoài*.

---

## 2. Luồng Nạp Tài liệu đa định dạng + Hybrid Search & Reranking

```mermaid
flowchart TD
    A["Kéo thả file ở Workspace Library / RightPanel\n(PDF, DOCX, TXT/MD, EPUB, ảnh scan)"] --> B["POST /api/v1/workspaces/{id}/documents hoặc /documents/upload\nTính SHA-256 chống trùng + lưu Document (PENDING, approval=PENDING)"]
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

## 3. Luồng LangGraph Multi-Agent (MAGiCore + Self-Refine + HITL + Evaluation)

```mermaid
flowchart TD
    START([User Prompt + History + Tutor Mode + HITL Flag]) --> MEM["Nạp Agent Memory & Ngôn ngữ (user_memories)"]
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
- **Voice Interaction**: Người dùng bấm Micro trên `ChatInput` (Web Speech API STT) để nói câu hỏi và bấm **Nghe** trên `MessageBubble` (`speechSynthesis` TTS) để nghe câu trả lời.
- **Toán học chuẩn LaTeX**: Backend xuất `$...$` / `$$...$$`; Frontend `Markdown.tsx` tự chuẩn hóa `\[...\]`/`\(...\)` và render bằng **KaTeX**.

---

## 4. Luồng Xuất file & Xem PDF trực tiếp trong đoạn chat

1. **Xuất từ trang công cụ (`ExportMenu`)**: `GET /api/v1/export/{quiz|flashcards|learning-path|summary}/{id}?format=pdf|docx|xlsx|csv|apkg`.
2. **Xuất nội dung tùy chỉnh qua AI Agent**: Khi người học yêu cầu *"xuất file PDF lời giải bài tập..."*, Agent gọi `create_custom_document_file` → `export_service.export_custom_content` render PDF/Word/Excel/CSV UTF-8 → lưu riêng theo `user_id` tại `uploads/generated/<user_id>/<file_id>.<ext>`.
3. Trên thẻ file trong `MessageBubble.tsx`:
   - File PDF: bấm vào thẻ hoặc nút **Xem** gọi `GET /export/generated/{id}?inline=true` (kèm JWT) mở **Modal xem PDF trực tiếp**, kèm nút **Tải xuống** độc lập ngay trên thẻ.

---

## 5. Luồng Phòng học thích ứng Phase 2 (`/chat/[chatId]/adaptive`)

1. **Adaptive Learning (`GET /adaptive/recommendations`)**: Đọc `QuizAttempt`, `Flashcard (box <= 2)` và `LearningPathStep` chưa xong → tính mức nắm vững, độ khó đề xuất (`easy`/`medium`/`hard`) và danh sách hành động ôn bù.
2. **Knowledge Graph (`POST /adaptive/knowledge-graph/generate`)**: AI trích xuất 8–12 khái niệm & quan hệ → lưu `knowledge_graphs` → vẽ đồ thị SVG tương tác có panel xem chi tiết từng nút.
3. **Mock Exam (`POST /adaptive/mock-exam/generate`)**: Tạo đề thi bấm giờ đếm ngược (`MM:SS`), khóa đáp án trong lúc làm, tự nộp khi hết giờ và lưu kết quả vào `QuizAttempt`.
4. **Interactive Exercises (`POST /adaptive/exercises/generate` & `/grade`)**: Tạo bài tập điền khuyết/tự luận kèm gợi ý nhiều mức (`Hint 1 → Hint 2`); AI chấm điểm 0–10 và nhận xét bằng Markdown/LaTeX.
5. **AI Study Planner (`POST /adaptive/planner/generate`)**: Tạo lịch học chi tiết từng ngày (`study_plan_items`) với checkbox đánh dấu hoàn thành.
6. **Smart Notes (`/adaptive/notes`)**: Soạn thảo ghi chú Markdown/LaTeX có xem trước KaTeX + 4 lệnh AI (*Mở rộng ý*, *Tóm gọn*, *Chuẩn hóa LaTeX*, *Tạo Flashcards từ ghi chú*).

---

## 6. Luồng Trung tâm quản lý (`/workspace`) & Tiện ích toàn cục

- **Global Search (`Ctrl + K`)**: `GET /workspace/search?q=` tìm đồng thời Cuộc trò chuyện, Tài liệu, Quiz, Flashcards, Lộ trình, Bookmarks.
- **Notification Center**: Chuông trên Header tự cập nhật thẻ Flashcard đến hạn ôn, mục tiêu ngày chưa đạt, và hạn chót Roadmap sắp tới.
- **Trash / Recycle Bin**: Xóa Tài liệu/Quiz/Flashcards/Roadmap gán `deleted_at` (soft-delete); vào `/workspace?tab=trash` để **Khôi phục** hoặc **Xóa vĩnh viễn**.
- **Calendar, Study Goals, Bookmarks & Data Backup/Restore**: Theo dõi lịch học theo tháng, mục tiêu ngày/tuần/tháng, lưu câu trả lời AI quan trọng, và sao lưu/khôi phục toàn bộ dữ liệu qua file JSON.
- **Progress & Analytics Dashboard (`/chat/[chatId]/progress`)**: Gọi `GET /api/v1/progress/dashboard` trả đủ 6 phân khu P0 & P1 (*Overview*, *Quiz Performance*, *Learning Activity*, *Learning Path Progress*, *Knowledge Mastery*, *Weakness Analysis*) kèm bộ lọc 7/14/30 ngày và nút thao tác 1-click sang Quiz / Flashcards / Lộ trình / Học thích ứng.
