# 📁 Cấu trúc thư mục — AI Study Assistant

> Tài liệu mô tả chi tiết cấu trúc toàn bộ project, vai trò từng file/folder và mối quan hệ giữa chúng.

---

## 🗂️ Tổng quan cây thư mục

```
AI study assistant/
├── .env                         # Biến môi trường (DB, Redis, LLM keys, JWT secret)
├── .env.example                 # Template cấu hình môi trường
├── .gitignore
├── docker-compose.yml           # Orchestrate: backend, frontend, postgres, redis, qdrant, celery
├── README.md                    # Tổng quan project
├── STRUCTURE.md                 # File này — mô tả cấu trúc thư mục
├── READING_ORDER.md             # Thứ tự đọc code theo luồng xử lý
├── LICENSE
│
├── backend/                     # Python FastAPI — API server & business logic
├── frontend/                    # Next.js 16 — React UI
├── docs/                        # Tài liệu bổ sung
├── infra/                       # Infrastructure config (Nginx, scripts)
└── uploads/                     # Thư mục lưu file PDF người dùng upload (root-level)
```

---

## 🐍 Backend (`backend/`)

```
backend/
├── Dockerfile
├── .dockerignore
├── alembic.ini                  # Cấu hình Alembic migration tool
├── requirements.txt             # Python dependencies
├── pyproject.toml               # Project metadata & tool config
│
├── alembic/
│   ├── env.py                   # Alembic environment: kết nối DB async, import models
│   └── versions/                # Thư mục chứa các file migration (hiện còn trống)
│
├── uploads/                     # Thư mục lưu file PDF (backend-level, dùng trong Docker)
│
└── app/
    ├── __init__.py
    ├── main.py                  # FastAPI app entrypoint: khởi tạo app, CORS, mount router
    ├── config.py                # Settings từ .env (Pydantic BaseSettings)
    ├── dependencies.py          # FastAPI dependencies: get_db(), get_current_user()
    │
    ├── core/                    # Utilities & infrastructure cốt lõi
    │   ├── database.py          # Async SQLAlchemy engine, SessionLocal, Base declarative
    │   ├── security.py          # JWT encode/decode, bcrypt hash/verify password
    │   ├── middleware.py        # Request logging, error handling middleware
    │   ├── exceptions.py        # Custom HTTP exceptions (AppException, 401, 403, 404...)
    │   ├── logging.py           # Logger setup
    │   └── pdf_extractor.py     # PyMuPDF: trích xuất text từ file PDF
    │
    ├── models/                  # SQLAlchemy ORM models (ánh xạ tới bảng PostgreSQL)
    │   ├── __init__.py          # Import tất cả models để Alembic nhận diện
    │   ├── user.py              # Model: User (id, email, hashed_password, created_at...)
    │   ├── document.py          # Model: Document (id, user_id, filename, status, chunks...)
    │   ├── study_content.py     # Model: ChatMessage, Quiz, Flashcard, Summary
    │   ├── learning_path.py     # Model: LearningPath, LearningStep
    │   └── progress.py          # Model: UserProgress (theo dõi tiến trình học)
    │
    ├── schemas/                 # Pydantic schemas — request/response validation & serialization
    │   ├── auth.py              # RegisterRequest, LoginRequest, TokenResponse, UserOut
    │   ├── document.py          # DocumentCreate, DocumentOut, DocumentStatus
    │   ├── study.py             # ChatRequest, ChatResponse, QuizOut, FlashcardOut, SummaryOut
    │   ├── learning_path.py     # LearningPathRequest, LearningPathOut, LearningStepOut
    │   └── progress.py          # ProgressOut, ProgressUpdate
    │
    ├── api/                     # API layer — routing
    │   ├── router.py            # APIRouter tổng hợp: mount tất cả v1 routers vào /api/v1
    │   └── v1/
    │       ├── __init__.py
    │       ├── auth.py          # POST /auth/register, /auth/login, /auth/refresh, /auth/logout
    │       ├── documents.py     # POST /documents/upload, GET /documents, DELETE /documents/{id}
    │       ├── study.py         # POST /study/chat, /study/quiz, /study/flashcards, /study/summary
    │       ├── learning_path.py # POST /learning-path/generate, GET /learning-path
    │       └── progress.py      # GET /progress, POST /progress/update
    │
    ├── services/                # Business logic layer
    │   ├── auth_service.py      # Đăng ký, đăng nhập, tạo/refresh JWT, logout
    │   ├── document_service.py  # Lưu PDF, trigger Celery task, list/delete documents
    │   ├── ai_service.py        # RAG pipeline: vector search + LLM generate
    │   ├── quiz_service.py      # Tạo quiz từ tài liệu qua LLM
    │   ├── flashcard_service.py # Tạo flashcard/mnemonic từ tài liệu qua LLM
    │   ├── summary_service.py   # Tóm tắt tài liệu qua LLM
    │   ├── learning_path_service.py # Tạo lộ trình học cá nhân hóa
    │   └── progress_service.py  # Cập nhật & truy vấn tiến trình học
    │
    ├── ai/                      # AI / LLM integration layer
    │   ├── base_provider.py     # Abstract BaseLLMProvider (interface chung cho mọi LLM)
    │   ├── ollama_provider.py   # Ollama local LLM (llama3, mistral, nomic-embed-text)
    │   ├── gemini_provider.py   # Google Gemini (langchain-google-genai)
    │   ├── openai_provider.py   # OpenAI GPT (langchain-openai)
    │   ├── embeddings.py        # Tạo vector embeddings từ text chunks
    │   ├── vector_store.py      # Qdrant wrapper: upsert, search similarity
    │   └── prompts/             # Prompt templates cho từng tính năng
    │       ├── quiz_prompt.py
    │       ├── flashcard_prompt.py
    │       ├── summary_prompt.py
    │       └── learning_path_prompt.py
    │
    ├── tasks/                   # Celery background tasks
    │   ├── celery_app.py        # Khởi tạo Celery app, kết nối Redis broker
    │   ├── document_tasks.py    # process_pdf_task: extract → chunk → embed → Qdrant
    │   └── email_tasks.py       # (stub) Task gửi email thông báo
    │
    └── tests/
        ├── conftest.py          # Test fixtures (test DB, TestClient, test user)
        ├── test_auth.py         # Tests cho auth endpoints
        ├── test_documents.py    # Tests cho document endpoints
        ├── test_quiz.py         # Tests cho quiz generation
        └── test_learning_path.py # Tests cho learning path
```

