# 🌙 Moon — AI Study Assistant

> Hệ thống trợ lý học tập thích ứng đa tác tử (**LangGraph Multi-Agent**) theo kiến trúc **Workspace-centric & Authenticated AgentContext** — nạp tài liệu đa định dạng + OCR + khôi phục font Symbol, phân loại & duyệt tài liệu bằng AI (Approval Gate), tìm kiếm lai **Hybrid Search (Qdrant Vector + BM25 RRF) & Reranking**, giao diện **Quá trình suy nghĩ** kiểu GPT/Claude/Gemini, trí nhớ hội thoại theo ngân sách token, chế độ **Soạn bài giảng từ tài liệu** & **Giải đề kiểm chứng bằng SymPy**, xuất **PDF chuẩn KaTeX / Word / Excel / CSV / Anki**, **Scope Guard** và cơ chế chịu tải có kiểm soát.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.111+-009688?style=flat-square&logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-Multi--Agent-6D5EFC?style=flat-square)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?style=flat-square&logo=nextdotjs&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)

---

## 📌 Tính năng chính

### 🤖 AI Agent, Trí nhớ & Hợp đồng câu trả lời
| Tính năng | Mô tả | Trạng thái |
|---|---|:---:|
| 🧠 **LangGraph Multi-Agent + Quá trình suy nghĩ** | Phối hợp **Planner → Solver (10–12 tools) → MAGiCore Reviewer → Self-Refine → Evaluator**; hiển thị **Quá trình suy nghĩ** (thu gọn/mở rộng, tách `<think>...</think>`) giống GPT/Claude/Gemini thay cho các nhãn tool rời và điểm Eval | ✅ |
| 🎭 **5 AI Tutor Modes & Đa ngôn ngữ** | *Gia sư chuẩn, Socratic gợi mở, ELI5, Luyện thi, Phản biện* + bộ nhớ người học (`UserMemory`, hỗ trợ VI / EN / JA / KO / ZH) | ✅ |
| 🧭 **Trí nhớ hội thoại & Xuất theo `message_id` (M1–M4)** | Bảng `chat_messages` & `conversation_summaries` cô lập theo `(user_id, conversation_id)`, ngân sách lịch sử theo token không cắt giữa công thức, nối xác nhận ngắn (*"có, xuất ra pdf đi"*), xuất PDF trực tiếp từ tin nhắn đã lưu | ✅ |
| 📎 **Xử lý `@ảnh/tệp` minh bạch & Vision Consent (B1–B5)** | Kiểm tra tất định trạng thái tệp đính kèm trước khi gọi LLM, hỗ trợ "Dùng cho tin nhắn này" (cô lập user), bảng `supports_vision`, đồng ý gửi ảnh đám mây (`vision_consents`, thu hồi được), chấm điểm OCR | ✅ |
| 🎯 **Intent Router, Leak Filter & Scope Guard (D1–D5, E)** | Định tuyến 10 ý định trước Planner, lọc rò rỉ tên công cụ nội bộ & ví dụ bịa, giới hạn chủ đề (`SCOPE_GUARD_MODE`: `off` / `study` / `workspace`, chuỗi 4 bước ít LLM, fail-open) | ✅ |
| 🔄 **Đa nhà cung cấp LLM & Tương thích Gemini 3.x** | Ollama Local, Google Gemini (hỗ trợ `gemini-3.x` + `thought_signature`), Groq, OpenAI, OpenRouter, DeepSeek; xoay vòng API key, bảng năng lực model (`model_capabilities.py`), danh sách động & auto-fallback | ✅ |

### 🎓 Bài giảng sâu, Giải đề & Học tập thích ứng
| Tính năng | Mô tả | Trạng thái |
|---|---|:---:|
| 📚 **Chế độ Soạn bài giảng (`LectureJob`)** | Soạn theo từng phần từ văn bản theo trang (không dùng top-k), 3 mức `depth` (`overview`/`standard`/`deep`), khung L2 (*Slide nói gì → Giải thích → Công thức → Ví dụ số → Lỗi thường gặp → Tự kiểm tra*), kiểm chứng công thức/trích dẫn C3, AST số học L4, bảng thuật ngữ `config/glossary_vi.json`, sơ đồ Mermaid/matplotlib, cache cô lập theo user, hủy & xem trước tiến độ | ✅ |
| 🧮 **Giải đề thi & Kiểm chứng bằng máy (`ExamJob`)** | Phiên âm đề sang JSON cấu trúc, giải độc lập từng câu, kiểm chứng nghiệm phương trình / hệ / rút gọn bằng **SymPy** (không `eval`, retry tối đa 1 lần khi `không khớp`), xuất PDF sạch | ✅ |
| 📄 **Nạp tài liệu + OCR + Symbol Font Fix + Approval Gate** | Nạp **PDF, DOCX, TXT/MD, EPUB, ảnh scan** (Tesseract OCR `vie+eng`), khôi phục ký hiệu Hy Lạp (`π`, `γ`, `α`...) trong span font `Symbol`; phân loại AI 3 mức → Người dùng duyệt → Chunk & Qdrant | ✅ |
| ❓ **Quiz, Flashcards 4 mức SRS, Roadmap, KG & BKT** | Quiz AI/thủ công (`MCQ`/`TRUE_FALSE`) + Mock Exam + tạo Flashcard từ câu sai; Flashcard 3D + 4 mức Leitner SRS; Roadmap AI/thủ công + bài giảng stream; Knowledge Graph tương tác; Bayesian Knowledge Tracing (BKT) | ✅ |
| 📤 **Xuất file chuẩn KaTeX** | Xuất **PDF** (Chromium/Edge headless + KaTeX local, fallback PyMuPDF Story), **Word (.docx)**, **Excel (.xlsx)**, **CSV**, **Anki (.apkg)** + Modal xem trước PDF trong chat | ✅ |

