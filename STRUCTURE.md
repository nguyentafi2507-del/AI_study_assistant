# 📁 Cấu trúc thư mục — Moon (AI Study Assistant)

> Tài liệu mô tả chi tiết cấu trúc toàn bộ dự án và vai trò từng file/thư mục, cập nhật đồng bộ 100% theo codebase hiện tại (**Workspace-First UX + Authenticated AgentContext + AI Document Classification & Approval Gate + LangGraph Multi-Agent + Quiz/Flashcards/Learning Path AI & Manual + 4-level Leitner SRS + Adaptive Studio + Moon Night-Sky PWA**).

---

## 🗂️ Tổng quan cây thư mục gốc

```
AI_study_assistant/
├── .env                         # Biến môi trường local (DB, Redis, Qdrant, LLM API keys, JWT secret)
├── .env.example                 # Template cấu hình mẫu kèm giải thích từng biến
├── .gitignore                   # Quy tắc bỏ qua file (gồm `!frontend/src/lib/` để không ẩn lib frontend)
├── docker-compose.yml           # Khởi chạy toàn hệ thống: backend, celery_worker, frontend, postgres, redis, qdrant
├── LICENSE                      # Giấy phép MIT
├── README.md                    # Tổng quan dự án, tính năng, kiểm thử & hướng dẫn khởi động nhanh
├── ROADMAP.md                   # Lộ trình phát triển & tổng kết các Phase đã hoàn thành
├── STRUCTURE.md                 # Tài liệu này — bản đồ cấu trúc chi tiết toàn bộ dự án
├── WORKFLOW.md                  # Tài liệu mô tả chi tiết các luồng hoạt động End-to-End
│
├── backend/                     # Python FastAPI — REST API, LangGraph Multi-Agent, Hybrid RAG, Celery worker
├── benchmarks/                  # Giai đoạn 0: Bộ đo chuẩn 36 câu hỏi (`dataset.json`), runner (`run_benchmark.py`) & `baseline.json`
├── frontend/                    # Next.js 16 (React 19) — Giao diện Moon Night-Sky, KaTeX, Voice, PWA
├── docs/                        # Tài liệu kỹ thuật (SETUP.md, API.md, CONTRIBUTING.md)
├── infra/                       # Cấu hình hạ tầng (Nginx reverse proxy)
└── uploads/                     # Lưu trữ file upload & file do AI Agent sinh (`uploads/generated/<user_id>/`)
```

---

## 🐍 Backend (`backend/`)

