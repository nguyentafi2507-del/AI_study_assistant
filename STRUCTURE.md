# 📁 Cấu trúc thư mục — Moon (AI Study Assistant)

> Cập nhật đồng bộ theo mã nguồn hiện tại (**Workspace-First UX · Authenticated AgentContext · Approval Gate · LangGraph Multi-Agent + Thinking Process UI · Memory/Export M1–M4 · Lecture Mode + Quality/Diagrams/Cache · Attachment/Vision Consent · Exam Solver + SymPy · Answer Contract + Leak Filter · Scope Guard · Load Resilience & Profiles**).

---

## 🗂️ Cây thư mục gốc

```
AI_study_assistant/
├── .env / .env.example          # Biến môi trường & hồ sơ cấu hình MOON_PROFILE (safe | recommended | render_free)
├── docker-compose.yml           # Backend, Celery Worker (queues: celery,ingest,lecture), Frontend, PostgreSQL 16, Redis, Qdrant
├── render.yaml                  # Render Blueprint triển khai Backend trên Render Free (512 MB RAM)
├── README.md                    # Tổng quan dự án, tính năng & khởi động nhanh
├── STRUCTURE.md                 # Tài liệu này — bản đồ cấu trúc chi tiết toàn dự án
├── WORKFLOW.md                  # Các luồng hoạt động End-to-End
├── ROADMAP.md                   # Lộ trình phát triển & đề xuất tối ưu có số đo
├── PROGRESS.md                  # Nhật ký tiến độ & quyết định kỹ thuật theo từng đợt
├── config/
│   ├── glossary_vi.json         # Bảng thuật ngữ chuẩn tiếng Việt, tên riêng cấm dịch & luật mâu thuẫn (E2/L5)
│   └── profiles.json            # Định nghĩa hồ sơ MOON_PROFILE (`safe` | `recommended` | `render_free`) kèm lý do từng cờ
├── scripts/
│   ├── apply_profile.py         # Xem khác biệt & áp dụng MOON_PROFILE vào `.env`
│   └── seed_demo_accounts.py    # Tạo tài khoản mẫu đầy đủ dữ liệu để kiểm thử toàn bộ tính năng
├── tools/                       # Công cụ chẩn đoán chỉ-đọc (ẩn nội dung mặc định)
│   ├── diagnose_rag.py          # Chẩn đoán 5 tầng RAG
│   ├── diagnose_history.py      # M0: Chẩn đoán trí nhớ hội thoại & tái hiện kịch bản
│   └── diagnose_attachment.py   # Phần A: Chẩn đoán 7 bước cho tệp đính kèm
├── benchmarks/                  # Bộ benchmark & báo cáo thực nghiệm
│   ├── dataset.json             # 199 chunks / 36 câu hỏi RAG offline
│   ├── run_benchmark.py         # Runner benchmark RAG
│   ├── run_lecture_perf.py      # P0–P5: Đo hiệu năng bài giảng & phân bổ node chat
│   ├── run_load_bench.py        # F0/T5: Kiểm tra tải 1→100 đồng thời trên MockLLMServer
│   ├── mock_llm/server.py       # Máy chủ LLM giả hỗ trợ stream + tiêm 429/5xx/timeout
│   ├── SECURITY_PERF_BASELINE.md# Baseline bảo mật, RAM & hiệu năng trước tối ưu Render Free
│   └── *_REPORT.md              # Báo cáo đo đạc qua từng giai đoạn
├── backend/                     # Python FastAPI · LangGraph · Hybrid RAG · Celery/InlineTasks · SymPy
├── frontend/                    # Next.js 16 (React 19) · Moon Night-Sky · KaTeX · Thinking UI · Responsive Mobile PWA
├── docs/                        # Tài liệu kỹ thuật (SETUP.md, DEPLOY_RENDER.md, API.md, CONTRIBUTING.md)
├── infra/                       # Cấu hình Nginx reverse proxy
└── uploads/                     # File upload & file AI sinh (`uploads/generated/<user_id>/`)
```

---

## 🐍 Backend (`backend/`)

