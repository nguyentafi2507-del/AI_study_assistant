# 🎓 AI Study Assistant

> Trợ lý học tập thông minh sử dụng AI — phân tích PDF, chat RAG trực tiếp với tài liệu, tạo câu hỏi ôn tập, flashcard ghi nhớ, tổng hợp nội dung và lập lộ trình học cá nhân hóa.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.111+-009688?style=flat-square&logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?style=flat-square&logo=nextdotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)

---

## 📌 Tính năng chính

| Tính năng | Mô tả | Trạng thái |
|---|---|:---:|
| 📄 **Upload & Quản lý PDF** | Upload file PDF, trích xuất text (PyMuPDF), chunking và vectorize lưu vào Qdrant | ✅ |
| 💬 **RAG Chat với AI** | Hỏi đáp trực tiếp về nội dung tài liệu qua LLM (Ollama / Gemini / OpenAI) | ✅ |
| ❓ **Quiz Generator** | Tự động tạo câu hỏi trắc nghiệm & tự luận từ tài liệu đã chọn | ✅ |
| 🧠 **Flashcard / Mnemonic** | Tạo thẻ ghi nhớ với hiệu ứng lật 3D và kỹ thuật mnemonic | ✅ |
| 🗺️ **Learning Path** | Gợi ý lộ trình học cá nhân hóa dựa trên tài liệu và mục tiêu | ✅ |
| 👤 **Auth** | Đăng ký / Đăng nhập JWT Access & Refresh Token, bảo mật dữ liệu cá nhân | ✅ |
| 📊 **Dashboard 3 cột** | Sidebar (trái) — Chat Workspace (giữa) — Document Manager (phải) | ✅ |
| ⚡ **Async Processing** | Xử lý PDF ngầm bằng Celery Worker, không block UI | ✅ |

---

## 🏗️ Kiến trúc tổng quan

```
Người dùng (Browser)
        │
        ▼
Frontend (Next.js 16 · React 19 · TypeScript · TailwindCSS v4)
        │  REST API — Axios + Bearer JWT
        ▼
Backend API (FastAPI · Python 3.11+ · Uvicorn)
        ├── Auth           → JWT Access/Refresh Token, bcrypt password
        ├── Documents      → Upload PDF, kích hoạt Celery Task
        ├── Study          → Chat RAG, Quiz, Flashcard, Summary
        └── Learning Path  → Lộ trình học AI-generated
               │
               ├── Celery Worker ← Async: extract → chunk → embed → Qdrant
               │
               └── Database Layer
                       ├── PostgreSQL 16  — User, Document metadata, Refresh Tokens
                       ├── Qdrant         — Vector embeddings & similarity search
                       └── Redis          — Celery broker & cache
```

---

## 🔄 Luồng hoạt động chính

### 1. Upload & Xử lý PDF (Async)
```
User upload PDF (RightPanel drag-drop)
    → POST /api/v1/documents/upload
    → document_service.py lưu file vào uploads/
    → Kích hoạt Celery Task: process_pdf_task
        → pdf_extractor.py  (PyMuPDF — trích xuất text)
        → embeddings.py     (SentenceTransformers / nomic-embed-text / OpenAI)
        → vector_store.py   (lưu chunks + vectors vào Qdrant)
    → Cập nhật trạng thái Document → "completed" (PostgreSQL)
```

### 2. RAG Chat & AI Generation
```
User gửi câu hỏi / yêu cầu Quiz / Flashcard / Summary
    → POST /api/v1/study/{chat|quiz|flashcards|summary}
    → ai_service.py nhận request + danh sách Document IDs
    → vector_store.py tìm vector chunks tương đồng (Qdrant similarity search)
    → Gửi Context + Prompt → LLM Provider (Ollama / Gemini / OpenAI)
        (Qua base_provider.py abstraction)
    → Trả về kết quả (hỗ trợ Streaming) → Frontend render
```

### 3. Auth & Bảo mật
```
Đăng ký  → bcrypt hash password → lưu PostgreSQL
Đăng nhập → verify password → JWT Access Token (ngắn hạn) + Refresh Token (dài hạn)
Mỗi API request → Middleware → get_current_user() xác thực JWT
Token hết hạn → Axios Interceptor tự động gọi POST /api/v1/auth/refresh
```

---

## 🛠️ Tech Stack

