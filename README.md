# 🌙 Moon — AI Study Assistant

> Hệ thống trợ lý học tập thích ứng đa tác tử (**LangGraph Multi-Agent**) theo kiến trúc **Workspace-centric & Authenticated AgentContext** — nạp tài liệu đa định dạng + OCR, phân loại & duyệt tài liệu bằng AI, tìm kiếm lai **Hybrid Search (Qdrant Vector + BM25 RRF) & Reranking**, giải bài tập từng bước theo **MAGiCore + Self-Refine**, hiển thị công thức toán chuẩn **LaTeX/KaTeX**, xuất file **PDF / Word / Excel / CSV / Anki**, và hệ sinh thái học tập thích ứng toàn diện (Quiz, Flashcards 4 mức SRS, Learning Path, Knowledge Graph).

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.111+-009688?style=flat-square&logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-Multi--Agent-6D5EFC?style=flat-square)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?style=flat-square&logo=nextdotjs&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)

---

## 📌 Tính năng chính

### 🤖 AI Agent & Kiến trúc RAG nâng cao
| Tính năng | Mô tả | Trạng thái |
|---|---|:---:|
| 🧠 **LangGraph Multi-Agent** | Phối hợp 5 tác tử: **Planner → Solver (10 tools) → MAGiCore Reviewer → Self-Refine → Evaluator** | ✅ |
| 🎭 **5 AI Tutor Modes** | Chuyển linh hoạt ngay trong cùng phiên chat: *Gia sư chuẩn, Socratic gợi mở, ELI5, Luyện thi, Phản biện* (ảnh hưởng trực tiếp từng lượt trả lời) | ✅ |
| 💾 **Agent Memory & Multi-language** | Ghi nhớ mục tiêu, trình độ, sở thích, phong cách học và ngôn ngữ (**VI / EN / JA / KO / ZH**) | ✅ |
| 🔍 **Hybrid Search + Reranking & Document Scope** | Kết hợp **Qdrant Vector + BM25 (RRF)** và Reranker đa tín hiệu; xác thực quyền qua **AgentContext** (`Toàn bộ Workspace` / `Tài liệu đã chọn (@)` / `Toàn bộ thư viện`) + tùy chọn bật/tắt nguồn ngoài | ✅ |
| 🛡️ **Human-in-the-loop (HITL)** | Bật chế độ duyệt để xác nhận trước các hành động nhạy cảm của Agent ngay trong chat | ✅ |
| ⭐ **Agent Evaluation** | Tự động chấm điểm câu trả lời & tool calling (`groundedness`, `clarity`, `completeness`, `tool_accuracy`) | ✅ |
| 📐 **LaTeX / KaTeX & Streaming SSE** | Hiển thị công thức toán chuẩn sách giáo khoa, streaming mượt + lọc `<think>` + nút Dừng | ✅ |
| 🎙️ **Voice Interaction (STT / TTS)** | Hỏi AI bằng giọng nói (Micro có chỉ báo trạng thái bật/tắt rõ ràng) và nghe AI đọc to câu trả lời | ✅ |

