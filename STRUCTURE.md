# 📁 Cấu trúc thư mục — AI Study Assistant

> Tài liệu mô tả chi tiết cấu trúc toàn bộ dự án, vai trò từng file/thư mục và các thành phần cốt lõi. Cập nhật chính xác 100% theo codebase hiện tại (**MVP 2.0 + LangGraph AI Study Agent**).

---

## 🗂️ Tổng quan cây thư mục gốc

```
AI_study_assistant/
├── .env                         # Biến môi trường local (DB, Redis, Qdrant, LLM API keys, JWT secret)
├── .env.example                 # Template cấu hình mẫu kèm giải thích từng biến
├── .gitignore                   # Quy tắc bỏ qua file (Python, Node, Docker, Uploads, Cache, OS)
├── docker-compose.yml           # Khởi chạy toàn bộ hệ thống: backend, frontend, postgres, redis, qdrant, celery
├── LICENSE                      # Giấy phép mã nguồn mở (MIT License)
├── README.md                    # Tài liệu tổng quan dự án, tính năng, kiến trúc & hướng dẫn triển khai
├── ROADMAP.md                   # Kế hoạch phát triển các mốc MVP (1.0, 1.1, 2.0, 3.0, 4.0)
├── STRUCTURE.md                 # Tài liệu này — bản đồ cấu trúc chi tiết toàn bộ dự án
├── WORKFLOW.md                  # Tài liệu mô tả chi tiết luồng hoạt động End-to-End của toàn hệ thống
│
├── backend/                     # Python FastAPI — REST API, LangGraph AI Agent, RAG pipeline, Celery worker
├── frontend/                    # Next.js 16 (React 19) — Giao diện web dashboard học tập
├── docs/                        # Tài liệu kỹ thuật chi tiết (Setup, API, Contributing)
├── infra/                       # Cấu hình hạ tầng (Nginx reverse proxy)
└── uploads/                     # Thư mục lưu trữ file tài liệu upload ở cấp dự án (chứa .gitkeep)
```

---

## 🐍 Backend (`backend/`)

Backend được xây dựng trên **FastAPI**, theo kiến trúc phân tầng (**Router → Service → AI/LangGraph Agent → Model/DB**), kết hợp xử lý tài liệu nền bất đồng bộ bằng **Celery + Redis**, tìm kiếm ngữ nghĩa qua **Qdrant Vector Database**, và điều phối hành động đa bước bằng **LangGraph AI Study Agent**.

Mọi dữ liệu học tập (Tài liệu, Quiz, Flashcards, Tóm tắt, Lộ trình học, Thống kê tiến độ) đều được cô lập theo `user_id` và `conversation_id`.