---

## ⚛️ Frontend (`frontend/`)

```
frontend/
├── Dockerfile
├── .dockerignore
├── .env.local                   # NEXT_PUBLIC_API_URL (trỏ tới backend)
├── next.config.ts               # Next.js config (rewrites, image domains...)
├── tsconfig.json                # TypeScript config
├── package.json                 # Dependencies: Next 16, React 19, Zustand 5, TanStack Query v5...
├── postcss.config.mjs           # PostCSS + TailwindCSS v4
├── eslint.config.mjs            # ESLint config
│
├── public/                      # Static assets (favicon, images)
│
└── src/
    ├── app/                     # Next.js App Router
    │   ├── layout.tsx           # Root layout: Google Inter font + <Providers>
    │   ├── page.tsx             # Root page: redirect tới /login hoặc /chat
    │   ├── globals.css          # Global CSS: Tailwind directives, CSS variables, animations
    │   │
    │   ├── (auth)/              # Auth route group — không có layout dashboard
    │   │   ├── layout.tsx       # Auth layout: centered card, gradient background
    │   │   ├── login/
    │   │   │   └── page.tsx     # Trang đăng nhập (React Hook Form + Zod validation)
    │   │   └── register/
    │   │       └── page.tsx     # Trang đăng ký
    │   │
    │   └── (dashboard)/         # Dashboard route group — có Sidebar + RightPanel
    │       ├── layout.tsx       # Dashboard layout: Auth Guard + 3-column grid
    │       ├── chat/
    │       │   ├── page.tsx     # Trang chat mặc định (redirect tới chatId mới)
    │       │   └── [chatId]/
    │       │       └── page.tsx # Trang chat theo session ID
    │       ├── quiz/
    │       │   └── page.tsx     # Trang Quiz Generator (chọn doc → generate → làm bài)
    │       ├── flashcards/
    │       │   └── page.tsx     # Trang Flashcard (3D flip, mnemonic, navigation)
    │       └── learning-path/
    │           └── page.tsx     # Trang Learning Path (nhập mục tiêu → AI tạo lộ trình)
    │
    ├── components/              # React components tái sử dụng
    │   ├── Providers.tsx        # QueryClientProvider + Toaster (react-hot-toast)
    │   ├── chat/                # Components cho Chat UI
    │   │   ├── ChatWindow.tsx   # Container chat: header + MessageList + ChatInput
    │   │   ├── MessageList.tsx  # Render danh sách tin nhắn với auto-scroll
    │   │   ├── MessageBubble.tsx # Hiển thị một tin nhắn (user/assistant, Markdown support)
    │   │   ├── ChatInput.tsx    # Ô nhập tin nhắn, attach document, gửi (Enter / Button)
    │   │   └── TypingIndicator.tsx # Hiệu ứng "AI đang trả lời..." (3 chấm nhảy)
    │   └── layout/              # Components bố cục dashboard
    │       ├── Sidebar.tsx      # Navigation trái: logo, menu (Chat/Quiz/Flashcard/Path), user info
    │       └── RightPanel.tsx   # Panel phải: upload PDF drag-drop, danh sách tài liệu, trạng thái
    │
    ├── hooks/                   # Custom React hooks (giao tiếp API qua React Query)
    │   ├── useAuth.ts           # useLogin(), useRegister(), useLogout(), useMe()
    │   ├── useChat.ts           # useSendMessage(), useChatHistory(), useCreateChat()
    │   └── useDocuments.ts      # useDocuments(), useUploadDocument(), useDeleteDocument()
    │
    ├── store/                   # Zustand global state stores
    │   ├── authStore.ts         # auth state: user, accessToken, setAuth(), clearAuth()
    │   ├── chatStore.ts         # chat state: messages, activeChatId, selectedDocs
    │   └── documentStore.ts     # document state: documents list, uploadStatus
    │
    ├── lib/                     # Utility libraries
    │   ├── api.ts               # Axios instance: baseURL, JWT header, auto-refresh interceptor
    │   ├── auth.ts              # Auth API calls: login(), register(), refresh(), logout()
    │   └── utils.ts             # cn() (clsx+tailwind-merge), formatDate(), formatFileSize()
    │
    └── types/                   # TypeScript type definitions
        ├── auth.ts              # User, LoginPayload, RegisterPayload, AuthTokens
        ├── chat.ts              # Message, ChatSession, ChatRequest
        └── document.ts          # Document, DocumentStatus, UploadResponse
```

