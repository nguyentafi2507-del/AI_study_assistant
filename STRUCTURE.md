# 📁 Cấu trúc thư mục — AI Study Assistant

> Tài liệu mô tả chi tiết cấu trúc toàn bộ dự án, vai trò từng file/thư mục và luồng tương tác giữa các thành phần. Cập nhật chính xác theo codebase hiện tại.

---

## 🗂️ Tổng quan cây thư mục gốc

```
AI_study_assistant/
├── .env                         # Biến môi trường local (DB, Redis, LLM API keys, JWT secret)
├── .env.example                 # Template cấu hình mẫu kèm giải thích từng biến
├── .gitignore                   # Quy tắc bỏ qua file (Python, Node, Docker, Uploads, Cache, OS)
├── docker-compose.yml           # Khởi chạy toàn bộ hệ thống: backend, frontend, postgres, redis, qdrant, celery
├── README.md                    # Tài liệu tổng quan dự án, badges, tính năng, hướng dẫn nhanh
├── ROADMAP.md                   # Kế hoạch phát triển, các mốc MVP (MVP 1, 2, 3) và timeline
├── STRUCTURE.md                 # Tài liệu này — bản đồ kiến trúc chi tiết của dự án
├── LICENSE                      # Giấy phép mã nguồn mở (MIT License)
├── link swagger ui              # File ghi chú nhanh địa chỉ UI: Frontend, API docs, Qdrant dashboard
│
├── backend/                     # Python FastAPI — REST API server, RAG pipeline, Celery worker
├── frontend/                    # Next.js 16 (React 19) — Giao diện dashboard học tập
├── docs/                        # Tài liệu kỹ thuật chi tiết (Setup, API, Architecture, Contributing)
├── infra/                       # Cấu hình hạ tầng (Nginx reverse proxy, shell scripts khởi tạo)
└── uploads/                     # Thư mục lưu file PDF upload ở cấp dự án (chứa .gitkeep)
```

---

## 🐍 Backend (`backend/`)

Toàn bộ backend được xây dựng trên **FastAPI**, sử dụng kiến trúc phân tầng (Controller/Router → Service → Model/Repository) kết hợp tác vụ xử lý nền với **Celery + Redis** và tìm kiếm vector qua **Qdrant**.

