# 🌙 Moon — AI Study Assistant

> Hệ thống trợ lý học tập thích ứng đa tác tử (**LangGraph Multi-Agent**) — phân tích tài liệu đa định dạng + OCR, tìm kiếm lai **Hybrid Search (Qdrant Vector + BM25 RRF) & Reranking**, giải bài tập chi tiết từng bước theo kiến trúc **MAGiCore + Self-Refine**, hiển thị công thức toán chuẩn **LaTeX/KaTeX**, xuất file **PDF / Word / Excel / CSV / Anki**, và hệ sinh thái học tập thích ứng toàn diện.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.111+-009688?style=flat-square&logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-Multi--Agent-6D5EFC?style=flat-square)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?style=flat-square&logo=nextdotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)

---

## 📌 Tính năng chính

### 🤖 AI Agent & Kiến trúc RAG nâng cao
| Tính năng | Mô tả | Trạng thái |
|---|---|:---:|
| 🧠 **LangGraph Multi-Agent** | Phối hợp 5 tác tử: **Planner → Solver (10 tools) → MAGiCore Reviewer → Self-Refine → Evaluator** | ✅ |
| 🎭 **5 AI Tutor Modes** | Chọn nhanh chế độ gia sư ngay trong chat: *Gia sư chuẩn, Socratic gợi mở, ELI5, Luyện thi, Phản biện* | ✅ |
| 💾 **Agent Memory & Multi-language** | Ghi nhớ mục tiêu, trình độ, sở thích, phong cách học và ngôn ngữ (**VI / EN / JA / KO / ZH**) | ✅ |
| 🔍 **Hybrid Search + Reranking & Document Scope** | Kết hợp **Qdrant Vector Search + BM25 (RRF)** và Reranker đa tín hiệu, xác thực quyền qua **AgentContext** (`Toàn bộ Workspace` / `Tài liệu đã chọn` / `Toàn bộ thư viện`) + tùy chọn bật/tắt nguồn ngoài | ✅ |
| 🛡️ **Human-in-the-loop (HITL)** | Bật chế độ duyệt để xác nhận trước các hành động quan trọng của Agent ngay trong chat | ✅ |
| ⭐ **Agent Evaluation** | Tự động chấm điểm câu trả lời & tool calling (`groundedness`, `clarity`, `completeness`, `tool_accuracy`) | ✅ |
| 📐 **LaTeX / KaTeX & Streaming SSE** | Hiển thị công thức toán chuẩn sách giáo khoa, streaming gõ chữ mượt + lọc `<think>` + nút Dừng | ✅ |
| 🎙️ **Voice Interaction (STT / TTS)** | Hỏi AI bằng giọng nói (Micro) và nghe AI đọc to câu trả lời | ✅ |

### 🎓 Hệ thống học tập thích ứng & Học liệu
| Tính năng | Mô tả | Trạng thái |
|---|---|:---:|
| 📄 **Đa định dạng + OCR** | Nạp **PDF, DOCX, TXT/MD, EPUB, ảnh scan** (Tesseract OCR `vie+eng`) xử lý nền bằng Celery | ✅ |
| ❓ **Quiz & Phòng Thi thử (Mock Exam)** | Tạo đề trắc nghiệm, thi thử bấm giờ đếm ngược tự nộp, chấm điểm & phân tích câu sai | ✅ |
| 🧠 **Flashcards 3D & Leitner SRS** | Lật thẻ 3D, mẹo mnemonic, thuật toán lặp lại ngắt quãng 5 hộp Leitner | ✅ |
| 🗺️ **Interactive Roadmap** | Lộ trình 4–8 chặng, bài giảng Markdown streaming, hỏi đáp chặng (`StepChatPanel`), mở rộng kiến thức ngoài | ✅ |
| 🕸️ **Knowledge Graph** | Đồ thị khái niệm SVG tương tác trích xuất từ tài liệu, bấm từng nút để xem giải thích | ✅ |
| 🎯 **Adaptive Learning & AI Study Planner** | Phân tích điểm yếu tự đề xuất độ khó + AI tự xếp lịch học chi tiết từng ngày | ✅ |
| ✍️ **Interactive Exercises & Smart Notes** | Bài tập điền khuyết/tự luận có gợi ý từng bước + AI chấm điểm; Ghi chú LaTeX + 4 lệnh AI | ✅ |
| 📤 **Xuất file & Xem PDF trực tiếp** | Xuất **PDF, Word, Excel, CSV, Anki (`.apkg`)** và tạo file lời giải tùy chỉnh có **Modal xem PDF** ngay trong chat | ✅ |