---

## 🏗️ Infrastructure & Config

```
docker-compose.yml               # Services: backend, frontend, postgres, redis, qdrant, celery-worker
.env                             # Tất cả biến môi trường (xem .env.example)
.env.example                     # Template môi trường với mô tả từng biến
│
infra/
├── nginx/                       # Nginx reverse proxy config
└── scripts/                     # Utility scripts (setup, backup...)
│
docs/
├── SETUP.md                     # Hướng dẫn cài đặt & chạy (Docker + Local)
├── API.md                       # Tài liệu API endpoints
├── ARCHITECTURE.md              # Mô tả kiến trúc chi tiết
└── CONTRIBUTING.md              # Hướng dẫn đóng góp code
```

---

## 🔗 Mối quan hệ giữa các layer

```
[Frontend]                         [Backend]
                                   
useAuth.ts (hook)          ←→      api/v1/auth.py (router)
  → authStore.ts                     → auth_service.py
  → lib/auth.ts                          → core/security.py (JWT)
  → lib/api.ts (Axios)                   → models/user.py (DB)

useDocuments.ts (hook)     ←→      api/v1/documents.py (router)
  → documentStore.ts                 → document_service.py
  → RightPanel.tsx                       → tasks/document_tasks.py (Celery)
                                              → core/pdf_extractor.py
                                              → ai/embeddings.py
                                              → ai/vector_store.py (Qdrant)

useChat.ts (hook)          ←→      api/v1/study.py (router)
  → chatStore.ts                     → ai_service.py
  → ChatWindow.tsx                       → ai/vector_store.py (search)
  → MessageBubble.tsx                    → ai/base_provider.py
  → ChatInput.tsx                            → ollama_provider.py
                                              → gemini_provider.py
                                              → openai_provider.py
```

---

## ⚙️ Luồng dữ liệu tổng thể

```
[Browser]
    │
    ▼
[Next.js App Router]
  ├── (auth)/login  ──────────────────────────→  POST /api/v1/auth/login
  │                                                  auth_service.py → JWT → authStore
  │
  └── (dashboard)/
       ├── layout.tsx (Auth Guard: check authStore)
       │
       ├── [RightPanel] drag-drop PDF  ────────→  POST /api/v1/documents/upload
       │                                             document_service.py
       │                                               → Celery: process_pdf_task
       │                                                   → pdf_extractor → embeddings → Qdrant
       │
       ├── chat/[chatId]  ─────────────────────→  POST /api/v1/study/chat
       │     chatStore / useChat / ChatWindow        ai_service.py
       │     MessageList / MessageBubble              → Qdrant (context search)
       │     ChatInput / TypingIndicator              → BaseLLMProvider (generate)
       │
       ├── quiz/  ─────────────────────────────→  POST /api/v1/study/quiz
       │                                             quiz_service.py + quiz_prompt.py
       │
       ├── flashcards/  ───────────────────────→  POST /api/v1/study/flashcards
       │                                             flashcard_service.py + flashcard_prompt.py
       │
       └── learning-path/  ────────────────────→  POST /api/v1/learning-path/generate
                                                      learning_path_service.py
                                                      + learning_path_prompt.py
```

---

## 🔧 Nguyên tắc mở rộng

| Muốn thêm... | Làm ở đâu |
|---|---|
| **LLM Provider mới** | Tạo file mới trong `backend/app/ai/`, kế thừa `BaseLLMProvider` |
| **API Endpoint mới** | Thêm route trong `backend/app/api/v1/`, service trong `backend/app/services/` |
| **Trang Dashboard mới** | Thêm folder trong `frontend/src/app/(dashboard)/` |
| **Component mới** | Thêm trong `frontend/src/components/` |
| **Custom Hook mới** | Thêm trong `frontend/src/hooks/`, kết nối với Zustand store |
| **DB Model mới** | Thêm trong `backend/app/models/`, chạy `alembic revision --autogenerate` |
| **Prompt mới** | Thêm file trong `backend/app/ai/prompts/` |
| **Background Task mới** | Thêm trong `backend/app/tasks/` |
