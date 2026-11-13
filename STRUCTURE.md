# 📁 Cấu trúc thư mục — AI Study Assistant

> Tài liệu mô tả chi tiết cấu trúc toàn bộ dự án, vai trò từng file/thư mục và luồng tương tác giữa các thành phần. Cập nhật chính xác 100% theo codebase hiện tại (phiên bản MVP 1.1).

---

## 🗂️ Tổng quan cây thư mục gốc

```
AI_study_assistant/
├── .env                         # Biến môi trường local (DB, Redis, LLM API keys, JWT secret)
├── .env.example                 # Template cấu hình mẫu kèm giải thích từng biến
├── .gitignore                   # Quy tắc bỏ qua file (Python, Node, Docker, Uploads, Cache, OS)
├── docker-compose.yml           # Khởi chạy toàn bộ hệ thống: backend, frontend, postgres, redis, qdrant, celery
├── LICENSE                      # Giấy phép mã nguồn mở (MIT License)
├── README.md                    # Tài liệu tổng quan dự án, tính năng, kiến trúc & hướng dẫn triển khai
├── ROADMAP.md                   # Kế hoạch phát triển, các mốc MVP (1.0, 1.1, 2.0, 3.0, 4.0) & timeline
├── STRUCTURE.md                 # Tài liệu này — bản đồ kiến trúc chi tiết của toàn bộ dự án
│
├── backend/                     # Python FastAPI — REST API server, RAG pipeline, Celery worker
├── frontend/                    # Next.js 16 (React 19) — Giao diện web dashboard học tập
├── docs/                        # Tài liệu kỹ thuật chi tiết (Setup, API, Contributing)
├── infra/                       # Cấu hình hạ tầng (Nginx reverse proxy)
└── uploads/                     # Thư mục lưu trữ file PDF upload ở cấp dự án (chứa .gitkeep)
```

---

## 🐍 Backend (`backend/`)

Toàn bộ backend được xây dựng trên nền tảng **FastAPI**, sử dụng kiến trúc phân tầng (**Router → Service → Model/Repository**) kết hợp tác vụ xử lý nền với **Celery + Redis** và tìm kiếm vector tương đồng qua **Qdrant Vector Database**.

Hệ thống quản lý dữ liệu học tập (Tài liệu, Quiz, Flashcard, Lộ trình học) cô lập theo từng cuộc trò chuyện (`conversation_id`), cho phép tạo nội dung từ một tài liệu cụ thể hoặc tổng hợp từ toàn bộ tài liệu trong cuộc trò chuyện (`document_id = NULL`).