### Backend
| Thư viện | Phiên bản | Mục đích |
|---|---|---|
| **FastAPI** | ≥0.111 | API server async native |
| **SQLAlchemy (Async) + Alembic** | ≥2.0 / ≥1.13 | ORM & database migration |
| **Pydantic v2** | ≥2.7 | Data validation & settings |
| **PyMuPDF (`fitz`)** | ≥1.24 | Trích xuất text từ PDF |
| **LangChain** | ≥0.2 | LLM pipeline & RAG |
| **Qdrant Client** | ≥1.9.0 | Vector DB client |
| **Ollama** | ≥0.2.1 | Local LLM (llama3, mistral, nomic-embed-text) |
| **Celery + Redis** | ≥5.4 / ≥5.0 | Async task queue & message broker |
| **python-jose + passlib** | — | JWT & bcrypt |

### Frontend
| Thư viện | Phiên bản | Mục đích |
|---|---|---|
| **Next.js** | 16.2.12 | React framework, App Router, SSR |
| **React** | 19.2.4 | UI library |
| **TypeScript** | ^5 | Type safety |
| **TailwindCSS** | ^4 | Utility-first CSS |
| **Zustand** | ^5.0.14 | Global state (Auth, Chat, Document) |
| **@tanstack/react-query** | ^5.101.4 | Data fetching, caching, mutation |
| **Axios** | ^1.18.1 | HTTP client + auto-refresh interceptor |
| **React Hook Form + Zod** | — | Form validation |
| **Lucide React** | ^1.27.0 | Icon library |
| **React Markdown** | ^10.1.0 | Markdown rendering |
| **React Hot Toast** | ^2.6.0 | Toast notifications |

### AI / LLM
- **Ollama** — Local LLM (llama3, mistral, nomic-embed-text)
- **Google Gemini** (`langchain-google-genai`)
- **OpenAI GPT** (`langchain-openai`)
- **BaseLLMProvider** abstraction — đổi provider mà không sửa business logic

### Infrastructure
- **Docker + Docker Compose** — Containerize toàn bộ services
- **PostgreSQL 16** — Relational database
- **Qdrant** — Vector database
- **Redis** — Cache & Celery broker
- **Nginx** — Reverse proxy (infra/nginx)

---

## 📁 Tài liệu dự án

| File | Mô tả |
|---|---|
| 📄 [STRUCTURE.md](./STRUCTURE.md) | Cấu trúc cây thư mục chi tiết toàn bộ project |
| 🔄 [WORKFLOW.md](./WORKFLOW.md) | Luồng hoạt động chi tiết End-to-End của toàn hệ thống |
| 🗺️ [ROADMAP.md](./ROADMAP.md) | Kế hoạch phát triển & MVP milestones |
| 🚀 [docs/SETUP.md](./docs/SETUP.md) | Hướng dẫn cài đặt & chạy ứng dụng |
| 🔌 [docs/API.md](./docs/API.md) | Tài liệu API endpoints |
| 🤝 [docs/CONTRIBUTING.md](./docs/CONTRIBUTING.md) | Hướng dẫn đóng góp code |

---

## 🚀 Khởi động nhanh

```bash
# 1. Copy file cấu hình
cp .env.example .env
# Chỉnh sửa .env với thông tin DB, Redis, LLM keys của bạn

# 2. Khởi động toàn bộ services
docker compose up --build

# 3. Truy cập
#   Frontend: http://localhost:3000
#   Backend API: http://localhost:8000
#   API Docs: http://localhost:8000/docs
```

Xem hướng dẫn chi tiết tại [docs/SETUP.md](./docs/SETUP.md)

---

## 🗺️ Roadmap tóm tắt

- [x] **MVP 1.0**: Kiến trúc nền tảng, Auth JWT, Xử lý PDF Async (Celery + Qdrant), RAG Chat 3 LLM Providers.
- [x] **MVP 1.1**: Mô hình 2 tầng (Conversation & Session), Quiz Generator & Chấm điểm tức thì, Flashcard 3D flip + Leitner SRS (5 hộp), Interactive Learning Path (Bài giảng AI theo chặng, hỏi đáp riêng chặng, tạo quiz/thẻ từ chặng), Màn hình tổng kết `CompletionCard`.
- [ ] **MVP 2.0 (Đang phát triển)**: Bảng điều khiển phân tích tiến trình học (Analytics Dashboard), Real-time Streaming (SSE), Đa định dạng tài liệu (DOCX, TXT, OCR ảnh scan), Export Anki (`.apkg`) & PDF.
- [ ] **MVP 3.0 (Kế hoạch)**: Gia sư giọng nói (Voice Tutor - STT/TTS), Học nhóm & Thi đấu Quiz đối kháng, Gamification (Huy hiệu, Streaks), Email nhắc học tự động.
- [ ] **MVP 4.0 (Tương lai)**: Ứng dụng di động (PWA/Mobile), Semantic Cache, Browser Extension.

Chi tiết xem tại [ROADMAP.md](./ROADMAP.md).

---

## 📄 License

[MIT License](./LICENSE)