### 🗂️ Quản lý & Trải nghiệm người dùng
| Tính năng | Mô tả | Trạng thái |
|---|---|:---:|
| 🗂️ **Study Workspaces & Document Library** | Kiến trúc **Workspace-centric**: gom tài liệu, nhiều cuộc trò chuyện, Quiz, Flashcards & tiến độ theo từng môn học; thẻ **Không gian đang học** trên Sidebar + breadcrumb trên Topbar luôn hiển thị rõ đang ở workspace nào; chia sẻ 1 tài liệu cho nhiều workspace & gỡ liên kết an toàn | ✅ |
| 👤 **Account Profile Modal** | Nhấn vào avatar ở mọi trang để xem/đổi tên hiển thị, tổng quan thống kê học tập toàn tài khoản & hồ sơ Agent Memory | ✅ |
| 🔎 **Global Search (`Ctrl + K`)** | Tìm kiếm toàn cục: Cuộc trò chuyện, Tài liệu, Quiz, Flashcards, Lộ trình, Bookmarks | ✅ |
| 🔔 **Notification Center & Calendar** | Chuông thông báo thẻ đến hạn, mục tiêu, hạn chót + Lịch học & ôn tập theo tháng | ✅ |
| 🏆 **Progress & Analytics Dashboard (6 mục P0/P1)** | **Overview**, **Quiz Performance** (xu hướng điểm, tỷ lệ đạt), **Learning Activity** (biểu đồ ngày + phân bổ hoạt động), **Learning Path Progress**, **Knowledge Mastery** (Leitner 5 hộp + từng chủ đề) & **Weakness Analysis** kèm nút hành động 1-click | ✅ |
| 🔖 **Bookmarks, Trash & Backup/Restore** | Lưu câu trả lời AI, Thùng rác khôi phục nội dung đã xóa, sao lưu & khôi phục dữ liệu JSON | ✅ |
| 📱 **Giao diện Moon Night-Sky & PWA** | Giao diện bầu trời đêm tím thống nhất, Mobile Drawer responsive, hỗ trợ cài đặt PWA | ✅ |

---

## 🏗️ Kiến trúc tổng quan

```
Người dùng (Web / Mobile PWA)
        │
        ▼
Frontend (Next.js 16 · React 19 · TypeScript · TailwindCSS v4 · KaTeX)
        │  REST API + SSE Streaming (Axios + Bearer JWT)
        ▼
Backend API (FastAPI · Python 3.11+ · Uvicorn)
        ├── /api/v1/auth          → JWT Access/Refresh Token, Profile & Account Summary
        ├── /api/v1/workspaces    → StudyWorkspace CRUD, Workspace Document Library (upload/attach/unlink), Conversations, Progress
        ├── /api/v1/documents     → Upload đa định dạng (theo workspace/chat), kích hoạt Celery Task
        ├── /api/v1/study         → LangGraph Multi-Agent (Authenticated AgentContext + SSE), Quiz, Flashcards, Summary
        ├── /api/v1/learning-path → Lộ trình học, bài giảng chặng, hỏi đáp chặng
        ├── /api/v1/progress      → Streak, StudySession, QuizAttempt, Analytics Dashboard
        ├── /api/v1/export        → PDF, Word, Excel, CSV, Anki & Custom PDF preview
        ├── /api/v1/workspace     → Memory, Global Search, Trash, Notifications, Calendar, Goals, Bookmarks, Eval, Backup
        └── /api/v1/adaptive      → Adaptive Engine, Knowledge Graph, Study Planner, Mock Exam, Exercises, Smart Notes
               │
               ├── Celery Worker ← Async: extract/OCR → chunk (page_number) → embed → Qdrant + PostgreSQL
               └── Storage & AI Layer
                       ├── PostgreSQL 16 (9 Alembic migrations · 21 ORM Models)
                       ├── Qdrant        (Vector search + BM25 Hybrid RRF)
                       ├── Redis         (Celery broker & result backend)
                       └── LLM Providers (Ollama Local / Google Gemini / OpenAI GPT)
```

---

## 📁 Tài liệu dự án

| File | Mô tả |
|---|---|
| 📄 [AI_Study_Assistant_Architecture.md](./AI_Study_Assistant_Architecture.md) | Tài liệu kiến trúc Workspace-centric & Authenticated AgentContext |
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

# 2. Khởi chạy toàn bộ dịch vụ (Backend tự động chạy Alembic migrations)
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