```
backend/
├── Dockerfile                   # Python 3.11-slim + Tesseract OCR (vie/eng) + fonts-dejavu-core (PDF tiếng Việt)
├── .dockerignore
├── entrypoint.sh                # Tự động chạy `alembic upgrade head` khi RUN_MIGRATIONS=true
├── alembic.ini
├── requirements.txt             # FastAPI, SQLAlchemy, LangGraph, LangChain, Qdrant, PyMuPDF, python-docx, openpyxl, genanki...
├── pyproject.toml
│
├── alembic/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/                # 11 Alembic migrations
│       ├── 6dfd40c94d57_init.py                               # Khởi tạo schema ban đầu
│       ├── a1c4e7b92d10_study_content_document_nullable.py    # Cho phép document_id = NULL (tổng hợp cả phiên / tạo thủ công)
│       ├── b7d2f3a81c45_learning_step_lesson.py               # Thêm objectives & lesson_content vào chặng roadmap
│       ├── c3e9a5d71f20_path_allow_external.py                # Thêm cờ allow_external cho lộ trình học
│       ├── d4f1b8c62e30_study_session_seconds.py              # Bổ sung duration_seconds & conversation_id cho StudySession
│       ├── e5a2c9d73b41_chunk_page_number.py                  # Lưu page_number cho từng DocumentChunk
│       ├── f6b3d0e84c52_workspace_agent_features.py           # Thêm user_memories, study_goals, bookmarks, agent_evaluations + soft-delete deleted_at
│       ├── g7c4e1f95d63_adaptive_study_phase2.py              # Thêm smart_notes, study_plan_items, knowledge_graphs
│       ├── h8d5f2a06e74_study_workspace_architecture.py       # Thêm study_workspaces, workspace_documents, conversations & backfill workspace_id
│       ├── i9e6a3b17f85_document_classification.py            # Thêm checksum, approval_status, classification, relevance_score, detected_topics, explanation, suggested_workspace
│       └── j0f7b4c28a96_bkt_concept_mastery.py                # Giai đoạn 2: thêm concept_mastery, bkt_daily_item_logs & cột concept trên quiz_questions, flashcards
│
├── tests/                       # 7 bộ kiểm thử tự động Pytest (31 test cases)
│   ├── test_workspace_architecture.py                         # Cô lập user/workspace, chia sẻ & gỡ tài liệu an toàn, AgentContext scopes
│   ├── test_document_classification.py                        # Phân loại tài liệu 3 mức, duyệt/từ chối/retry & chặn RAG chưa duyệt
│   ├── test_study_manual_and_srs.py                           # Quiz thủ công (MCQ/TRUE_FALSE), Flashcards từ câu sai, CRUD thẻ + SRS 4 mức, Learning Path CRUD/re-index
│   ├── test_e2e_and_benchmark.py                              # E2E các tính năng cốt lõi, cascade delete & performance benchmarks
│   ├── test_research_flags_and_benchmark.py                   # Giai đoạn 0/0.5: kiểm tra 6 feature flags mặc định tắt, dataset 199 chunks / 36 câu & baseline runner
│   ├── test_lost_in_the_middle.py                             # Giai đoạn 1: unit tests hàm `reorder_lost_in_the_middle` (chẵn/lẻ/0/1/2, giữ nguyên SourceOut)
│   └── test_bkt_mastery.py                                    # Giai đoạn 2: công thức BKT, chống lặp trong ngày, khớp node KG, hard=skip, cô lập user/WS, fault-tolerance
│
└── app/
    ├── __init__.py
    ├── main.py                  # Entry point FastAPI: lifespan, CORS, middleware, routes & /health (DB, Redis, Qdrant)
    ├── config.py                # Pydantic Settings nạp từ .env
    ├── dependencies.py          # Dependency Injection (get_db, get_current_user, get_current_active_user)
    │
    ├── core/
    │   ├── database.py          # Async SQLAlchemy Engine, async_sessionmaker, Base
    │   ├── security.py          # Hash mật khẩu bcrypt, tạo & xác thực JWT
    │   ├── middleware.py        # RequestLoggingMiddleware & RateLimitMiddleware
    │   ├── exceptions.py        # Custom Exceptions & global exception handlers
    │   ├── logging.py           # Cấu hình log chuẩn
    │   ├── sse.py               # Tiện ích format Server-Sent Events
    │   ├── document_extractor.py# Trích xuất đa định dạng: PDF, ảnh/PDF scan (OCR Tesseract), DOCX, TXT/MD, EPUB
    │   └── pdf_extractor.py     # Trích xuất text & đếm trang PDF
    │
    ├── models/                  # SQLAlchemy ORM Models (21 models)
    │   ├── __init__.py          # Export toàn bộ 21 models cho Alembic
    │   ├── user.py              # User, RefreshToken
    │   ├── document.py          # Document (approval_status, classification, deleted_at, workspace_links), DocumentChunk (page_number)
    │   ├── study_content.py     # Quiz, QuizQuestion (MCQ / TRUE_FALSE), FlashcardSet, Flashcard (Leitner box 1–5), Summary
    │   ├── learning_path.py     # LearningPath (workspace_id, allow_external, deleted_at), LearningPathStep (objectives, lesson_content)
    │   ├── progress.py          # QuizAttempt, StudySession (gắn workspace_id)
    │   ├── workspace.py         # StudyWorkspace, WorkspaceDocument, Conversation, UserMemory, StudyGoal, Bookmark, AgentEvaluation
    │   └── adaptive.py          # SmartNote, StudyPlanItem, KnowledgeGraphSnapshot
    │
    ├── schemas/                 # Pydantic v2 Schemas
    │   ├── auth.py
    │   ├── document.py
    │   ├── study.py             # Chat, Quiz (AI & Manual), Flashcards (AI, Manual, From-Mistakes, Update, 4-level Review), Summary
    │   ├── learning_path.py
    │   ├── progress.py
    │   └── workspace.py         # StudyWorkspaceCreate/Update/Out, WorkspaceConversation, WorkspaceProgress
    │
    ├── api/
    │   ├── router.py            # Đăng ký 9 router v1 dưới `/api/v1`
    │   └── v1/
    │       ├── auth.py          # /auth/* (kèm PUT /auth/me, GET /auth/me/summary)
    │       ├── workspaces.py    # /workspaces/* (CRUD StudyWorkspace, Document Library upload/attach/unlink, Conversations, Progress, by-conversation)
    │       ├── documents.py     # /documents/* (upload, approve/reject/retry classification, soft-delete vào Thùng rác)
    │       ├── study.py         # /study/{chat,chat/stream,agent/stream}, /quiz, /quiz/manual, /flashcards, /flashcards/manual, /flashcards/from-mistakes, /flashcard-sets/{id}/cards, /flashcards/{id}, /flashcards/review, /summary
    │       ├── learning_path.py # /learning-path/* (AI generate, /manual, /{id}/steps, /steps/{id} PUT/DELETE, lesson stream, step chat, quiz/flashcards từ chặng)
    │       ├── progress.py      # /progress/dashboard, /quiz-attempt, /study-session
    │       ├── export.py        # /export/{quiz|flashcards|learning-path|summary}/{id}, /export/generated/{file_id}?inline=true|false
    │       ├── workspace.py     # /workspace/{memory|search|trash|notifications|calendar|goals|bookmarks|evaluations|backup|restore}
    │       └── adaptive.py      # /adaptive/{recommendations|knowledge-graph|planner|mock-exam|exercises|notes}
    │
    ├── services/
    │   ├── auth_service.py
    │   ├── bkt_service.py         # Giai đoạn 2: Bayesian Knowledge Tracing (bkt_update thuần, chống lặp ngày, khớp node KG, khuyến nghị tiên quyết yếu)
    │   ├── workspace_service.py   # CRUD StudyWorkspace (lọc deleted_at IS NULL), WorkspaceDocument (attach/unlink an toàn), resolve_authorized_document_ids (chỉ APPROVED), Workspace Progress
    │   ├── document_classifier.py # AI Document Classification hiệu chuẩn 3 tín hiệu (Lexical + Embedding Cosine + LLM Rubric)
    │   ├── document_service.py    # Upload (SHA-256 chống trùng), duyệt/từ chối/retry phân loại, Celery dispatch 2 giai đoạn, soft-delete
    │   ├── session_utils.py       # Kiểm tra tài liệu thuộc phiên, parse JSON từ LLM
    │   ├── ai_service.py          # Điều phối Hybrid RAG (Vector + BM25 RRF + Rerank) & streaming
    │   ├── quiz_service.py        # Sinh/chuẩn hóa/quản lý Quiz (hỗ trợ soft-delete)
    │   ├── flashcard_service.py   # Sinh Flashcards, tạo thủ công, CRUD từng thẻ & Leitner SRS 4 mức (forgot/hard/good/easy → Box 1–5)
    │   ├── summary_service.py     # Tóm tắt 5 phong cách (brief, detailed, bullet_points, executive, mindmap)
    │   ├── mindmap_utils.py       # Chuẩn hóa dàn ý sang Mermaid mindmap
    │   ├── learning_path_service.py # Lộ trình 3 chế độ nguồn kiến thức, bài giảng stream, hỏi đáp chặng
    │   ├── progress_service.py    # Thống kê 6 phân khu P0/P1: Overview, Quiz Performance, Learning Activity, Learning Path Progress, Knowledge Mastery, Weakness Analysis
    │   ├── export_service.py      # Xuất PDF (fitz.Story), Word (python-docx), Excel (openpyxl), CSV, Anki (.apkg) + lưu file Agent sinh
    │   └── stream_utils.py
    │
    ├── ai/
    │   ├── base_provider.py     # BaseLLMProvider (generate, stream, embed, generate_structured)
    │   ├── factory.py           # `build_provider` & `build_chat_model` (Gemini / OpenAI / Ollama)
    │   ├── ollama_provider.py
    │   ├── gemini_provider.py
    │   ├── openai_provider.py
    │   ├── embeddings.py
    │   ├── vector_store.py      # Qdrant wrapper
    │   ├── retrieval.py         # BM25 tiếng Việt + Reciprocal Rank Fusion (RRF) + Multi-signal Reranker + `reorder_lost_in_the_middle` (Giai đoạn 1)
    │   ├── grounding_check.py   # Bước 4: Kiểm tra bám nguồn nhẹ phi-LLM (ISSUP Self-RAG, tách LaTeX & văn bản bỏ dấu cho OCR, 0 LLM calls)
    │   ├── prompt_stats.py      # Đo token prompt, hiệu lực `OLLAMA_NUM_CTX` & cảnh báo cắt ngầm (chỉ log thống kê, không log nội dung)
    │   ├── key_pool.py          # Xoay vòng round-robin 3 API key/model & thông báo thời gian chờ khi chạm rate-limit
    │   ├── stream_utils.py      # `ThinkStripper` lọc `<think>...</think>` khi stream
    │   ├── agent/               # LangGraph Multi-Agent System
    │   │   ├── __init__.py
    │   │   ├── context.py       # Authenticated AgentContext & build_agent_context (xác thực quyền workspace/conversation/document_scope)
    │   │   ├── graph.py         # 5 tác tử: Planner → Solver (5 Tutor Modes + allow_external + HITL, an toàn với LaTeX) → MAGiCore Reviewer → Self-Refine → Evaluator
    │   │   └── tools.py         # 10 tools khóa chặt theo `ctx.authorized_document_ids` (kèm `create_custom_document_file`, `save_user_memory`)
    │   └── prompts/             # Prompt templates tiếng Việt
    │       ├── quiz_prompt.py
    │       ├── flashcard_prompt.py
    │       └── summary_prompt.py
    │
    └── tasks/
        ├── celery_app.py
        └── document_tasks.py    # Pipeline nền 2 giai đoạn: (1) Extract/OCR → AI Classify | (2) sau duyệt: Chunk (page_number) → Embed → Qdrant & DB
```