```
backend/
├── Dockerfile                   # Dockerfile đa năng cho cả FastAPI API service và Celery worker
├── .dockerignore                # Danh sách file/thư mục loại trừ khi build Docker image
├── entrypoint.sh                # Shell script khởi chạy container: tự động chạy Alembic migration nếu được bật
├── alembic.ini                  # File cấu hình database migration với Alembic
├── requirements.txt             # Khai báo thư viện Python (FastAPI, SQLAlchemy, LangChain, Qdrant, Celery...)
├── pyproject.toml               # Cấu hình công cụ & metadata dự án Python (pytest, ruff...)
│
├── alembic/
│   ├── env.py                   # Cấu hình môi trường Alembic: nạp model SQLAlchemy & kết nối async
│   ├── script.py.mako           # Template sinh mã migration tự động
│   └── versions/                # Thư mục chứa các bản ghi migration database
│       ├── 6dfd40c94d57_init.py                               # Migration khởi tạo toàn bộ schema cơ sở dữ liệu ban đầu
│       ├── a1c4e7b92d10_study_content_document_nullable.py    # Cho phép document_id trong quiz/flashcard/summary nhận NULL
│       ├── b7d2f3a81c45_learning_step_lesson.py               # Thêm objectives và bài giảng lesson_content vào chặng lộ trình
│       └── c3e9a5d71f20_path_allow_external.py                # Thêm cờ allow_external cho phép AI mở rộng kiến thức ngoài tài liệu
│
├── uploads/
│   └── .gitkeep                 # Thư mục mount lưu trữ PDF khi chạy cục bộ trong backend
│
└── app/
    ├── __init__.py
    ├── main.py                  # Entry point FastAPI: nạp CORS, middleware, routes & health checks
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
    │   ├── document.py          # Model: Document (metadata, conversation_id, status) & DocumentChunk (chunk, tokens)
    │   ├── study_content.py     # Model: Quiz, QuizQuestion, FlashcardSet, Flashcard, Summary (gắn conversation_id, document_id nullable)
    │   ├── learning_path.py     # Model: LearningPath (allow_external, goal) & LearningPathStep (objectives, lesson_content)
    │   └── progress.py          # Model: QuizAttempt (lịch sử làm quiz, điểm) & StudySession (phiên học) — dùng cho MVP 2.0
    │
    ├── schemas/                 # Pydantic Schemas (Validation dữ liệu Request/Response API)
    │   ├── __init__.py
    │   ├── auth.py              # Schemas: Đăng ký, đăng nhập, cấp lại token, thông tin User profile
    │   ├── document.py          # Schemas: Upload response, danh sách document, trạng thái xử lý PDF
    │   ├── study.py             # Schemas: ChatRequest/Response, Quiz, Flashcard review (SRS), Summary
    │   └── learning_path.py     # Schemas: Tạo lộ trình (allow_external), StepChatRequest/Response, cập nhật chặng
    │
    ├── api/                     # Lớp Controller tiếp nhận HTTP Request
    │   ├── __init__.py
    │   ├── router.py            # Gom tất cả các router v1 vào tiền tố chung `/api/v1`
    │   └── v1/
    │       ├── __init__.py
    │       ├── auth.py          # Endpoints: /auth/register, /auth/login, /auth/refresh, /auth/me
    │       ├── documents.py     # Endpoints: /documents/upload, /documents, /documents/{id}, /documents/conversation/{id}
    │       ├── study.py         # Endpoints: /study/chat, /study/quiz, /study/flashcards, /study/summary
    │       └── learning_path.py # Endpoints: /learning-path/generate, /steps/{id}/lesson, /steps/{id}/chat, /steps/{id}/quiz...
    │
    ├── services/                # Tầng Business Logic xử lý nghiệp vụ chính
    │   ├── __init__.py
    │   ├── auth_service.py      # Nghiệp vụ xác thực người dùng, cấp phát và refresh token
    │   ├── document_service.py  # Lưu file PDF cục bộ, kích hoạt tác vụ Celery nền, xóa tài liệu/cuộc trò chuyện
    │   ├── session_utils.py     # Tiện ích phiên chat: kiểm tra tài liệu thuộc phiên, parse JSON an toàn từ LLM
    │   ├── ai_service.py        # Bộ điều phối RAG: tìm kiếm vector tương đồng và gửi context tới LLM
    │   ├── quiz_service.py      # Tạo quiz AI (từng doc hoặc toàn bộ phiên), lưu trữ, chấm điểm
    │   ├── flashcard_service.py # Sinh bộ flashcard kèm mnemonic hint, lưu log review (Spaced Repetition / Leitner)
    │   ├── summary_service.py   # Tóm tắt tài liệu theo phong cách (brief, detailed, bullet_points)
    │   └── learning_path_service.py # Sinh lộ trình, sinh bài giảng chi tiết chặng, hỏi đáp AI theo chặng, tạo quiz/thẻ từ chặng
    │
    ├── ai/                      # Tầng tích hợp Trí tuệ Nhân tạo & Vector Store
    │   ├── __init__.py
    │   ├── base_provider.py     # Abstract Class BaseLLMProvider (định nghĩa interface: generate, generate_structured)
    │   ├── factory.py           # Factory function `build_provider`: khởi tạo Provider theo biến LLM_PROVIDER
    │   ├── ollama_provider.py   # Triển khai provider cho Local LLM (Llama 3, Mistral qua Ollama SDK)
    │   ├── gemini_provider.py   # Triển khai provider cho Google Gemini (LangChain Google GenAI)
    │   ├── openai_provider.py   # Triển khai provider cho OpenAI GPT (AsyncOpenAI SDK, structured JSON)
    │   ├── embeddings.py        # Dịch vụ sinh vector embeddings từ text chunks
    │   ├── vector_store.py      # Lớp bao bọc Qdrant client: tạo collection, upsert vector, search k-NN
    │   └── prompts/             # Quản lý các prompt templates chuyên biệt bằng tiếng Việt
    │       ├── __init__.py
    │       ├── quiz_prompt.py   # Prompt sinh câu hỏi trắc nghiệm có options và lời giải thích
    │       ├── flashcard_prompt.py # Prompt tạo thẻ nhớ với gợi ý liên tưởng (mnemonic hint)
    │       └── summary_prompt.py   # Prompt tóm tắt tài liệu theo cấu trúc chuẩn
    │
    └── tasks/                   # Các tác vụ xử lý nền bất đồng bộ (Celery Worker)
        ├── __init__.py
        ├── celery_app.py        # Khởi tạo Celery application, kết nối Redis Broker & Backend
        └── document_tasks.py    # `process_pdf_task`: Trích xuất text → Chunking → Embeddings → Lưu Qdrant & DB
```