### 🎓 Hệ thống học tập thích ứng & Học liệu
| Tính năng | Mô tả | Trạng thái |
|---|---|:---:|
| 📄 **Đa định dạng + OCR + AI Classification** | Nạp **PDF, DOCX, TXT/MD, EPUB, ảnh scan** (Tesseract OCR `vie+eng`) qua quy trình 2 giai đoạn: *Phân loại mức độ liên quan (RELEVANT / POSSIBLY_RELEVANT / IRRELEVANT + gợi ý Workspace)* → *Người dùng duyệt* → *Chunking & Qdrant*; chặn tuyệt đối AI đọc tài liệu chưa duyệt | ✅ |
| ❓ **Quiz (AI & Thủ công) + Mock Exam** | Tạo đề bằng AI hoặc **tự tạo thủ công** (`MCQ` & Đúng/Sai `TRUE_FALSE`), đánh dấu **Xem lại (Flag)** từng câu, bấm giờ thi thử, chấm điểm & **tạo Flashcards 1-click từ các câu trả lời sai** | ✅ |
| 🧠 **Flashcards 3D & Leitner SRS 4 mức** | Tạo bằng AI hoặc **tự tạo thủ công**, thêm/sửa/xóa từng thẻ inline, lật thẻ 3D, **chế độ học** (*Tất cả / Chỉ thẻ đến hạn / Xáo trộn*), và **4 mức đánh giá SRS** (*Không nhớ / Khó nhớ / Nhớ được / Nhớ rất tốt*) ánh xạ 5 hộp Leitner | ✅ |
| 🗺️ **Interactive Roadmap (AI & Thủ công)** | Tạo lộ trình bằng AI hoặc **tự tạo thủ công**, thêm/sửa/xóa chặng inline (tự đánh số lại, giữ nguyên tiến độ), nhãn trạng thái (*Hoàn thành / Đang học / Sắp tới*), bài giảng Markdown streaming & hỏi đáp chặng (`StepChatPanel`) | ✅ |
| 🕸️ **Knowledge Graph tương tác** | Đồ thị khái niệm SVG phân tầng tự mở rộng không gian khi nhiều kiến thức, cô lập theo Workspace (Zoom/Pan, Filter, Search, Highlight Prerequisites & Related, Node Details) | ✅ |
| 🎯 **Adaptive Learning & AI Study Planner** | Phân tích điểm yếu tự đề xuất độ khó + AI tự xếp lịch học chi tiết từng ngày | ✅ |
| ✍️ **Interactive Exercises & Smart Notes** | Bài tập điền khuyết/tự luận có gợi ý từng bước + AI chấm điểm; Ghi chú LaTeX + 4 lệnh AI | ✅ |
| 📤 **Xuất file & Xem PDF trực tiếp** | Xuất **PDF, Word, Excel, CSV, Anki (`.apkg`)** và tạo file lời giải tùy chỉnh có **Modal xem PDF** ngay trong chat | ✅ |

### 🗂️ Kiến trúc Workspace-First & Trải nghiệm người dùng
| Tính năng | Mô tả | Trạng thái |
|---|---|:---:|
| 🗂️ **Study Workspaces & Trạng thái bền vững** | Lưu giữ không gian học tập đang mở (`workspaceStore`), chỉ thoát khi bấm **Thoát không gian**. Trang chủ hiển thị gọn **Các không gian học tập của bạn** (kèm tóm tắt tài liệu/phiên/tiến độ) và khóa thao tác bên trong khi chưa vào không gian | ✅ |
| 🧭 **Sidebar thông minh theo ngữ cảnh** | Khi đang trong Workspace: hiển thị tên & trạng thái không gian + chỉ liệt kê các phiên của không gian đó. Khi thoát Workspace: hiển thị **Các phiên gần đây** (kèm tên không gian & menu 3 chấm sửa/xóa) | ✅ |
| 👤 **Account Profile Modal** | Nhấn vào avatar ở mọi trang để xem/đổi tên hiển thị, tổng quan học tập toàn tài khoản & hồ sơ Agent Memory | ✅ |
| 🔎 **Global Search (`Ctrl + K`)** | Tìm kiếm toàn cục: Cuộc trò chuyện, Tài liệu, Quiz, Flashcards, Lộ trình, Bookmarks | ✅ |
| 🔔 **Notification Center & Calendar** | Chuông thông báo thẻ đến hạn, mục tiêu, hạn chót + Lịch học & ôn tập theo tháng | ✅ |
| 🏆 **Progress & Analytics Dashboard (6 mục)** | **Overview**, **Quiz Performance**, **Learning Activity**, **Learning Path Progress**, **Knowledge Mastery** (Leitner 5 hộp) & **Weakness Analysis** kèm nút hành động 1-click | ✅ |
| 🔖 **Bookmarks, Trash & Backup/Restore** | Lưu câu trả lời AI, Thùng rác khôi phục nội dung đã xóa (`deleted_at`), sao lưu & khôi phục dữ liệu JSON | ✅ |
| 📱 **Giao diện Moon Night-Sky & PWA** | Giao diện bầu trời đêm tím thống nhất, Mobile Drawer responsive, hỗ trợ cài đặt PWA | ✅ |

---

## 🏗️ Kiến trúc tổng quan