```
backend/
├── Dockerfile                   # Docker build file cho backend API & Celery worker
├── .dockerignore                # Các file bỏ qua khi đóng gói Docker image
├── alembic.ini                  # File cấu hình migration database với Alembic
├── requirements.txt             # Danh sách thư viện Python (FastAPI, SQLAlchemy, LangChain, Qdrant...)
├── pyproject.toml               # Cấu hình công cụ & metadata dự án Python
│
├── alembic/
│   ├── env.py                   # Môi trường chạy Alembic: nạp model SQLAlchemy & kết nối async
│   └── versions/                # Thư mục chứa các file migration tự động sinh (alembic revisions)
│
├── uploads/
│   └── .gitkeep                 # Thư mục mount file upload bên trong container backend
│
└── app/
    ├── __init__.py
    ├── main.py                  # Entry point FastAPI: nạp CORS, custom middleware, routes & startup event
    ├── config.py                # Quản lý cài đặt cấu hình từ .env thông qua Pydantic Settings
    ├── dependencies.py          # Dependency Injection (get_db, get_current_user, get_current_active_user)
    │
    ├── core/                    # Hạ tầng nền tảng & tiện ích cốt lõi
    │   ├── __init__.py
    │   ├── database.py          # Cấu hình Async SQLAlchemy Engine, async_sessionmaker, Base Declarative
    │   ├── security.py          # Tiện ích bảo mật: băm mật khẩu (bcrypt), mã hóa/giải mã JWT token
    │   ├── middleware.py        # Middleware tùy biến: log thời gian request, RateLimitMiddleware
    │   ├── exceptions.py        # Định nghĩa các Custom Exception và hàm đăng ký handler toàn cục
    │   ├── logging.py           # Thiết lập cấu hình ghi log định dạng chuẩn cho toàn ứng dụng
    │   └── pdf_extractor.py     # Module trích xuất văn bản và đếm trang PDF dùng PyMuPDF (fitz)
    │
    ├── models/                  # SQLAlchemy ORM Models (ánh xạ cấu trúc bảng PostgreSQL)
    │   ├── __init__.py          # Export toàn bộ models để Alembic và Base.metadata nhận diện
    │   ├── user.py              # Model: User (id, email, hashed_password, is_active, created_at...)
    │   ├── document.py          # Model: Document & DocumentChunk (quan hệ 1-N, lưu chunk & số token)
    │   ├── study_content.py     # Model: Quiz, QuizQuestion, FlashcardSet, Flashcard, Summary
    │   ├── learning_path.py     # Model: LearningPath, LearningStep (lộ trình học theo từng bước)
    │   └── progress.py          # Model: UserProgress (theo dõi điểm số và mức độ hoàn thành bài học)
    │
    ├── schemas/                 # Pydantic Schemas (Validation dữ liệu Request/Response API)
    │   ├── __init__.py
    │   ├── auth.py              # Schemas: Đăng ký, đăng nhập, cấp lại token, thông tin User profile
    │   ├── document.py          # Schemas: Upload response, danh sách document, trạng thái xử lý
    │   ├── study.py             # Schemas: ChatRequest/Response, Quiz, Flashcard review, Summary
    │   ├── learning_path.py     # Schemas: Yêu cầu tạo lộ trình, dữ liệu trả về của từng step
    │   └── progress.py          # Schemas: Dữ liệu theo dõi tiến trình và cập nhật kết quả ôn tập
    │
    ├── api/                     # Lớp Controller tiếp nhận HTTP Request
    │   ├── __init__.py
    │   ├── router.py            # Gom tất cả các router v1 vào tiền tố chung `/api/v1`
    │   └── v1/
    │       ├── __init__.py
    │       ├── auth.py          # Endpoints: /auth/register, /auth/login, /auth/refresh, /auth/me
    │       ├── documents.py     # Endpoints: /documents/upload, /documents, /documents/{id}
    │       ├── study.py         # Endpoints: /study/chat, /study/quiz, /study/flashcards, /study/summary
    │       ├── learning_path.py # Endpoints: /learning-path/generate, /learning-path
    │       └── progress.py      # Endpoints: /progress, /progress/update
    │
    ├── services/                # Tầng Business Logic xử lý nghiệp vụ chính
    │   ├── __init__.py
    │   ├── auth_service.py      # Nghiệp vụ xác thực người dùng, cấp phát và refresh token
    │   ├── document_service.py  # Lưu file PDF cục bộ, kích hoạt tác vụ Celery nền, xóa tài liệu
    │   ├── session_utils.py     # Tiện ích phiên chat: kiểm tra tài liệu thuộc phiên, parse JSON từ LLM
    │   ├── ai_service.py        # Bộ điều phối RAG: tìm kiếm vector tương đồng và gửi context tới LLM
    │   ├── quiz_service.py      # Nghiệp vụ tạo câu hỏi trắc nghiệm, lưu trữ và chấm điểm quiz
    │   ├── flashcard_service.py # Nghiệp vụ sinh bộ thẻ nhớ kèm mnemonic, lưu log review (SRS)
    │   ├── summary_service.py   # Nghiệp vụ tóm tắt tài liệu theo phong cách yêu cầu
    │   ├── learning_path_service.py # Nghiệp vụ sinh lộ trình học cá nhân hóa theo mục tiêu
    │   └── progress_service.py  # Quản lý và thống kê tiến độ học tập của người dùng
    │
    ├── ai/                      # Tầng tích hợp Trí tuệ Nhân tạo & Vector Store
    │   ├── __init__.py
    │   ├── base_provider.py     # Abstract Class BaseLLMProvider (định nghĩa chuẩn interface cho LLM)
    │   ├── ollama_provider.py   # Triển khai provider cho Local LLM (Llama 3, Mistral qua Ollama)
    │   ├── gemini_provider.py   # Triển khai provider cho Google Gemini (LangChain Google GenAI)
    │   ├── openai_provider.py   # Triển khai provider cho OpenAI GPT (AsyncOpenAI SDK, structured JSON)
    │   ├── embeddings.py        # Dịch vụ sinh vector embeddings từ text chunks
    │   ├── vector_store.py      # Lớp bao bọc Qdrant client: tạo collection, upsert vector, search k-NN
    │   └── prompts/             # Quản lý các prompt templates chuyên biệt
    │       ├── __init__.py
    │       ├── quiz_prompt.py
    │       ├── flashcard_prompt.py
    │       └── summary_prompt.py
    │
    ├── tasks/                   # Các tác vụ xử lý nền bất đồng bộ (Celery Worker)
    │   ├── __init__.py
    │   ├── celery_app.py        # Khởi tạo Celery application, kết nối Redis Broker & Backend
    │   ├── document_tasks.py    # `process_pdf_task`: Trích xuất text → Chunking → Embeddings → Lưu Qdrant & DB
    │   └── email_tasks.py       # Tác vụ gửi email thông báo định kỳ (stub)
    │
    └── tests/                   # Kiểm thử tự động (Pytest)
        ├── __init__.py
        ├── conftest.py          # Cấu hình fixtures dùng chung (DB in-memory, TestClient, Mock user)
        ├── test_auth.py         # Kiểm thử luồng Đăng ký, Đăng nhập, Token Refresh
        ├── test_documents.py    # Kiểm thử upload file PDF, xác thực định dạng, xóa tài liệu
        ├── test_quiz.py         # Kiểm thử sinh bài thi trắc nghiệm
        └── test_learning_path.py# Kiểm thử tạo lộ trình học tập
```