### 🛡️ Chịu tải, Độ bền & Hồ sơ cấu hình
| Tính năng | Mô tả | Trạng thái |
|---|---|:---:|
| ⚙️ **Hồ sơ cấu hình (`MOON_PROFILE`)** | `safe` (mặc định, mọi cờ tính năng mới TẮT) & `recommended` (tập cờ đã qua cổng trong `config/profiles.json`); xem diff & áp dụng bằng `scripts/apply_profile.py` | ✅ |
| 🚦 **Chịu tải & Quan sát (F1–F6)** | Token bucket, Circuit Breaker, Ollama GPU semaphore, giới hạn SSE đồng thời toàn hệ thống & theo user, Idempotency (`client_message_id`), Load Shedding, Celery tách hàng đợi (`ingest`, `lecture`) + `acks_late`, endpoints `/health`, `/ready`, `/metrics/light` | ✅ |

---

## 🏗️ Kiến trúc tổng quan

```
Người dùng (Web / Mobile PWA)
        │
        ▼
Frontend (Next.js 16 · React 19 · TypeScript · TailwindCSS v4 · Zustand · React Query · KaTeX)
        │  REST API + SSE Streaming (thinking / token / sources / artifacts / done)
        ▼
Backend API (FastAPI · Python 3.11+ · Uvicorn)
        ├── /health, /ready, /metrics/light
        ├── /api/v1/auth          → JWT Access/Refresh Token, Profile & Account Summary
        ├── /api/v1/workspaces    → StudyWorkspace CRUD, Document Library, Conversations, Progress
        ├── /api/v1/documents     → Upload đa định dạng, OCR/Symbol fix, AI Classification & Approval Gate
        ├── /api/v1/study         → LangGraph Multi-Agent (SSE + Thinking), Vision Consent, Scope Feedback, Quiz, Flashcards, Summary
        ├── /api/v1/lecture       → Ước tính, khởi tạo, theo dõi, xem trước & hủy tác vụ soạn bài giảng
        ├── /api/v1/llm           → Danh sách model khả dụng & năng lực (supports_tools, supports_vision, supports_file_input)
        ├── /api/v1/learning-path → Lộ trình học (AI/Manual), CRUD chặng, bài giảng stream, StepChatPanel
        ├── /api/v1/progress      → Streak, StudySession, QuizAttempt, Analytics Dashboard 6 phân khu
        ├── /api/v1/export        → PDF (KaTeX), Word, Excel, CSV, Anki & inline PDF preview
        ├── /api/v1/workspace     → Memory, Global Search, Trash, Notifications, Calendar, Goals, Bookmarks, Backup/Restore
        └── /api/v1/adaptive      → BKT Mastery, Adaptive Recommendations, Knowledge Graph, Study Planner, Mock Exam, Exercises, Smart Notes
               │
               ├── Celery Worker (queues: ingest, lecture; acks_late=True; prefetch=1)
               └── Storage & AI Layer
                       ├── PostgreSQL 16 (13 Alembic migrations · 28 ORM Models)
                       ├── Qdrant        (Vector search + BM25 Hybrid RRF)
                       ├── Redis         (Celery broker, cache & rate limiter)
                       └── LLM Providers (Ollama / Gemini / Groq / OpenAI / OpenRouter / DeepSeek)
```

---

## 🚀 Khởi động nhanh

Xem hướng dẫn cài đặt chi tiết tại [docs/SETUP.md](docs/SETUP.md).

```bash
# 1. Tạo .env từ mẫu và điền API key hoặc cấu hình Ollama
cp .env.example .env

# 2. (Tùy chọn) Xem khác biệt hồ sơ cấu hình khuyến nghị trước khi bật
python scripts/apply_profile.py recommended

# 3. Khởi chạy toàn bộ stack bằng Docker Compose
docker compose up -d --build
```

- Frontend: `http://localhost:3000`
- Backend Swagger UI: `http://localhost:8000/docs`
- Health / Readiness: `http://localhost:8000/health` · `http://localhost:8000/ready`

---

## 🧪 Kiểm thử & Chẩn đoán

```bash
# Chạy toàn bộ bộ test tự động Backend (16 test suites, 86 test cases)
cd backend && pytest -q

# Kiểm tra TypeScript & build production Frontend
cd frontend && npx tsc --noEmit && npm run build

# Công cụ chẩn đoán chỉ-đọc (ẩn nội dung mặc định)
python tools/diagnose_rag.py --help
python tools/diagnose_history.py --reproduce-scenario
python tools/diagnose_attachment.py --reproduce-scenarios
```

---

## 📖 Tài liệu dự án

- [STRUCTURE.md](STRUCTURE.md) — Cấu trúc thư mục chi tiết toàn dự án
- [WORKFLOW.md](WORKFLOW.md) — Các luồng hoạt động End-to-End
- [ROADMAP.md](ROADMAP.md) — Lộ trình phát triển & đề xuất tối ưu có số đo
- [PROGRESS.md](PROGRESS.md) — Tiến độ và quyết định kỹ thuật theo từng đợt
- [docs/API.md](docs/API.md) — Tài liệu API đầy đủ
- [docs/SETUP.md](docs/SETUP.md) — Hướng dẫn cài đặt & triển khai
- [benchmarks/](benchmarks/) — Các báo cáo đo đạc và kiểm chứng thực nghiệm