```
backend/
├── Dockerfile                   # Docker image cho FastAPI & Celery (cài sẵn Tesseract OCR vie/eng + fonts-dejavu-core)
├── .dockerignore                # Danh sách file/thư mục loại trừ khi build Docker image
├── entrypoint.sh                # Script khởi chạy container: tự động chạy Alembic migration nếu RUN_MIGRATIONS=true
├── alembic.ini                  # Cấu hình database migration với Alembic
├── requirements.txt             # Thư viện Python (FastAPI, SQLAlchemy, LangGraph, Qdrant, PyMuPDF, python-docx, openpyxl, genanki...)
├── pyproject.toml               # Cấu hình công cụ & metadata dự án Python
│
├── alembic/
│   ├── env.py                   # Môi trường chạy Alembic: nạp SQLAlchemy models & kết nối async
│   ├── script.py.mako           # Template sinh file migration tự động
│   └── versions/                # Lịch sử các bản ghi migration PostgreSQL (6 revisions)
│       ├── 6dfd40c94d57_init.py                               # Khởi tạo toàn bộ bảng ban đầu
│       ├── a1c4e7b92d10_study_content_document_nullable.py    # Cho phép document_id nhận NULL (tạo từ toàn bộ phiên)
│       ├── b7d2f3a81c45_learning_step_lesson.py               # Thêm objectives & bài giảng lesson_content cho chặng học
│       ├── c3e9a5d71f20_path_allow_external.py                # Thêm cờ allow_external cho phép mở rộng kiến thức ngoài
│       ├── d4f1b8c62e30_study_session_seconds.py              # Bổ sung duration_seconds & conversation_id cho StudySession
│       └── e5a2c9d73b41_chunk_page_number.py                  # Lưu số trang (page_number) cho từng DocumentChunk để trích dẫn
│
├── uploads/
│   └── .gitkeep                 # Thư mục mount lưu trữ file upload trong container backend
│
└── app/
    ├── __init__.py
    ├── main.py                  # Entry point FastAPI: lifespan, CORS, middleware, routes & endpoint /health (DB, Redis, Qdrant)
    ├── config.py                # Quản lý cấu hình từ .env qua Pydantic Settings
    ├── dependencies.py          # Dependency Injection (get_db, get_current_user, get_current_active_user)
    │
    ├── core/                    # Hạ tầng nền tảng & tiện ích cốt lõi
    │   ├── __init__.py
    │   ├── database.py          # Async SQLAlchemy Engine, async_sessionmaker, Base Declarative
    │   ├── security.py          # Bảo mật: hash mật khẩu (bcrypt), tạo/xác thực JWT Access & Refresh Token
    │   ├── middleware.py        # RequestLoggingMiddleware & RateLimitMiddleware (120 req/phút)
    │   ├── exceptions.py        # Custom Exceptions & đăng ký global exception handlers
    │   ├── logging.py           # Cấu hình định dạng log chuẩn toàn ứng dụng
    │   ├── sse.py               # Tiện ích định dạng sự kiện Server-Sent Events (SSE)
    │   ├── document_extractor.py# Bộ trích xuất đa định dạng: PDF (PyMuPDF + OCR Tesseract), ảnh scan, DOCX, TXT/MD, EPUB
    │   └── pdf_extractor.py     # Tiện ích trích xuất văn bản & đếm trang PDF chuyên biệt
    │
    ├── models/                  # SQLAlchemy ORM Models (ánh xạ bảng PostgreSQL)
    │   ├── __init__.py          # Export toàn bộ models cho Alembic & Base.metadata
    │   ├── user.py              # User, RefreshToken
    │   ├── document.py          # Document (metadata, conversation_id, status) & DocumentChunk (content, page_number, tokens)
    │   ├── study_content.py     # Quiz, QuizQuestion, FlashcardSet, Flashcard (Leitner box 1-5), Summary
    │   ├── learning_path.py     # LearningPath (allow_external, goal) & LearningPathStep (objectives, lesson_content)
    │   └── progress.py          # QuizAttempt (điểm, thời gian, đáp án) & StudySession (loại hoạt động, thời lượng)
    │
    ├── schemas/                 # Pydantic v2 Schemas (Validation Request/Response)
    │   ├── __init__.py
    │   ├── auth.py              # Register, Login, TokenRefresh, UserProfile
    │   ├── document.py          # Upload response, danh sách tài liệu, trạng thái xử lý
    │   ├── study.py             # Quiz, Flashcard review (SRS), Summary
    │   ├── learning_path.py     # Tạo lộ trình, StepChatRequest/Response, cập nhật chặng
    │   └── progress.py          # QuizAttemptCreate, StudySessionCreate, DashboardOut, LeitnerBox, DueCard
    │
    ├── api/                     # Lớp Controller tiếp nhận HTTP Request
    │   ├── __init__.py
    │   ├── router.py            # Gom toàn bộ 6 router v1 dưới tiền tố `/api/v1`
    │   └── v1/
    │       ├── __init__.py
    │       ├── auth.py          # /auth/register, /login, /refresh, /me
    │       ├── documents.py     # /documents/upload, /, /{id}, /{id}/status, /conversation/{id}
    │       ├── study.py         # /study/chat, /chat/stream, /agent/stream, /quiz, /flashcards, /summary
    │       ├── learning_path.py # /learning-path/generate, /steps/{id}/lesson (stream), /steps/{id}/chat, /quiz, /flashcards
    │       ├── progress.py      # /progress/dashboard, /progress/quiz-attempt, /progress/study-session
    │       └── export.py        # /export/{quiz|flashcards|learning-path|summary}/{id}?format=pdf|docx|xlsx|csv|apkg
    │
    ├── services/                # Tầng Business Logic xử lý nghiệp vụ
    │   ├── __init__.py
    │   ├── auth_service.py      # Xác thực, cấp phát & xoay vòng Refresh Token
    │   ├── document_service.py  # Lưu file upload, đẩy task Celery, xóa tài liệu & vector Qdrant
    │   ├── session_utils.py     # Kiểm tra tài liệu thuộc phiên, parse JSON an toàn từ LLM
    │   ├── ai_service.py        # Bộ điều phối RAG: retrieve_with_sources (có số trang), generate & stream with context
    │   ├── quiz_service.py      # Sinh quiz AI (1 doc hoặc cả phiên), chuẩn hóa câu hỏi, lưu & quản lý quiz
    │   ├── flashcard_service.py # Sinh flashcard + mnemonic hint, cập nhật hộp Leitner 1–5 (SRS)
    │   ├── summary_service.py   # Tóm tắt đa phong cách: brief, detailed, bullet_points, executive, mindmap
    │   ├── mindmap_utils.py     # Chuyển dàn ý LLM thành cú pháp Mermaid.js mindmap hợp lệ
    │   ├── learning_path_service.py # Sinh lộ trình, bài giảng chặng (có streaming), hỏi đáp chặng, tạo quiz/thẻ từ chặng
    │   ├── progress_service.py  # Ghi nhận phiên học/quiz attempt, tính Streak, biểu đồ học, phân bố hộp Leitner, thẻ đến hạn
    │   ├── export_service.py    # Xuất file UTF-8: PDF (fitz.Story), Word (python-docx), Excel (openpyxl), CSV, Anki (.apkg)
    │   └── stream_utils.py      # Hỗ trợ luồng streaming phản hồi cho tầng service
    │
    ├── ai/                      # Tầng Trí tuệ Nhân tạo, LangGraph Agent & Vector Store
    │   ├── __init__.py
    │   ├── base_provider.py     # Abstract Class BaseLLMProvider (generate, stream, embed, generate_structured)
    │   ├── factory.py           # `build_provider` (LLM thường) & `build_chat_model` (LangChain BaseChatModel cho Agent)
    │   ├── ollama_provider.py   # Provider cho Local LLM (Ollama SDK)
    │   ├── gemini_provider.py   # Provider cho Google Gemini (langchain-google-genai)
    │   ├── openai_provider.py   # Provider cho OpenAI GPT (AsyncOpenAI SDK)
    │   ├── embeddings.py        # Dịch vụ sinh vector embeddings (độc lập với LLM_PROVIDER)
    │   ├── vector_store.py      # Qdrant client wrapper: tạo collection, upsert vector kèm page_number, search k-NN
    │   ├── stream_utils.py      # `ThinkStripper`: lọc khối `<think>...</think>` thời gian thực khi stream
    │   ├── agent/               # LangGraph AI Study Agent (ReAct / Tool-Calling StateGraph)
    │   │   ├── __init__.py
    │   │   ├── graph.py         # StateGraph (START → agent ⇄ ToolNode → END), chạy đồng bộ & stream SSE (`astream_events`)
    │   │   └── tools.py         # 8 tools khóa theo AgentContext: list_documents, search_documents, create_quiz, create_flashcards, summarize_documents, create_learning_path, get_learning_progress, export_study_file
    │   └── prompts/             # Prompt templates chuyên biệt bằng tiếng Việt
    │       ├── __init__.py
    │       ├── quiz_prompt.py
    │       ├── flashcard_prompt.py
    │       └── summary_prompt.py
    │
    └── tasks/                   # Tác vụ xử lý nền bất đồng bộ (Celery Worker)
        ├── __init__.py
        ├── celery_app.py        # Khởi tạo Celery application kết nối Redis Broker & Backend
        └── document_tasks.py    # `process_document_task`: Trích xuất/OCR → Chunking kèm số trang → Embeddings → Qdrant & DB
```