---

## ⚛️ Frontend (`frontend/`)

Frontend xây dựng với **Next.js 16 (App Router)**, **React 19**, **TypeScript**, định kiểu giao diện bằng **TailwindCSS v4**, quản lý state với **Zustand** và đồng bộ dữ liệu server qua **TanStack React Query v5**. Mọi tính năng học tập (Chat, Quiz, Flashcard, Learning Path) được liên kết theo từng phiên làm việc cụ thể (`chatId`).

```
frontend/
├── Dockerfile                   # Docker image cho Frontend (Node alpine)
├── .dockerignore                # Danh sách file bỏ qua khi build Docker
├── .env.local                   # URL trỏ tới Backend API (NEXT_PUBLIC_API_URL)
├── .gitignore                   # Cấu hình bỏ qua của frontend (.next, node_modules...)
├── AGENTS.md                    # Hướng dẫn quy tắc code cho các agent AI
├── CLAUDE.md                    # Hướng dẫn ngữ cảnh phát triển cho Claude Code
├── package.json                 # Khai báo dependencies & npm scripts (dev, build, start, lint)
├── package-lock.json            # Lockfile cố định phiên bản các thư viện npm
├── next.config.ts               # Cấu hình Next.js (rewrites, host, headers)
├── tsconfig.json                # Cấu hình TypeScript compiler
├── postcss.config.mjs           # Cấu hình PostCSS với TailwindCSS
├── eslint.config.mjs            # Cấu hình kiểm tra chuẩn code ESLint
├── README.md                    # Hướng dẫn chạy và thông tin riêng của frontend
│
├── public/                      # Static assets phục vụ trực tiếp bởi Next.js
│   ├── file.svg
│   ├── globe.svg
│   ├── next.svg
│   ├── vercel.svg
│   └── window.svg
│
└── src/
    ├── app/                     # Next.js App Router cấu trúc theo Route Groups
    │   ├── favicon.ico
    │   ├── globals.css          # CSS toàn cục, định nghĩa CSS variables, hiệu ứng gradient, animation
    │   ├── layout.tsx           # Root layout: font Inter, nạp QueryClientProvider & Toaster
    │   ├── page.tsx             # Trang điều hướng gốc: kiểm tra auth để chuyển tới /login hoặc /chat
    │   │
    │   ├── (auth)/              # Nhóm trang xác thực (giao diện biệt lập không có sidebar)
    │   │   ├── layout.tsx       # Khung căn giữa với hiệu ứng nền chuyển màu
    │   │   ├── login/
    │   │   │   └── page.tsx     # Trang Đăng nhập (React Hook Form, validation, lưu JWT)
    │   │   └── register/
    │   │       └── page.tsx     # Trang Đăng ký tài khoản người dùng mới
    │   │
    │   └── (dashboard)/         # Nhóm trang chức năng chính (có layout Sidebar bên trái)
    │       ├── layout.tsx       # Dashboard layout: Auth Guard bảo vệ + Sidebar điều hướng
    │       └── chat/
    │           ├── page.tsx     # Tự động chuyển tiếp vào phiên chat hợp lệ hoặc tạo phiên mới
    │           └── [chatId]/
    │               ├── layout.tsx # Layout cấp phiên chat
    │               ├── page.tsx   # Trang Chat RAG chính theo chatId (kết hợp ChatWindow + RightPanel)
    │               ├── quiz/
    │               │   └── page.tsx # Màn hình tạo đề & làm trắc nghiệm tương tác với tài liệu của phiên
    │               ├── flashcards/
    │               │   └── page.tsx # Màn hình ôn tập Flashcard 3D flip, mnemonic, phím tắt ←/→/Space
    │               └── learning-path/
    │                   └── page.tsx # Màn hình hiển thị lộ trình học AI tạo theo tài liệu của phiên
    │
    ├── components/              # Các UI Component có thể tái sử dụng
    │   ├── Providers.tsx        # Bọc QueryClientProvider (React Query) và Toast notifications
    │   ├── chat/                # Các thành phần giao diện phục vụ màn hình Chat
    │   │   ├── ChatWindow.tsx   # Khung chứa chat chính: Header, MessageList, ChatInput
    │   │   ├── MessageList.tsx  # Danh sách tin nhắn hỗ trợ tự động cuộn xuống cuối
    │   │   ├── MessageBubble.tsx# Bong bóng tin nhắn người dùng / AI, render Markdown & code syntax
    │   │   ├── ChatInput.tsx    # Ô nhập tin nhắn, hỗ trợ @mention gắn thẻ tài liệu và phím tắt gửi
    │   │   └── TypingIndicator.tsx # Hoạt ảnh ba chấm nhảy khi AI đang phản hồi
    │   └── layout/              # Các khung bố cục chính của Dashboard
    │       ├── Sidebar.tsx      # Thanh điều hướng trái: logo, menu tính năng, danh sách chat, user profile
    │       └── RightPanel.tsx   # Cột phải: kéo thả upload PDF, hiển thị tiến độ Celery, danh sách doc của phiên
    │
    ├── hooks/                   # Custom React Hooks giao tiếp Backend qua React Query
    │   ├── useAuth.ts           # useLogin(), useRegister(), useLogout(), useMe()
    │   ├── useChat.ts           # Quản lý danh sách conversation, gửi câu hỏi chat RAG
    │   ├── useDocuments.ts      # useConversationDocuments(), useUploadDocument(), useDeleteDocument()
    │   └── useStudy.ts          # useQuizzes(), useGenerateQuiz(), useFlashcardSets(), useReviewFlashcard()...
    │
    ├── store/                   # Quản lý Global State phía Client bằng Zustand
    │   ├── authStore.ts         # Lưu trữ trạng thái đăng nhập, User info, Access Token (bền bỉ qua LocalStorage)
    │   ├── chatStore.ts         # Quản lý danh sách cuộc hội thoại, phiên chat đang chọn
    │   └── documentStore.ts     # Trạng thái danh sách tài liệu và tiến trình upload
    │
    ├── lib/                     # Thư viện tiện ích dùng chung
    │   ├── api.ts               # Khởi tạo Axios client với cấu hình tự động gắn Bearer Token & auto-refresh
    │   ├── auth.ts              # Các hàm gọi API xác thực thuần (login, register, refresh, logout)
    │   └── utils.ts             # Hàm tiện ích: nối chuỗi class tailwind (cn), định dạng ngày tháng, kích thước file
    │
    └── types/                   # Định nghĩa các kiểu dữ liệu TypeScript (Strict Type Safety)
        ├── auth.ts              # User, AuthTokens, LoginPayload, RegisterPayload
        ├── chat.ts              # Message, Conversation, ChatRequest, ChatResponse
        ├── document.ts          # DocumentItem, DocumentStatus, DocumentUploadResponse
        └── study.ts             # Quiz, Question, FlashcardSet, Flashcard, LearningPath, Summary
```