---

## ⚛️ Frontend (`frontend/`)

```
frontend/
├── Dockerfile
├── .env.local
├── package.json                 # Next 16, React 19, Tailwind v4, Zustand, React Query, KaTeX, remark-math, rehype-katex, remark-gfm
├── next.config.ts
├── tsconfig.json
│
├── public/
│   ├── manifest.json            # PWA Manifest (Moon AI installable app)
│   ├── sw.js                    # Service Worker cho PWA
│   └── brand/
│       ├── moon.png             # Logo gốc
│       └── moon-logo.png        # Logo Moon tối ưu hóa (384px)
│
└── src/
    ├── app/
    │   ├── icon.png             # Favicon Moon (128px)
    │   ├── globals.css          # Moon Night-Sky theme (`night-sky`, `card-night`, `moon-logo`, KaTeX dark styles)
    │   ├── layout.tsx           # Root layout: Inter font, KaTeX CSS, PWA viewport/manifest, Providers
    │   ├── page.tsx             # Redirect /login hoặc /chat
    │   ├── (auth)/              # Đăng nhập & Đăng ký (Dark/Light toggle + MoonLogo)
    │   │   ├── layout.tsx
    │   │   ├── login/page.tsx
    │   │   └── register/page.tsx
    │   └── (dashboard)/
    │       ├── layout.tsx       # Auth Guard + nền `night-sky`
    │       ├── workspaces/
    │       │   ├── page.tsx                 # Danh sách Không gian học tập, hiển thị trạng thái không gian đang mở & nút Thoát
    │       │   └── [workspaceId]/page.tsx   # Chi tiết Workspace: Thư viện tài liệu (upload/duyệt/gắn/gỡ), Cuộc trò chuyện, Tiến độ Workspace
    │       ├── workspace/
    │       │   └── page.tsx     # Trung tâm học tập: Calendar, Study Goals, Bookmarks, Agent Memory & Multi-language & Eval, Trash, Backup/Restore
    │       └── chat/
    │           ├── page.tsx     # Trang chủ Moon: Các không gian học tập của bạn (tóm tắt tài liệu/phiên/tiến độ), khóa thao tác khi chưa vào không gian
    │           └── [chatId]/
    │               ├── layout.tsx          # Sidebar thống nhất + WorkspaceTopbar gọn (không còn dải tab ngang lặp lại)
    │               ├── page.tsx            # Trang Chat Multi-Agent
    │               ├── quiz/page.tsx       # Quiz (AI & Thủ công MCQ/TRUE_FALSE) + Flag xem lại + 1-click Tạo Flashcards từ câu sai + ExportMenu
    │               ├── flashcards/page.tsx # Flashcards 3D (AI & Thủ công) + CRUD thẻ inline + chế độ học (Tất cả/Đến hạn/Xáo trộn) + 4 nút SRS + ExportMenu (+ Anki)
    │               ├── learning-path/page.tsx # Roadmap (AI & Thủ công) + CRUD chặng inline + nhãn trạng thái + bài giảng stream + StepChatPanel + ExportMenu
    │               ├── adaptive/page.tsx   # Phòng học thích ứng: Adaptive Learning, Knowledge Graph SVG, Mock Exam bấm giờ, Interactive Exercises, AI Study Planner, Smart Notes
    │               └── progress/page.tsx   # Dashboard Thống kê 6 mục (Overview, Quiz Performance, Learning Activity, Learning Path Progress, Knowledge Mastery, Weakness Analysis)
    │
    ├── components/
    │   ├── Providers.tsx        # React Query (auto-invalidate sau mutation) + Toaster + đăng ký Service Worker PWA
    │   ├── brand/
    │   │   └── MoonLogo.tsx     # Component logo Moon bo góc + glow
    │   ├── chat/
    │   │   ├── ChatInput.tsx    # Ô nhập @mention + Voice STT (chỉ báo bật/tắt rõ ràng) + bật/tắt HITL (ShieldCheck)
    │   │   ├── ChatWindow.tsx   # Bộ chọn Document Scope + Nguồn ngoài + 5 AI Tutor Modes + màn hình chào Moon + nút Dừng stream
    │   │   ├── MessageBubble.tsx# KaTeX Markdown, Plan Card, Tool Pills, HITL Approval Card, Modal xem PDF trực tiếp + Tải xuống, Voice TTS, Bookmark, Eval Badge, Sources
    │   │   ├── MessageList.tsx
    │   │   ├── SessionList.tsx
    │   │   └── TypingIndicator.tsx
    │   ├── layout/
    │   │   ├── Sidebar.tsx          # Trạng thái không gian đang học (có nút Thoát) + danh sách phiên theo không gian / Các phiên gần đây khi đã thoát (menu 3 chấm) + Mobile Drawer
    │   │   ├── WorkspaceTopbar.tsx  # Breadcrumb gọn (Trang chủ › Không gian học tập › Cuộc trò chuyện) + đổi tên inline + GlobalSearch + NotificationBell + UserAvatarButton
    │   │   ├── UserAvatarButton.tsx # Nút avatar ở mọi trang → Modal thông tin tài khoản, đổi tên & thống kê học tập
    │   │   ├── GlobalUtilities.tsx  # Global Search Modal (`Ctrl+K`) & Notification Bell dropdown
    │   │   └── RightPanel.tsx       # Upload đa định dạng, theo dõi phân loại AI & tiến độ Celery
    │   └── study/
    │       ├── CollapsibleCard.tsx
    │       ├── CompletionCard.tsx
    │       ├── DocumentClassificationBadge.tsx # Hiển thị kết quả AI phân loại, chủ đề, gợi ý workspace & nút Duyệt / Từ chối / Thử lại
    │       ├── ExportMenu.tsx   # Xuất PDF / Word / Excel / CSV / Anki
    │       ├── KnowledgeGraphViewer.tsx        # Đồ thị kiến thức SVG tương tác tự mở rộng theo số lượng node (Zoom/Pan, Filter, Search, Prerequisites, Related, Details)
    │       ├── Markdown.tsx     # ReactMarkdown + remark-gfm + remark-math + rehype-katex + chuẩn hóa `\[...\]`/`\(...\)`
    │       └── StepChatPanel.tsx
    │
    ├── hooks/
    │   ├── useAuth.ts
    │   ├── useChat.ts           # SSE Multi-Agent, Document Scope, External Knowledge, Tutor Mode, HITL
    │   ├── useDocuments.ts
    │   ├── useProgress.ts       # `useStudyTimer`, QuizAttempt, Progress Dashboard
    │   ├── useStudy.ts          # Quiz (AI/Manual), Flashcards (AI/Manual/From-Mistakes/CRUD/4-level SRS), Learning Path (AI/Manual/Step CRUD), useReadyDocs theo Workspace
    │   ├── useStudyWorkspaces.ts# CRUD StudyWorkspaces, Workspace Document Library, Conversations, Workspace Progress
    │   ├── useWorkspace.ts      # Memory, Global Search, Notifications, Calendar, Goals, Bookmarks, Trash, Evaluations
    │   └── useAdaptive.ts       # Adaptive Recommendations, Knowledge Graph, Planner, Mock Exam, Exercises, Smart Notes
    │
    ├── store/
    │   ├── authStore.ts
    │   ├── chatStore.ts         # Lưu Conversation, Session, Message (kèm workspaceId, sources, toolSteps, artifacts, planSteps, pendingActions, evaluation)
    │   ├── workspaceStore.ts    # Lưu bền vững activeWorkspaceId (chỉ thoát khi người dùng chủ động bấm Thoát)
    │   ├── stepChatStore.ts
    │   └── streamStore.ts       # State streaming tách khỏi localStorage
    │
    ├── lib/
    │   ├── api.ts
    │   ├── auth.ts
    │   ├── exportFile.ts        # `downloadExportFile` & `fetchExportBlobUrl` (xem PDF inline có JWT)
    │   └── utils.ts
    │
    └── types/
        ├── auth.ts
        ├── chat.ts
        ├── document.ts
        ├── progress.ts
        └── study.ts
```
