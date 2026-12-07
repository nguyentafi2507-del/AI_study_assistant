# 📁 Cấu trúc thư mục — Moon (AI Study Assistant)

> Tài liệu mô tả chi tiết cấu trúc toàn bộ dự án và vai trò từng file/thư mục. Cập nhật chính xác 100% theo codebase hiện tại (**Workspace-centric + Authenticated AgentContext + LangGraph Multi-Agent + MAGiCore Self-Refine + Adaptive Learning Phase 1 & 2 + Moon UI/PWA**).

---

## 🗂️ Tổng quan cây thư mục gốc

```
AI_study_assistant/
├── .env                         # Biến môi trường local (DB, Redis, Qdrant, LLM API keys, JWT secret)
├── .env.example                 # Template cấu hình mẫu kèm giải thích từng biến
├── .gitignore                   # Quy tắc bỏ qua file (gồm `!frontend/src/lib/` để không ẩn lib frontend)
├── docker-compose.yml           # Khởi chạy toàn hệ thống: backend, celery_worker, frontend, postgres, redis, qdrant
├── AI_Study_Assistant_Architecture.md # Tài liệu thiết kế kiến trúc Workspace-centric & AgentContext
├── LICENSE                      # Giấy phép MIT
├── README.md                    # Tổng quan dự án, tính năng & hướng dẫn khởi động nhanh
├── ROADMAP.md                   # Lộ trình phát triển & tổng kết các Phase đã hoàn thành
├── STRUCTURE.md                 # Tài liệu này — bản đồ cấu trúc chi tiết toàn bộ dự án
├── WORKFLOW.md                  # Tài liệu mô tả chi tiết các luồng hoạt động End-to-End
│
├── backend/                     # Python FastAPI — REST API, LangGraph Multi-Agent, Hybrid RAG, Celery worker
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
│   └── versions/                # 10 Alembic migrations
│       ├── 6dfd40c94d57_init.py                               # Khởi tạo schema ban đầu
│       ├── a1c4e7b92d10_study_content_document_nullable.py    # Cho phép document_id = NULL (tổng hợp cả phiên)
│       ├── b7d2f3a81c45_learning_step_lesson.py               # Thêm objectives & lesson_content vào chặng roadmap
│       ├── c3e9a5d71f20_path_allow_external.py                # Thêm cờ allow_external cho lộ trình học
│       ├── d4f1b8c62e30_study_session_seconds.py              # Bổ sung duration_seconds & conversation_id cho StudySession
│       ├── e5a2c9d73b41_chunk_page_number.py                  # Lưu page_number cho từng DocumentChunk
│       ├── f6b3d0e84c52_workspace_agent_features.py           # Thêm user_memories, study_goals, bookmarks, agent_evaluations + soft-delete deleted_at
│       ├── g7c4e1f95d63_adaptive_study_phase2.py              # Thêm smart_notes, study_plan_items, knowledge_graphs
│       ├── h8d5f2a06e74_study_workspace_architecture.py       # Thêm study_workspaces, workspace_documents, conversations & backfill workspace_id
│       └── i9e6a3b17f85_document_classification.py            # Thêm checksum, approval_status, classification, relevance_score, detected_topics, explanation, suggested_workspace
│
├── tests/
│   ├── test_workspace_architecture.py                         # Pytest cô lập user/workspace, chia sẻ & gỡ tài liệu an toàn, AgentContext scopes
│   └── test_document_classification.py                        # Pytest phân loại tài liệu (RELEVANT/POSSIBLY_RELEVANT/IRRELEVANT), duyệt/từ chối/retry & chặn RAG chưa duyệt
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
    ├── models/                  # SQLAlchemy ORM Models
    │   ├── __init__.py          # Export toàn bộ 21 models cho Alembic
    │   ├── user.py              # User, RefreshToken
    │   ├── document.py          # Document (deleted_at, workspace_links), DocumentChunk (page_number)
    │   ├── study_content.py     # Quiz, QuizQuestion, FlashcardSet, Flashcard (Leitner 1–5), Summary (gắn workspace_id)
    │   ├── learning_path.py     # LearningPath (workspace_id, allow_external, deleted_at), LearningPathStep (objectives, lesson_content)
    │   ├── progress.py          # QuizAttempt, StudySession (gắn workspace_id)
    │   ├── workspace.py         # StudyWorkspace, WorkspaceDocument, Conversation, UserMemory, StudyGoal, Bookmark, AgentEvaluation
    │   └── adaptive.py          # SmartNote, StudyPlanItem, KnowledgeGraphSnapshot
    │
    ├── schemas/                 # Pydantic v2 Schemas
    │   ├── auth.py
    │   ├── document.py
    │   ├── study.py
    │   ├── learning_path.py
    │   ├── progress.py
    │   └── workspace.py         # StudyWorkspaceCreate/Update/Out, WorkspaceConversation, WorkspaceProgress
    │
    ├── api/
    │   ├── router.py            # Đăng ký 9 router v1 dưới `/api/v1`
    │   └── v1/
    │       ├── auth.py          # /auth/* (kèm PUT /auth/me, GET /auth/me/summary)
    │       ├── workspaces.py    # /workspaces/* (CRUD StudyWorkspace, Document Library upload/attach/unlink, Conversations, Progress, Chat)
    │       ├── documents.py     # /documents/* (hỗ trợ workspace_id & soft-delete vào Thùng rác)
    │       ├── study.py         # /study/chat, /chat/stream, /agent/stream (workspace_id, document_scope, allow_external, tutor_mode, HITL), /quiz, /flashcards, /summary
    │       ├── learning_path.py # /learning-path/* (generate, step lesson stream, step chat, quiz/flashcards từ chặng)
    │       ├── progress.py      # /progress/dashboard, /quiz-attempt, /study-session
    │       ├── export.py        # /export/{quiz|flashcards|learning-path|summary}/{id}, /export/generated/{file_id}?inline=true|false
    │       ├── workspace.py     # /workspace/{memory|search|trash|notifications|calendar|goals|bookmarks|evaluations|backup|restore}
    │       └── adaptive.py      # /adaptive/{recommendations|knowledge-graph|planner|mock-exam|exercises|notes}
    │
    ├── services/
    │   ├── auth_service.py
    │   ├── workspace_service.py   # CRUD StudyWorkspace, WorkspaceDocument (attach/unlink an toàn), resolve_authorized_document_ids (chỉ tài liệu APPROVED), Workspace Progress
    │   ├── document_classifier.py # AI Document Classification hiệu chuẩn 3 tín hiệu (Lexical + Embedding Cosine + LLM Rubric)
    │   ├── document_service.py    # Upload (SHA-256 chống trùng), duyệt/từ chối/retry phân loại, Celery dispatch 2 giai đoạn, soft-delete
    │   ├── session_utils.py     # Kiểm tra tài liệu thuộc phiên, parse JSON từ LLM
    │   ├── ai_service.py        # Điều phối Hybrid RAG (Vector + BM25 RRF + Rerank) & streaming
    │   ├── quiz_service.py      # Sinh/chuẩn hóa/quản lý Quiz (hỗ trợ soft-delete)
    │   ├── flashcard_service.py # Sinh Flashcards + Leitner SRS 5 hộp (hỗ trợ soft-delete)
    │   ├── summary_service.py   # Tóm tắt 5 phong cách (brief, detailed, bullet_points, executive, mindmap)
    │   ├── mindmap_utils.py     # Chuẩn hóa dàn ý sang Mermaid mindmap
    │   ├── learning_path_service.py # Lộ trình 3 chế độ nguồn kiến thức, bài giảng stream, hỏi đáp chặng
    │   ├── progress_service.py  # Thống kê 6 phân khu P0/P1: Overview, Quiz Performance, Learning Activity, Learning Path Progress, Knowledge Mastery, Weakness Analysis
    │   ├── export_service.py    # Xuất PDF (fitz.Story), Word (python-docx), Excel (openpyxl), CSV, Anki (.apkg) + lưu file Agent sinh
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
    │   ├── retrieval.py         # BM25 tiếng Việt + Reciprocal Rank Fusion (RRF) + Multi-signal Reranker
    │   ├── stream_utils.py      # `ThinkStripper` lọc `<think>...</think>` khi stream
    │   ├── agent/               # LangGraph Multi-Agent System
    │   │   ├── __init__.py
    │   │   ├── context.py       # Authenticated AgentContext & build_agent_context (xác thực quyền workspace/conversation/document_scope)
    │   │   ├── graph.py         # 5 tác tử: Planner → Solver (5 Tutor Modes + allow_external policy + HITL) → MAGiCore Reviewer → Self-Refine → Evaluator
    │   │   └── tools.py         # 10 tools khóa chặt theo `ctx.authorized_document_ids` (kèm `create_custom_document_file`, `save_user_memory`)
    │   └── prompts/             # Prompt templates tiếng Việt
    │       ├── quiz_prompt.py
    │       ├── flashcard_prompt.py
    │       └── summary_prompt.py
    │
    └── tasks/
        ├── celery_app.py
        └── document_tasks.py    # Pipeline nền: Extract/OCR → Chunking (kèm page_number) → Embeddings → Qdrant & DB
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
    │       │   ├── page.tsx                 # Danh sách Không gian học tập (Study Workspaces) theo môn học/mục tiêu
    │       │   └── [workspaceId]/page.tsx   # Chi tiết Workspace: Thư viện tài liệu (upload/gắn/gỡ), Cuộc trò chuyện, Tiến độ Workspace
    │       ├── workspace/
    │       │   └── page.tsx     # Trung tâm học tập: Calendar, Study Goals, Bookmarks, Agent Memory & Multi-language & Eval, Trash, Backup/Restore
    │       └── chat/
    │           ├── page.tsx     # Trang chủ Moon: tìm kiếm, Hero chào mừng, ô chat Agent nhanh, 4 thẻ tính năng, danh sách cuộc trò chuyện
    │           └── [chatId]/
    │               ├── layout.tsx          # Sidebar thống nhất + WorkspaceTopbar
    │               ├── page.tsx            # Trang Chat Multi-Agent
    │               ├── quiz/page.tsx       # Quiz + chấm điểm + CompletionCard + ExportMenu
    │               ├── flashcards/page.tsx # Flashcards 3D + Leitner 5 hộp + CompletionCard + ExportMenu (+ Anki)
    │               ├── learning-path/page.tsx # Roadmap theo chặng + bài giảng stream + StepChatPanel + ExportMenu
    │               ├── adaptive/page.tsx   # Phòng học thích ứng: Adaptive Learning, Knowledge Graph SVG, Mock Exam bấm giờ, Interactive Exercises, AI Study Planner, Smart Notes
    │               └── progress/page.tsx   # Dashboard Thống kê 6 mục (P0: Overview, Quiz Performance, Learning Activity, Learning Path Progress; P1: Knowledge Mastery, Weakness Analysis)
    │
    ├── components/
    │   ├── Providers.tsx        # React Query + Toaster + đăng ký Service Worker PWA
    │   ├── brand/
    │   │   └── MoonLogo.tsx     # Component logo Moon bo góc + glow
    │   ├── chat/
    │   │   ├── ChatInput.tsx    # Ô nhập @mention + Voice STT (Micro) + bật/tắt HITL (ShieldCheck)
    │   │   ├── ChatWindow.tsx   # Bộ chọn Document Scope + Nguồn ngoài + 5 AI Tutor Modes + màn hình chào Moon + nút Dừng stream
    │   │   ├── MessageBubble.tsx# KaTeX Markdown, Plan Card, Tool Pills, HITL Approval Card, Modal xem PDF trực tiếp + Tải xuống, Voice TTS, Bookmark, Eval Badge, Sources
    │   │   ├── MessageList.tsx
    │   │   ├── SessionList.tsx
    │   │   └── TypingIndicator.tsx
    │   ├── layout/
    │   │   ├── Sidebar.tsx          # 1 bố cục cố định + thẻ "Không gian đang học" + nút Đổi nhanh + Mobile Drawer responsive
    │   │   ├── WorkspaceTopbar.tsx  # Breadcrumb (Trang chủ › Không gian học tập › Cuộc trò chuyện) + đổi tên inline + tab nhanh + GlobalSearch + NotificationBell + UserAvatarButton
    │   │   ├── UserAvatarButton.tsx # Nút avatar có thể nhấn ở mọi trang → Modal thông tin tài khoản, đổi tên & thống kê học tập
    │   │   ├── GlobalUtilities.tsx  # Global Search Modal (`Ctrl+K`) & Notification Bell dropdown
    │   │   └── RightPanel.tsx       # Upload đa định dạng & theo dõi tiến độ Celery
    │   └── study/
    │       ├── CollapsibleCard.tsx
    │       ├── CompletionCard.tsx
    │       ├── DocumentClassificationBadge.tsx # Hiển thị kết quả AI phân loại, chủ đề, gợi ý workspace & nút Duyệt / Từ chối / Thử lại
    │       ├── ExportMenu.tsx   # Xuất PDF / Word / Excel / CSV / Anki
    │       ├── KnowledgeGraphViewer.tsx        # Đồ thị kiến thức SVG tương tác (Zoom/Pan, Filter, Search, Prerequisites, Related, Details, Recommendation)
    │       ├── Markdown.tsx     # ReactMarkdown + remark-gfm + remark-math + rehype-katex + chuẩn hóa `\[...\]`/`\(...\)`
    │       └── StepChatPanel.tsx
    │
    ├── hooks/
    │   ├── useAuth.ts
    │   ├── useChat.ts           # SSE Multi-Agent, Document Scope, External Knowledge, Tutor Mode, HITL, auto-invalidate React Query
    │   ├── useDocuments.ts
    │   ├── useProgress.ts       # `useStudyTimer`, QuizAttempt, Progress Dashboard
    │   ├── useStudy.ts          # Quiz, Flashcards, Learning Path
    │   ├── useStudyWorkspaces.ts# CRUD StudyWorkspaces, Workspace Document Library (upload/attach/unlink), Conversations, Workspace Progress
    │   ├── useWorkspace.ts      # Memory, Global Search, Notifications, Calendar, Goals, Bookmarks, Trash, Evaluations
    │   └── useAdaptive.ts       # Adaptive Recommendations, Knowledge Graph, Planner, Mock Exam, Exercises, Smart Notes
    │
    ├── store/
    │   ├── authStore.ts
    │   ├── chatStore.ts         # Lưu Conversation, Session, Message (kèm sources, toolSteps, artifacts, planSteps, pendingActions, evaluation)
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