---

## ⚛️ Frontend (`frontend/`)

Frontend xây dựng với **Next.js 16 (App Router)**, **React 19**, **TypeScript**, **TailwindCSS v4**, quản lý client state với **Zustand** (tách biệt `chatStore` persist và `streamStore` thời gian thực) và đồng bộ dữ liệu server bằng **TanStack React Query v5**.

Kiến trúc quản lý hội thoại 2 tầng:
- **Conversation (`chatId`)**: Không gian học tập chính — chia sẻ tài liệu chung, Quiz, Flashcards, Roadmap và Dashboard tiến độ.
- **Session (`sessionId`)**: Các luồng chat con bên trong một Conversation để tách biệt chủ đề thảo luận.

```
frontend/
├── Dockerfile                   # Docker image cho Frontend (Node alpine)
├── .dockerignore                # Loại trừ file khi build Docker
├── .env.local                   # Cấu hình NEXT_PUBLIC_API_URL
├── .gitignore                   # Bỏ qua .next, node_modules...
├── package.json                 # Dependencies (Next 16, React 19, Tailwind v4, Zustand, React Query, Lucide...)
├── package-lock.json            # Lockfile cố định phiên bản npm
├── next.config.ts               # Cấu hình Next.js
├── next-env.d.ts                # TypeScript declaration tự sinh của Next.js
├── tsconfig.json                # Cấu hình TypeScript (Strict Mode, alias @/*)
├── postcss.config.mjs           # PostCSS plugin cho TailwindCSS v4
├── eslint.config.mjs            # ESLint Flat Config
│
└── src/
    ├── app/                     # Next.js App Router theo Route Groups
    │   ├── favicon.ico
    │   ├── globals.css          # CSS variables, dark theme, animation, typography cho prose-chat
    │   ├── layout.tsx           # Root layout: font Inter, bọc Providers
    │   ├── page.tsx             # Điều hướng gốc: redirect tới /login hoặc /chat
    │   │
    │   ├── (auth)/              # Nhóm trang xác thực (không có Sidebar)
    │   │   ├── layout.tsx       # Khung căn giữa với nền gradient
    │   │   ├── login/page.tsx   # Trang Đăng nhập
    │   │   └── register/page.tsx# Trang Đăng ký tài khoản
    │   │
    │   └── (dashboard)/         # Nhóm trang chức năng chính (có Auth Guard)
    │       ├── layout.tsx       # Auth Guard kiểm tra JWT
    │       └── chat/
    │           ├── page.tsx     # Danh sách các cuộc trò chuyện: tạo mới, xóa cuộc trò chuyện
    │           └── [chatId]/
    │               ├── layout.tsx          # Layout cuộc trò chuyện: nạp Sidebar & kiểm tra tồn tại chatId
    │               ├── page.tsx            # Trang Chat AI Agent chính (SessionList + ChatWindow + RightPanel)
    │               ├── quiz/page.tsx       # Tạo & làm trắc nghiệm, chấm điểm, CompletionCard, ExportMenu (PDF/Word/Excel/CSV)
    │               ├── flashcards/page.tsx # Ôn tập thẻ nhớ 3D flip, Leitner SRS 5 hộp, CompletionCard, ExportMenu (+ Anki)
    │               ├── learning-path/page.tsx # Lộ trình học theo chặng, bài giảng Markdown streaming, StepChatPanel, ExportMenu
    │               └── progress/page.tsx   # Dashboard thống kê: Streak, biểu đồ phút học, hộp Leitner, thẻ đến hạn ôn, lịch sử
    │
    ├── components/              # UI Components tái sử dụng
    │   ├── Providers.tsx        # QueryClientProvider + Toaster (react-hot-toast)
    │   ├── chat/
    │   │   ├── ChatInput.tsx    # Ô nhập tin nhắn, hỗ trợ @mention tài liệu & phím tắt gửi
    │   │   ├── ChatWindow.tsx   # Khung chat chính: Header, đổi tên, nút Dừng stream, MessageList, ChatInput, RightPanel
    │   │   ├── MessageBubble.tsx# Render Markdown, Tool Pills thời gian thực, Artifact Cards (mở trang / tải file), Sources trích dẫn trang
    │   │   ├── MessageList.tsx  # Danh sách tin nhắn auto-scroll thông minh
    │   │   ├── SessionList.tsx  # Danh sách các phiên chat con trong cuộc trò chuyện
    │   │   └── TypingIndicator.tsx # Hiệu ứng đang suy nghĩ
    │   ├── layout/
    │   │   ├── Sidebar.tsx      # Menu trái: chuyển công cụ (Chat, Quiz, Flashcards, Roadmap, Tiến độ), chọn phiên, user info
    │   │   └── RightPanel.tsx   # Cột phải: kéo thả upload đa định dạng (PDF/DOCX/TXT/EPUB/ảnh), theo dõi tiến độ Celery
    │   └── study/
    │       ├── CollapsibleCard.tsx # Thẻ đóng/mở cho danh sách Quiz, Flashcards, Roadmap
    │       ├── CompletionCard.tsx  # Màn hình tổng kết điểm, xếp hạng sao & gợi ý bước ôn tiếp theo
    │       ├── ExportMenu.tsx      # Dropdown nút Xuất file dùng chung (PDF, Word, Excel, CSV, Anki)
    │       ├── Markdown.tsx        # Bộ render Markdown tùy biến cho bài giảng
    │       └── StepChatPanel.tsx   # Panel hỏi đáp AI chuyên sâu ngay trong từng chặng lộ trình
    │
    ├── hooks/                   # Custom React Hooks (React Query + Streaming)
    │   ├── useAuth.ts           # Đăng nhập, đăng ký, đăng xuất, thông tin user
    │   ├── useChat.ts           # Kết nối SSE LangGraph Agent, hiệu ứng gõ chữ, AbortController, auto-invalidate cache
    │   ├── useDocuments.ts      # Quản lý tài liệu, polling trạng thái Celery, upload & xóa
    │   ├── useProgress.ts       # `useStudyTimer` tự đo thời gian học, gửi QuizAttempt, lấy Dashboard tiến độ
    │   └── useStudy.ts          # Hooks cho Quiz, Flashcards, Learning Path, sinh bài giảng chặng & hỏi đáp chặng
    │
    ├── store/                   # Global State với Zustand
    │   ├── authStore.ts         # Trạng thái đăng nhập & thông tin User
    │   ├── chatStore.ts         # Lưu Conversation, Session, Message (kèm sources, toolSteps, artifacts) vào LocalStorage
    │   ├── stepChatStore.ts     # Lưu lịch sử hỏi đáp AI theo từng chặng lộ trình
    │   └── streamStore.ts       # State tách riêng cho câu trả lời đang stream (tránh ghi LocalStorage liên tục)
    │
    ├── lib/                     # Thư viện tiện ích
    │   ├── api.ts               # Axios instance gắn Bearer Token & interceptor tự refresh JWT
    │   ├── auth.ts              # Quản lý token trong LocalStorage
    │   ├── exportFile.ts        # Tải file nhị phân có JWT & parse tên file UTF-8 từ Content-Disposition
    │   └── utils.ts             # `cn`, định dạng ngày giờ, rút gọn chuỗi
    │
    └── types/                   # TypeScript Interfaces
        ├── auth.ts
        ├── chat.ts
        ├── document.ts
        ├── progress.ts
        └── study.ts
```