---

## ⚛️ Frontend (`frontend/`)

Frontend xây dựng với **Next.js 16 (App Router)**, **React 19**, **TypeScript**, định kiểu giao diện bằng **TailwindCSS v4**, quản lý state với **Zustand** (kèm LocalStorage persistence) và đồng bộ dữ liệu server qua **TanStack React Query v5**.

Hệ thống phân tách kiến trúc cuộc trò chuyện thành 2 cấp độ:
- **Conversation (`chatId`)**: Cấp độ cuộc trò chuyện lớn — chia sẻ tài liệu chung, quiz, flashcard và lộ trình học.
- **Session (`sessionId`)**: Cấp độ phiên chat con bên trong cuộc trò chuyện — giúp người học tách riêng từng chủ đề thảo luận mà không bị lẫn lịch sử tin nhắn.

```
frontend/
├── Dockerfile                   # Docker image cho Frontend (Node alpine, standalone)
├── .dockerignore                # Danh sách file bỏ qua khi build Docker frontend
├── .env.local                   # URL trỏ tới Backend API (NEXT_PUBLIC_API_URL)
├── .gitignore                   # Cấu hình bỏ qua của frontend (.next, node_modules...)
├── package.json                 # Khai báo dependencies (Next.js 16, React 19, Tailwind v4, Zustand...) & scripts
├── package-lock.json            # Lockfile cố định phiên bản các thư viện npm
├── next.config.ts               # Cấu hình Next.js (rewrites, host, headers)
├── next-env.d.ts                # TypeScript type declaration do Next.js tự động tạo
├── tsconfig.json                # Cấu hình TypeScript compiler (Strict Mode, path aliases @/*)
├── postcss.config.mjs           # Cấu hình PostCSS nạp plugin TailwindCSS v4
└── eslint.config.mjs            # Cấu hình kiểm tra chuẩn code ESLint phẳng (Flat Config)
│
└── src/
    ├── app/                     # Next.js App Router cấu trúc theo Route Groups
    │   ├── favicon.ico          # Favicon của ứng dụng
    │   ├── globals.css          # CSS toàn cục, CSS variables, gradient, hiệu ứng kính glassmorphism
    │   ├── layout.tsx           # Root layout: font Inter, bọc Providers (React Query + Toaster)
    │   ├── page.tsx             # Trang điều hướng gốc: kiểm tra auth để redirect tới /login hoặc /chat
    │   │
    │   ├── (auth)/              # Nhóm trang xác thực (giao diện biệt lập không có Sidebar)
    │   │   ├── layout.tsx       # Khung căn giữa với hiệu ứng nền chuyển màu gradient
    │   │   ├── login/
    │   │   │   └── page.tsx     # Trang Đăng nhập (React Hook Form, validation, lưu JWT vào LocalStorage)
    │   │   └── register/
    │   │       └── page.tsx     # Trang Đăng ký tài khoản người dùng mới
    │   │
    │   └── (dashboard)/         # Nhóm trang chức năng chính
    │       ├── layout.tsx       # Auth Guard bảo vệ toàn bộ dashboard
    │       └── chat/
    │           ├── page.tsx     # Màn hình danh sách cuộc trò chuyện: tạo mới, xóa cuộc trò chuyện
    │           └── [chatId]/
    │               ├── layout.tsx # Layout cấp cuộc trò chuyện: nạp Sidebar và kiểm tra tồn tại cuộc trò chuyện
    │               ├── page.tsx   # Màn hình Chat RAG chính: kết hợp SessionList + ChatWindow + RightPanel
    │               ├── quiz/
    │               │   └── page.tsx # Màn hình làm trắc nghiệm, xem đáp án, chấm điểm & CompletionCard
    │               ├── flashcards/
    │               │   └── page.tsx # Màn hình ôn tập thẻ nhớ 3D flip, Spaced Repetition (5 hộp Leitner) & CompletionCard
    │               └── learning-path/
    │                   └── page.tsx # Màn hình lộ trình học cá nhân hóa: học theo chặng, hỏi đáp AI, bài giảng
    │
    ├── components/              # Các UI Component có thể tái sử dụng
    │   ├── Providers.tsx        # Bọc QueryClientProvider (React Query) và Toast notifications (react-hot-toast)
    │   ├── chat/                # Các thành phần giao diện phục vụ màn hình Chat
    │   │   ├── ChatInput.tsx    # Ô nhập tin nhắn, hỗ trợ @mention gắn thẻ tài liệu và phím tắt gửi
    │   │   ├── ChatWindow.tsx   # Khung chat chính: Header phiên, đổi tên phiên, MessageList, ChatInput
    │   │   ├── MessageBubble.tsx# Bong bóng tin nhắn người dùng / AI, render Markdown & code syntax
    │   │   ├── MessageList.tsx  # Danh sách tin nhắn hỗ trợ tự động cuộn xuống cuối (auto-scroll)
    │   │   ├── SessionList.tsx  # Danh sách các phiên trò chuyện con (ChatSession) trong một cuộc trò chuyện
    │   │   └── TypingIndicator.tsx # Hoạt ảnh ba chấm nhảy khi AI đang phản hồi
    │   ├── layout/              # Các khung bố cục chính của Dashboard
    │   │   ├── Sidebar.tsx      # Thanh điều hướng trái: logo, menu công cụ (Quiz, Flashcard, Roadmap), chọn phiên
    │   │   └── RightPanel.tsx   # Cột phải: kéo thả upload PDF, hiển thị tiến độ Celery, danh sách doc của phiên
    │   └── study/               # Các component dùng chung cho tính năng học tập nâng cao
    │       ├── CollapsibleCard.tsx # Thẻ nội dung có thể đóng/mở (dùng cho các chặng lộ trình)
    │       ├── CompletionCard.tsx  # Màn hình tổng kết điểm, huy hiệu sao, đánh giá và gợi ý hành động tiếp theo
    │       ├── Markdown.tsx        # Bộ render Markdown tùy biến cho bài giảng: highlight, code block
    │       └── StepChatPanel.tsx   # Panel hỏi đáp AI tương tác trực tiếp theo từng chặng của lộ trình học
    │
    ├── hooks/                   # Custom React Hooks giao tiếp Backend qua React Query
    │   ├── useAuth.ts           # useLogin(), useRegister(), useLogout(), useMe()
    │   ├── useChat.ts           # Quản lý Conversation, Session, gửi câu hỏi chat RAG
    │   ├── useDocuments.ts      # useDocuments(), useConversationDocuments(), useUploadDocument(), useDeleteDocument()
    │   └── useStudy.ts          # useQuizzes(), useGenerateQuiz(), useFlashcardSets(), useReviewFlashcard(), useLearningPaths(), useStepLesson(), useAskStep()...
    │
    ├── store/                   # Quản lý Global State phía Client bằng Zustand
    │   ├── authStore.ts         # Trạng thái đăng nhập, User info, Access Token (persist LocalStorage)
    │   ├── chatStore.ts         # Quản lý danh sách Conversation và các ChatSession con (persist LocalStorage)
    │   └── stepChatStore.ts     # Lưu trữ lịch sử tin nhắn hỏi đáp AI theo từng chặng lộ trình (persist LocalStorage)
    │
    ├── lib/                     # Thư viện tiện ích dùng chung
    │   ├── api.ts               # Khởi tạo Axios client với interceptor tự động gắn Bearer Token & auto-refresh
    │   ├── auth.ts              # Các hàm gọi API xác thực thuần (login, register, refresh, logout)
    │   └── utils.ts             # Hàm tiện ích: nối chuỗi class tailwind (cn), format ngày tháng, truncate
    │
    └── types/                   # Định nghĩa các kiểu dữ liệu TypeScript (Strict Type Safety)
        ├── auth.ts              # User, AuthTokens, LoginPayload, RegisterPayload
        ├── chat.ts              # Message, Conversation, ConversationListItem, ChatRequest, ChatResponse
        ├── document.ts          # DocumentItem, DocumentStatus, DocumentUploadResponse
        └── study.ts             # Quiz, Question, FlashcardSet, Flashcard, LearningPath (allow_external), LearningStep (lesson_content, objectives)
```