---

## 🏛️ Tài liệu dự án (`docs/`) & Hạ tầng (`infra/`)

```
docs/
├── SETUP.md                     # Hướng dẫn chi tiết thiết lập môi trường (Docker & Local cho 3 LLM Providers)
├── API.md                       # Đặc tả chi tiết các REST API endpoints và định dạng payload
├── ARCHITECTURE.md              # Sơ đồ và phân tích kiến trúc hệ thống, RAG pipeline & Celery task
└── CONTRIBUTING.md              # Quy tắc đóng góp mã nguồn, branching model và commit convention

infra/
├── nginx/
│   └── nginx.conf               # Cấu hình Nginx reverse proxy điều phối traffic tới frontend/backend
└── scripts/
    ├── init_db.sh               # Script khởi tạo cơ sở dữ liệu và bảng cần thiết
    └── seed_data.sh             # Script nạp dữ liệu mẫu để chạy thử nghiệm
```

---

## 🔗 Luồng tương tác giữa Frontend và Backend

```
[ Frontend: Next.js 16 ]                           [ Backend: FastAPI ]

1. Xác thực (Authentication)
   useAuth.ts / lib/auth.ts  ────────(REST)───────►  api/v1/auth.py
   (Zustand: authStore)                                └── auth_service.py ──► PostgreSQL (User)

2. Quản lý Tài liệu PDF (Async Processing)
   RightPanel.tsx (Upload)   ────────(POST)───────►  api/v1/documents.py
   useDocuments.ts                                     └── document_service.py (lưu file)
                                                             └── Celery: process_pdf_task
                                                                   ├── pdf_extractor.py (PyMuPDF)
                                                                   ├── embeddings.py
                                                                   ├── vector_store.py ──► Qdrant
                                                                   └── PostgreSQL (Document, Chunks)

3. Hỏi đáp RAG theo ngữ cảnh tài liệu
   ChatWindow.tsx / ChatInput ───────(POST)───────►  api/v1/study.py (/chat)
   useChat.ts                                          └── ai_service.py
                                                             ├── Qdrant (truy xuất top-k chunks)
                                                             └── BaseLLMProvider ──► Ollama / Gemini / OpenAI

4. Tính năng Học tập nâng cao
   /chat/[chatId]/quiz       ───────(POST/GET)────►  api/v1/study.py (/quiz) ──► quiz_service.py
   /chat/[chatId]/flashcards ───────(POST/GET)────►  api/v1/study.py (/flashcards) ──► flashcard_service.py
   /chat/[chatId]/learning-path ────(POST/GET)────►  api/v1/learning_path.py ──► learning_path_service.py
```