```
backend/
├── alembic/versions/            # 13 Alembic migrations
│   ├── 6dfd40c94d57_init.py
│   ├── ...
│   ├── j0f7b4c28a96_bkt_concept_mastery.py         # BKT concept_mastery & bkt_daily_item_logs
│   ├── k1a8c5d39b07_lecture_jobs.py                # Bảng lecture_jobs (Chế độ Soạn bài giảng)
│   ├── l2b9d6e40c18_chat_messages_and_memory.py    # Bảng chat_messages, conversation_summaries & depth/cancelled
│   └── m3c0e7f51d29_vision_consent_scope_feedback_exam.py # vision_consents, scope_feedbacks, exam_jobs & composite index
├── tests/                       # 19 bộ kiểm thử Pytest (109+ test cases)
│   ├── test_workspace_architecture.py
│   ├── test_document_classification.py
│   ├── test_study_manual_and_srs.py
│   ├── test_e2e_and_benchmark.py
│   ├── test_research_flags_and_benchmark.py
│   ├── test_lost_in_the_middle.py
│   ├── test_bkt_mastery.py
│   ├── test_grounding_check.py
│   ├── test_prompt_stats.py
│   ├── test_diagnose_rag.py
│   ├── test_model_selector_and_keys.py
│   ├── test_models_and_gemini_compat.py
│   ├── test_output_integrity_and_pdf.py
│   ├── test_lecture_mode.py
│   ├── test_memory_lecture_speed.py                # Phần M, E, L, G, P, T & ThinkSplitter
│   ├── test_attach_scope_load.py                   # Phần 0.5, A, B, C, D, E, F & T1–T5
│   ├── test_study_center_improvements.py           # Trung tâm học tập P1–P6 & chu kỳ mục tiêu
│   ├── test_workspace_full_audit.py                # Mock Exam đa định dạng, Exercises & Smart Notes
│   └── test_security_and_render_free.py            # Bảo mật A1–A7, MemoryGuard, InlineTaskRunner & render_free
└── app/
    ├── main.py                  # FastAPI entrypoint, lifespan (secret check), CORS, /health (<5ms), /ready, /metrics/light
    ├── config.py                # Pydantic Settings + MOON_PROFILE validator (safe | recommended | render_free)
    ├── core/
    │   ├── database.py          # Async SQLAlchemy Engine (pool_size, max_overflow, pool_timeout, pool_recycle, statement_timeout)
    │   ├── document_extractor.py# PyMuPDF (+ E1 Symbol fix), OCR Tesseract, DOCX, TXT/MD, EPUB
    │   ├── symbol_font_fix.py   # E1: Khôi phục ký hiệu Hy Lạp chỉ trong span font Symbol/CMMI/CMSY
    │   ├── upload_guard.py      # A3: Kiểm tra magic bytes, chống zip bomb, giới hạn trang PDF & pixel ảnh
    │   ├── storage.py           # B5: Lớp trừu tượng lưu trữ (LocalStorage mặc định | S3Storage cho R2/S3/B2)
    │   ├── inline_tasks.py      # B2: Chạy tác vụ nền nội tuyến có giới hạn (semaphore + queue + timeout) khi không có Celery
    │   ├── load_resilience.py   # F1–F6: TokenBucket, CircuitBreaker, OllamaSemaphore, StreamGuard, Idempotency, LoadShedder
    │   └── security.py / middleware.py / exceptions.py / logging.py / sse.py
    ├── ai/
    │   ├── factory.py / key_pool.py / model_capabilities.py (supports_tools, supports_vision, supports_file_input)
    │   ├── gemini_provider.py / openai_provider.py / ollama_provider.py
    │   ├── output_integrity.py  # B1: Phát hiện cụt & tự viết tiếp
    │   ├── stream_utils.py      # ThinkStripper & ThinkSplitter (tách <think> cho UI Quá trình suy nghĩ)
    │   ├── retrieval.py / grounding_check.py / prompt_stats.py / vector_store.py / embeddings.py
    │   └── agent/
    │       ├── context.py       # Authenticated AgentContext (user_id, workspace_id, authorized_document_ids)
    │       ├── graph.py         # LangGraph Multi-Agent (Planner/Solver/Tools/Reviewer/Refiner/Evaluator + Thinking SSE)
    │       └── tools.py         # 10–12 tools (gồm list_recent_messages & export_message_as_document)
    ├── models/                  # 28 SQLAlchemy ORM Models (User, Document, Quiz, Flashcard, Workspace, ChatMessage, ConversationSummary, LectureJob, ExamJob, VisionConsent, ScopeFeedback, ConceptMastery...)
    ├── api/v1/                  # 11 routers: auth, workspaces, documents, study, lecture, llm, learning_path, progress, export, workspace, adaptive
    ├── services/
    │   ├── chat_memory_service.py    # M1–M4: Token budget, rolling summary, pending_offer, export by message_id
    │   ├── attachment_service.py     # B1–B5: Trạng thái `@tệp` tất định, use-once, vision resize/consent, OCR scorer
    │   ├── exam_solver_service.py    # Phần C: Phiên âm đề JSON, giải độc lập, kiểm chứng SymPy, ghép PDF
    │   ├── answer_contract.py        # Phần D: Intent Router 10 ý định, Leak Filter D4, lỗi thân thiện D5
    │   ├── scope_guard.py            # Phần E: Scope Guard 4 bước ít LLM, fail-open & scope_feedback
    │   ├── lecture_service.py        # Chế độ soạn bài giảng (C1–C5 + L + G + P1–P6)
    │   ├── lecture_quality.py / lecture_glossary.py / lecture_diagrams.py / lecture_cache.py
    │   ├── export_service.py         # Xuất PDF (Chromium/Edge + KaTeX, fallback PyMuPDF Story), DOCX, XLSX, CSV, Anki
    │   └── document_classifier.py / document_service.py / bkt_service.py / workspace_service.py / ai_service.py / ...
    └── tasks/
        ├── celery_app.py        # Queues: ingest, lecture; acks_late=True; prefetch=1; soft/hard time limit
        ├── document_tasks.py    # Pipeline nạp tài liệu 2 giai đoạn
        └── lecture_tasks.py     # Tác vụ nền soạn bài giảng (hỗ trợ resume, depth, user cache, cancel)
```

