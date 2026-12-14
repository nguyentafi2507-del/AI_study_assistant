# 🌙 Moon — AI Study Assistant

> Hệ thống trợ lý học tập thích ứng đa tác tử (**LangGraph Multi-Agent**) theo kiến trúc **Workspace-centric & Authenticated AgentContext** — nạp tài liệu đa định dạng + OCR + khôi phục font Symbol, phân loại & duyệt tài liệu bằng AI (Approval Gate), tìm kiếm lai **Hybrid Search (Qdrant Vector + BM25 RRF) & Reranking**, giao diện **Quá trình suy nghĩ** kiểu GPT/Claude/Gemini, trí nhớ hội thoại theo ngân sách token, chế độ **Soạn bài giảng từ tài liệu** & **Giải đề kiểm chứng bằng SymPy**, xuất **PDF chuẩn KaTeX / Word / Excel / CSV / Anki**, **Scope Guard** và cơ chế chịu tải có kiểm soát.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.111+-009688?style=flat-square&logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-Multi--Agent-6D5EFC?style=flat-square)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?style=flat-square&logo=nextdotjs&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)
[![Live Demo](https://img.shields.io/badge/Live%20Demo-Vercel-000000?style=flat-square&logo=vercel&logoColor=white)](https://ai-study-assistant-kappa-ten.vercel.app/)

---

## 🌐 Demo chạy thử trực tuyến

👉 **Trải nghiệm trực tiếp tại:** https://ai-study-assistant-kappa-ten.vercel.app/

### Hướng dẫn chạy thử nhanh
1. Mở link trên và bấm **Đăng ký** để tạo tài khoản học tập miễn phí (không cần xác nhận email).
2. Tại Trang chủ, tạo một **Không gian học tập** mới theo môn học bạn muốn ôn (ví dụ: *Toán Giải tích*, *Lập trình Python*, *Tiếng Anh IELTS*...).
3. Mở **Quản lý tài liệu** (ở thanh bên trái) để tải lên tài liệu **PDF, Word, Markdown, mã nguồn hoặc ảnh chụp đề bài/biểu đồ/bảng** → xác nhận duyệt tài liệu.
4. Trải nghiệm đầy đủ bộ công cụ học tập ngay trong không gian:
   - **Trò chuyện AI:** Hỏi đáp, giảng bài, giải đề thi chi tiết từng bước (chuẩn LaTeX), tóm tắt, vẽ sơ đồ tư duy hoặc xuất PDF/Word khi yêu cầu.
   - **Quiz & Thi thử:** Tạo bài trắc nghiệm, đề thi thử đa định dạng (trắc nghiệm/điền khuyết/tự luận) có AI chấm điểm & bài tập tương tác.
   - **Flashcards:** Lật thẻ 3D và ôn tập lặp lại ngắt quãng theo hộp Leitner.
   - **Lộ trình học & Ôn tập thông minh:** Lập Roadmap từng chặng, Đồ thị Kiến thức, Lập lịch AI và Ghi chú thông minh.
   - **Trung tâm học tập & Thống kê:** Theo dõi lịch học, mục tiêu học tập, dấu trang và xuất/nhập dữ liệu sao lưu JSON.

> **Lưu ý:** Backend đang chạy trên gói miễn phí Render Free nên nếu hệ thống vừa nghỉ sau 15 phút không có truy cập, lần mở/đăng nhập đầu tiên có thể mất khoảng 30–50 giây để máy chủ khởi động lại, sau đó sẽ phản hồi bình thường.

---

## 📌 Tính năng chính

### 🤖 AI Agent, Trí nhớ & Hợp đồng câu trả lời
| Tính năng | Mô tả |
|---|---|
| 🧠 **LangGraph Multi-Agent + Quá trình suy nghĩ** | Phối hợp **Planner → Solver → MAGiCore Reviewer → Self-Refine → Evaluator**; hiển thị **Quá trình suy nghĩ** (thu gọn/mở rộng, tách `<think>...</think>`) giống GPT/Claude/Gemini thay cho các nhãn tool rời và điểm Eval |
| 🎭 **5 AI Tutor Modes & Đa ngôn ngữ** | *Gia sư chuẩn, Socratic gợi mở, ELI5, Luyện thi, Phản biện* (hỗ trợ VI / EN / JA / KO / ZH) |
| 🧭 **Trí nhớ hội thoại & Xuất theo `message_id`** | Bảng `chat_messages` & `conversation_summaries` cô lập theo `(user_id, conversation_id)`, ngân sách lịch sử theo token không cắt giữa công thức, nối xác nhận ngắn (*"có, xuất ra pdf đi"*), xuất PDF trực tiếp từ tin nhắn đã lưu |
| 📎 **Tự động đọc toàn bộ Workspace & Vision OCR** | AI tự động đọc toàn bộ tài liệu đã duyệt (`APPROVED` + `READY`) trong không gian học tập đang mở; nâng cấp Vision OCR đa dạng dữ liệu (toán học/phân số LaTeX, biểu đồ, bảng, bản đồ, mã nguồn) |
| 🎯 **Intent Router, Tool Gating & Scope Guard** | Định tuyến ý định trước Planner, khóa công cụ động theo đúng yêu cầu người dùng (không tự ý tạo Flashcards/Quiz/Xuất file), lọc rò rỉ tên công cụ nội bộ và giới hạn chủ đề |
| 🔄 **Đa nhà cung cấp LLM & Tương thích Gemini 3.x** | Ollama Local, Google Gemini, Groq, OpenAI, OpenRouter, DeepSeek; xoay vòng API key, danh sách model động & tự động dự phòng |

### 🎓 Bài giảng sâu, Giải đề & Học tập thích ứng
| Tính năng | Mô tả |
|---|---|
| 📚 **Chế độ Soạn bài giảng (`LectureJob`)** | Soạn theo từng phần từ văn bản theo trang, 3 mức độ sâu (`overview`/`standard`/`deep`), kiểm chứng công thức/trích dẫn, bảng thuật ngữ `config/glossary_vi.json`, sơ đồ Mermaid/matplotlib, cache cô lập theo user |
| 🧮 **Giải đề thi & Kiểm chứng bằng máy (`ExamJob`)** | Phiên âm đề sang JSON cấu trúc, giải độc lập từng câu, kiểm chứng nghiệm phương trình / hệ / rút gọn bằng **SymPy**, xuất PDF sạch |
| 📄 **Nạp tài liệu đa định dạng + Vision OCR + Approval Gate** | Nạp **PDF, DOCX, TXT/MD, EPUB, ảnh (.png/.jpg/.webp...) và mã nguồn (.py/.ts/.sql...)**; Vision OCR + khôi phục font Symbol; phân loại AI 3 mức → Người dùng duyệt → Chunk & Vector Store (Qdrant / PostgreSQL) |
| ❓ **Quiz, Đề thi đa định dạng, Bài tập tương tác, Flashcards SRS, Roadmap, KG & BKT** | Quiz AI/thủ công + **Đề thi thử đa định dạng** (`mcq` / `fill_blank` / `essay` / `mixed`) chấm điểm & nhận xét bằng AI + **Bài tập tương tác** có lưu lịch sử & bắt buộc chọn tài liệu nguồn; Flashcard 3D + 4 mức Leitner SRS; Roadmap AI/thủ công; Knowledge Graph (Đồ thị / Danh sách + tóm tắt dễ hiểu) & BKT; **Sơ đồ tư duy SVG tương tác** (`MindmapCanvas`) |
| 📅 **Trung tâm học tập, Lịch & Mục tiêu 6 chu kỳ** | Lịch học đồng bộ phút học, thẻ đến hạn, hạn lộ trình, **AI Study Planner gom theo mục tiêu** và **Mục tiêu học tập 6 chu kỳ** (`daily`, `every_3_days`, `weekly`, `biweekly`, `monthly`, `quarterly`), hiện thông báo lịch hôm nay ngay trên Trang chủ |
| 📱 **Giao diện Responsive Mobile + Desktop & PWA** | `RightPanel` dạng drawer trượt trên `< xl`, `Sidebar` gắn trực tiếp Quản lý tài liệu, Tìm kiếm & Thông báo dùng React Portal, lịch 360px chấm màu gọn, `sw.js` an toàn và tự thử lại khi server cold start |
| 📤 **Xuất file chuẩn KaTeX** | Xuất **PDF** (chuẩn KaTeX, fallback PyMuPDF Story), **Word (.docx)**, **Excel (.xlsx)**, **CSV**, **Anki (.apkg)** + Modal xem trước PDF trong chat |

### 🛡️ Bảo mật, Chịu tải & Tối ưu Free-Tier
| Tính năng | Mô tả |
|---|---|
| ⚙️ **Hồ sơ cấu hình (`MOON_PROFILE`)** | `safe`, `recommended` & **`render_free`** (tối ưu 512 MB RAM / 0.1 CPU trong `config/profiles.json`); áp dụng bằng `scripts/apply_profile.py` |
| 🔒 **Bảo mật Production (A1–A7, S0–S10)** | Chặn khởi động production nếu tắt cờ bảo mật (`S0`), JWT `iat`/`exp` + refresh token băm **SHA-256** & phát hiện dùng lại (`S1`), khóa brute-force Redis + fallback RAM (`S6`), hạn mức chat/ngày (`S2`), giới hạn JSON body ASGI `413` (`S4`), CSP thực thi (`S5`), phản hồi `404` đồng nhất chống dò IDOR (`S7`), kiểm tra magic bytes + zip/ảnh bomb + tổng dung lượng/user (`S8`), lọc che bí mật trong log + Docker non-root, CI bảo mật `.github/workflows/security.yml` (`S10`) |
| 🚦 **Chịu tải & Render Free (B1–B7, F1–F6)** | `MemoryGuardMiddleware` (chặn 503 ở 85% RAM tránh OOM), `InlineTaskRunner` (`TASKS_INLINE=true` khi không có Celery worker), lớp lưu trữ `StorageBackend` (`local` / `s3`), Vector Store hỗ trợ cả Qdrant & PostgreSQL (Neon), Rate Limit fallback in-memory khi mất Redis, `/health` (< 5 ms), `/ready`, `/metrics/light` |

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
# Chạy toàn bộ bộ test tự động Backend (19 test suites, 109+ test cases)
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

- [docs/SETUP.md](docs/SETUP.md) — Hướng dẫn cài đặt local & Docker Compose
- [docs/DEPLOY_RENDER.md](docs/DEPLOY_RENDER.md) — Hướng dẫn triển khai miễn phí lên Render & Vercel (`render.yaml`)
- [docs/API.md](docs/API.md) — Tài liệu REST API & SSE endpoints