---

## 🏛️ Tài liệu dự án (`docs/`) & Hạ tầng (`infra/`)

```
docs/
├── SETUP.md                     # Hướng dẫn chi tiết thiết lập môi trường (Docker & Local cho 3 LLM Providers)
├── API.md                       # Đặc tả chi tiết các REST API endpoints và định dạng payload
└── CONTRIBUTING.md              # Quy tắc đóng góp mã nguồn, branching model và commit convention

infra/
└── nginx/
    └── nginx.conf               # Cấu hình Nginx reverse proxy điều phối traffic tới frontend/backend
```

---

## 🔗 Luồng tương tác giữa Frontend và Backend

```
[ Frontend: Next.js 16 ]                           [ Backend: FastAPI ]

1. Xác thực (Authentication)
   useAuth.ts / lib/auth.ts  ────────(REST)───────►  api/v1/auth.py
   (Zustand: authStore)                                └── auth_service.py ──► PostgreSQL (User)

2. Quản lý Tài liệu PDF theo Cuộc trò chuyện (Async Processing)
   RightPanel.tsx (Upload)   ────────(POST)───────►  api/v1/documents.py (/upload)
   useDocuments.ts                                     └── document_service.py (lưu PDF cục bộ)
                                                             └── Celery: process_pdf_task (document_tasks.py)
                                                                   ├── pdf_extractor.py (PyMuPDF trích xuất text)
                                                                   ├── embeddings.py (Vector Embeddings)
                                                                   ├── vector_store.py ──► Qdrant (lưu vector)
                                                                   └── PostgreSQL (cập nhật Document, Chunks)

3. Hỏi đáp RAG theo Phiên trò chuyện & @mention
   ChatWindow.tsx / ChatInput ───────(POST)───────►  api/v1/study.py (/chat)
   useChat.ts                                          └── ai_service.py
                                                             ├── Qdrant (truy xuất top-k chunks liên quan)
                                                             └── app/ai/factory.py ──► Ollama / Gemini / OpenAI

4. Trắc nghiệm & Thẻ nhớ Spaced Repetition (Quiz & Flashcards)
   /chat/[chatId]/quiz       ───────(POST/GET)────►  api/v1/study.py (/quiz, /quizzes) ──► quiz_service.py
   /chat/[chatId]/flashcards ───────(POST/GET)────►  api/v1/study.py (/flashcards, /review) ──► flashcard_service.py
   CompletionCard.tsx (Gợi ý hành động ôn tập sau khi hoàn thành)

5. Lộ trình học tương tác theo chặng (Interactive Learning Path)
   /chat/[chatId]/learning-path
   ├── Tạo lộ trình (allow_external) ──(POST)─────►  api/v1/learning_path.py (/generate) ──► learning_path_service.py
   ├── Bài giảng chặng (Markdown)   ──(POST)─────►  api/v1/learning_path.py (/steps/{id}/lesson)
   ├── Hỏi đáp riêng trong chặng     ──(POST)─────►  api/v1/learning_path.py (/steps/{id}/chat)
   └── Tạo Quiz/Flashcard từ chặng   ──(POST)─────►  api/v1/learning_path.py (/steps/{id}/quiz, /flashcards)
```

