# Setup Guide — AI Study Assistant

## Prerequisites
- Python 3.11+
- Node.js 18+
- Docker & Docker Compose
- PostgreSQL 16
- Redis 7

## Quick Start (Docker)
`ash
cp .env.example .env
# Điền API keys vào .env

docker-compose up -d
`

## Manual Setup

### Backend
`ash
cd backend
python -m venv .venv
.venv\Scripts\activate   # Windows
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
`

### Frontend
`ash
cd frontend
npm install
npm run dev
`

### Celery Worker
`ash
cd backend
celery -A app.tasks.celery_app worker --loglevel=info
`

## Access
- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- API Docs: http://localhost:8000/docs