---

## 🏛️ Tài liệu (`docs/`) & Hạ tầng (`infra/`)

```
docs/
├── SETUP.md                     # Hướng dẫn cài đặt chi tiết (Docker & Local cho Ollama / Gemini / OpenAI)
├── API.md                       # Đặc tả REST API endpoints
└── CONTRIBUTING.md              # Quy tắc đóng góp mã nguồn, branching & commit convention

infra/
└── nginx/
    └── nginx.conf               # Cấu hình Nginx reverse proxy điều phối traffic tới Frontend & Backend
```

---

## 🧭 Hướng dẫn mở rộng nhanh

| Muốn làm gì? | Vị trí cần can thiệp |
|---|---|
| **Thêm Tool mới cho LangGraph Agent** | 1. Định nghĩa `@tool` async mới trong `backend/app/ai/agent/tools.py` và thêm nhãn tiếng Việt vào `TOOL_LABELS`.<br>2. Cập nhật hướng dẫn sử dụng tool trong `AGENT_SYSTEM_PROMPT` tại `backend/app/ai/agent/graph.py`. |
| **Thêm LLM Provider mới** | 1. Tạo provider kế thừa `BaseLLMProvider` trong `backend/app/ai/`.<br>2. Đăng ký vào cả `build_provider` và `build_chat_model` tại `backend/app/ai/factory.py`.<br>3. Thêm biến cấu hình trong `backend/app/config.py` và `.env.example`. |
| **Thêm định dạng xuất file mới** | 1. Viết hàm xuất trong `backend/app/services/export_service.py`.<br>2. Mở rộng `Literal[...]` trong `backend/app/api/v1/export.py` và `FORMAT_META` trong `frontend/src/components/study/ExportMenu.tsx`. |
| **Thêm bảng / Model Database mới** | 1. Tạo model trong `backend/app/models/` và export tại `backend/app/models/__init__.py`.<br>2. Chạy `alembic revision --autogenerate -m "..."` rồi `alembic upgrade head`. |