---

## 🧭 Hướng dẫn mở rộng hệ thống

| Muốn làm gì? | Vị trí cần can thiệp |
|---|---|
| **Thêm LLM Provider mới** (vd: Anthropic Claude, Groq) | 1. Tạo file triển khai mới trong `backend/app/ai/`, kế thừa `BaseLLMProvider`.<br>2. Đăng ký tên provider vào hàm `build_provider` tại `backend/app/ai/factory.py`.<br>3. Bổ sung các biến cấu hình tương ứng vào `backend/app/config.py` và `.env.example`. |
| **Thêm API Endpoint nghiệp vụ mới** | 1. Định nghĩa Data Schemas trong `backend/app/schemas/`.<br>2. Viết logic xử lý trong `backend/app/services/`.<br>3. Khai báo endpoint trong `backend/app/api/v1/` và đăng ký vào `backend/app/api/router.py`. |
| **Thêm bảng / Model Database mới** | 1. Tạo model mới trong `backend/app/models/` và export qua `backend/app/models/__init__.py`.<br>2. Chạy lệnh: `alembic revision --autogenerate -m "ten_migration"` rồi `alembic upgrade head`. |
| **Thêm trang chức năng theo cuộc trò chuyện** | 1. Thêm route mới trong `frontend/src/app/(dashboard)/chat/[chatId]/ten-tinh-nang/page.tsx`.<br>2. Bổ sung custom hook trong `frontend/src/hooks/useStudy.ts` (hoặc tạo hook riêng).<br>3. Thêm link điều hướng vào danh sách `NAV_ITEMS` trong `frontend/src/components/layout/Sidebar.tsx`. |