---

## 💻 Frontend (`frontend/src/`)

```
frontend/src/
├── app/(dashboard)/             # Trang chủ Workspaces, Chat, Quiz, Flashcards, Learning Path, Progress, Adaptive
├── components/
│   ├── chat/
│   │   ├── ChatWindow.tsx       # Khung chat, chọn Model AI, Document Scope, Tutor Mode
│   │   ├── ChatInput.tsx        # Nhập tin nhắn (AI tự đọc toàn bộ tài liệu Workspace), Voice STT, HITL toggle, safe-area
│   │   ├── MessageList.tsx      # Danh sách tin nhắn & trạng thái stream (content + thinking)
│   │   └── MessageBubble.tsx    # Khối Quá trình suy nghĩ, Markdown/KaTeX (XSS safe), Artifacts & PDF Modal fullscreen mobile
│   ├── workspace/               # 4 tab tinh gọn của Trung tâm học tập (/workspace, lazy load)
│   │   ├── CalendarGoalsTab.tsx # Lịch học 360px-safe (đầu tuần T2) & Mục tiêu học tập 6 chu kỳ tự gắn vào lịch
│   │   ├── BookmarksTab.tsx     # Đánh dấu (chống trùng, kiểm tra conversation_exists)
│   │   ├── MemoryTab.tsx        # Bộ nhớ AI & Ngôn ngữ mặc định
│   │   └── DataManagementTab.tsx# Thùng rác (xác nhận xóa vĩnh viễn) & Sao lưu/Khôi phục JSON
│   ├── layout/                  # Sidebar (drawer mobile 40x40), WorkspaceTopbar, RightPanel (xl sidebar / mobile drawer), GlobalUtilities (Portal z-[120])
│   └── study/                   # Markdown (KaTeX + table scroll), MindmapCanvas (SVG), KnowledgeGraphViewer (Đồ thị/Danh sách), MockExamSection (đa định dạng), InteractiveExercisesSection, ExportMenu
├── hooks/                       # useChat (SSE thinking/token/sources/artifacts), useDocuments, useStudy, useWorkspace...
└── store/                       # chatStore (lưu thinking/thinkingDurationMs/groundingNote), streamStore, workspaceStore
```