```
Người dùng (Web / Mobile PWA)
        │
        ▼
Frontend (Next.js 16 · React 19 · TypeScript · TailwindCSS v4 · Zustand · React Query · KaTeX)
        │  REST API + SSE Streaming (Axios + Bearer JWT)
        ▼
Backend API (FastAPI · Python 3.11+ · Uvicorn)
        ├── /api/v1/auth          → JWT Access/Refresh Token, Profile & Account Summary
        ├── /api/v1/workspaces    → StudyWorkspace CRUD, Workspace Document Library (upload/attach/unlink), Conversations, Progress
        ├── /api/v1/documents     → Upload đa định dạng, phân loại AI & Duyệt/Từ chối/Thử lại, Celery Task 2 giai đoạn
        ├── /api/v1/study         → LangGraph Multi-Agent (AgentContext + SSE), Quiz (AI/Manual), Flashcards (AI/Manual/From-Mistakes/CRUD/4-level SRS), Summary
        ├── /api/v1/learning-path → Lộ trình học (AI/Manual), CRUD chặng, bài giảng stream, hỏi đáp chặng
        ├── /api/v1/progress      → Streak, StudySession, QuizAttempt, Analytics Dashboard 6 phân khu
        ├── /api/v1/export        → PDF, Word, Excel, CSV, Anki & Custom PDF inline preview
        ├── /api/v1/workspace     → Memory, Global Search, Trash, Notifications, Calendar, Goals, Bookmarks, Eval, Backup/Restore
        └── /api/v1/adaptive      → Adaptive Engine, Knowledge Graph, Study Planner, Mock Exam, Exercises, Smart Notes
               │
               ├── Celery Worker ← Giai đoạn 1: Extract/OCR → AI Classify | Giai đoạn 2 (sau khi duyệt): Chunk → Embed → Qdrant + PostgreSQL
               └── Storage & AI Layer
                       ├── PostgreSQL 16 (10 Alembic migrations · 21 ORM Models)
                       ├── Qdrant        (Vector search + BM25 Hybrid RRF)
                       ├── Redis         (Celery broker & result backend)
                       └── LLM Providers (Ollama Local / Google Gemini / OpenAI GPT)
```

---

## 🧪 Kiểm thử tự động

Dự án đi kèm **4 bộ kiểm thử Pytest (13 test cases)** tại `backend/tests/`:
- `test_workspace_architecture.py` — Cô lập dữ liệu giữa user/workspace, chia sẻ & gỡ tài liệu an toàn, phân giải phạm vi `AgentContext`.
- `test_document_classification.py` — Phân loại tài liệu 3 mức (`RELEVANT` / `POSSIBLY_RELEVANT` / `IRRELEVANT`), duyệt/từ chối/thử lại & chặn truy xuất tài liệu chưa duyệt.
- `test_study_manual_and_srs.py` — Tự tạo Quiz (`MCQ` & `TRUE_FALSE`), tạo Flashcards từ câu sai, CRUD từng thẻ, thuật toán Leitner SRS 4 mức, tạo & CRUD/re-index chặng Learning Path.
- `test_e2e_and_benchmark.py` — Kiểm thử luồng E2E các tính năng cốt lõi, cascade delete và benchmark hiệu năng.

```bash
cd backend
pytest tests/ -v
```

---

## 📁 Tài liệu dự án

| File | Mô tả |
|---|---|
| 📄 [STRUCTURE.md](./STRUCTURE.md) | Cấu trúc cây thư mục chi tiết toàn bộ dự án |
| 🔄 [WORKFLOW.md](./WORKFLOW.md) | Luồng hoạt động chi tiết End-to-End của toàn hệ thống |
| 🗺️ [ROADMAP.md](./ROADMAP.md) | Lộ trình phát triển & các mốc đã hoàn thành / kế tiếp |
| 🚀 [docs/SETUP.md](./docs/SETUP.md) | Hướng dẫn cài đặt & chạy ứng dụng (Docker & Local) |
| 🔌 [docs/API.md](./docs/API.md) | Đặc tả đầy đủ các REST API & SSE endpoints |
| 🤝 [docs/CONTRIBUTING.md](./docs/CONTRIBUTING.md) | Hướng dẫn đóng góp mã nguồn |

---

## 🚀 Khởi động nhanh

```bash
# 1. Tạo file biến môi trường
cp .env.example .env
# Điền LLM_PROVIDER (ollama | gemini | openai) và API key tương ứng trong .env

# 2. Khởi chạy toàn bộ dịch vụ (Backend tự động chạy 10 Alembic migrations)
docker compose up --build

# 3. Truy cập
#   Web App (Moon): http://localhost:3000
#   Backend API   : http://localhost:8000
#   Swagger Docs  : http://localhost:8000/docs
```

Xem hướng dẫn chi tiết tại [docs/SETUP.md](./docs/SETUP.md).

---

## 📄 License

[MIT License](./LICENSE)