---

## 🧭 Hướng dẫn mở rộng hệ thống

| Muốn làm gì? | Vị trí cần can thiệp |
|---|---|
| **Thêm LLM Provider mới** (vd: Anthropic Claude, Groq) | 1. Tạo file mới trong `backend/app/ai/`, kế thừa `BaseLLMProvider`.<br>2. Cập nhật phương thức factory trong `backend/app/services/ai_service.py`.<br>3. Bổ sung cấu hình vào `backend/app/config.py` và `.env.example`. |
| **Thêm API Endpoint nghiệp vụ mới** | 1. Định nghĩa Schemas trong `backend/app/schemas/`.<br>2. Viết logic tại `backend/app/services/`.<br>3. Đăng ký endpoint trong `backend/app/api/v1/`. |
| **Thêm bảng / Model Database mới** | 1. Tạo model mới trong `backend/app/models/` và export qua `__init__.py`.<br>2. Chạy lệnh: `alembic revision --autogenerate -m "tên_migration"` rồi `alembic upgrade head`. |
| **Thêm trang chức năng theo đoạn chat** | 1. Thêm thư mục trong `frontend/src/app/(dashboard)/chat/[chatId]/ten-trang/`.<br>2. Bổ sung custom hook trong `frontend/src/hooks/useStudy.ts`.<br>3. Thêm link điều hướng trên Header hoặc Sidebar. |
