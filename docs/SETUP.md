# Setup Guide — AI Study Assistant

## Prerequisites

- Docker & Docker Compose v2
- (Chạy thủ công) Python 3.11+, Node.js 20+
- (Dùng LLM local) [Ollama](https://ollama.com) cài trên máy host

---

## ⚡ Quick Start (Docker)

```bash
# 1. Tạo file cấu hình
cp .env.example .env          # Windows PowerShell: Copy-Item .env.example .env

# 2. (Nếu dùng Ollama) tải model trên máy host
ollama pull llama3
ollama pull nomic-embed-text

# 3. Khởi động toàn bộ hệ thống
docker compose up --build
```

Database migration chạy tự động khi backend khởi động. Container tự kết nối tới Ollama trên máy host qua `host.docker.internal`.

| Dịch vụ | URL |
|---|---|
| Frontend | http://localhost:3000 |
| API Docs | http://localhost:8000/docs |
| Health check | http://localhost:8000/health |
| Qdrant UI | http://localhost:6333/dashboard |

### Reverse proxy Nginx (tùy chọn)

```bash
docker compose --profile proxy up -d
```

Truy cập `http://localhost:8080`, đồng thời đặt `NEXT_PUBLIC_API_URL=http://localhost:8080/api/v1` trong `frontend/.env.local`.

### Reset toàn bộ dữ liệu

```bash
docker compose down -v
```

---

## 🤖 Cấu hình LLM & Embedding

Chat LLM (`LLM_PROVIDER`) và embedding (`EMBEDDING_PROVIDER`) cấu hình **độc lập**.
`EMBEDDING_DIM` phải khớp với model embedding đang dùng.

| Embedding model | EMBEDDING_DIM |
|---|---|
| `nomic-embed-text` (Ollama) | 768 |
| `bge-m3` (Ollama) | 1024 |
| `text-embedding-3-small` (OpenAI) | 1536 |

> ⚠️ Mỗi giá trị `EMBEDDING_DIM` dùng một collection Qdrant riêng. Đổi model embedding thì cần upload lại tài liệu.

### Ollama (mặc định)

```env
LLM_PROVIDER=ollama
OLLAMA_LLM_MODEL=llama3
EMBEDDING_PROVIDER=ollama
OLLAMA_EMBEDDING_MODEL=nomic-embed-text
EMBEDDING_DIM=768
```

### Google Gemini

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-key
GEMINI_MODEL=gemini-2.5-flash
```

Lấy key tại https://aistudio.google.com/apikey

### OpenAI

```env
LLM_PROVIDER=openai
OPENAI_API_KEY=your-key
OPENAI_MODEL=gpt-4o
# Nếu embedding cũng dùng OpenAI:
EMBEDDING_PROVIDER=openai
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
EMBEDDING_DIM=1536
```

---

## 🔧 Chạy thủ công (Development)

```bash
# Chạy hạ tầng bằng Docker
docker compose up -d postgres redis qdrant

# Backend
cd backend
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# Celery worker (terminal khác, trong backend/)
celery -A app.tasks.celery_app worker -Q celery,ingest,lecture --loglevel=info --pool=solo   # --pool=solo cần cho Windows

# (Tùy chọn) Tạo tài khoản mẫu có sẵn dữ liệu để test nhanh
python scripts/seed_demo_accounts.py

# Triển khai lên Internet (Render Free): xem thêm docs/DEPLOY_RENDER.md

# Frontend (terminal khác)
cd frontend
npm install
npm run dev
```

Ở chế độ này `.env` dùng `localhost` cho Postgres/Redis/Qdrant như trong `.env.example`.

---

## 🗃️ Database Migration

```bash
# Docker
docker compose run --rm --no-deps -e RUN_MIGRATIONS=false backend alembic revision --autogenerate -m "mô tả"
docker compose run --rm backend alembic upgrade head
docker compose run --rm backend alembic downgrade -1

# Thủ công: bỏ phần "docker compose run ... backend"
```

---

## 🩺 Xử lý sự cố

| Triệu chứng | Cách xử lý |
|---|---|
| `/health` trả 503 | Xem `docker compose logs backend`, kiểm tra service nào `error` |
| Upload PDF kẹt ở PENDING | `docker compose logs celery_worker` |
| Không gọi được Ollama | Đảm bảo Ollama đang chạy trên máy host, port 11434 |
| `entrypoint.sh: not found` (Windows) | Chuyển file về LF (VS Code: `CRLF` → `LF`) |