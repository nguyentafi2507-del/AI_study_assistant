# 🗺️ Lộ trình Bảo trì, Sửa lỗi & Tối ưu Hiệu năng (100% Free-Tier) — Moon AI Study Assistant

> **Định hướng hiện tại (Feature-Freeze):** Toàn bộ tính năng sản phẩm cốt lõi, tối ưu bảo mật **S0–S10**, chuẩn hóa chế độ gia sư & phạm vi **B0–B10**, và tối ưu hiệu năng Free-Tier của Moon đã hoàn thiện trên nhánh `main` (**152/152 test xanh**, `npm audit --omit=dev` 0 critical/high, `Next.js 16.5.1`).
>
> **Từ giai đoạn này trở đi:** **KHÔNG thêm tính năng sản phẩm mới.** Mọi công việc chỉ tập trung vào **2 mục tiêu**:
> 1. **Săn & vá lỗi ẩn (Stability & QA)** — đảm bảo mọi luồng chạy mượt trên cả Desktop & Mobile.
> 2. **Tối ưu hiệu năng & tài nguyên cho hạ tầng 100% miễn phí (Free-Tier Performance)** — giữ RAM < 512 MB, độ trễ thấp, không tốn chi phí duy trì về sau.

---

## 🧭 Kiến trúc triển khai 100% Miễn phí (Bền vững lâu dài)

Toàn bộ lộ trình tối ưu bên dưới được thiết kế xoay quanh **ngân sách \$0/tháng** (không phụ thuộc gói trả phí):

| Thành phần | Dịch vụ Free khuyến nghị | Giới hạn Free cần bám sát | Chiến lược trong Moon |
|---|---|---|---|
| **Backend API** | **Render Web Service Free** | 512 MB RAM · ~0.1 CPU · tự ngủ sau 15 phút · 750 giờ/tháng | 1 worker Uvicorn, `MOON_PROFILE=render_free`, `TASKS_INLINE=true`, `MemoryGuardMiddleware` (chặn 503 ở 85% RAM), `/health` < 5 ms |
| **Frontend Web/PWA** | **Vercel Hobby** hoặc **Cloudflare Pages** | Miễn phí CDN + băng thông lớn | Tách hẳn khỏi Render để giữ trọn 750 giờ/tháng cho Backend; dynamic import thành phần nặng; auto-retry khi Backend cold start |
| **PostgreSQL** | **Neon Free** hoặc **Supabase Free** *(ưu tiên hơn Render Postgres Free hết hạn sau 30 ngày)* | ~500 MB storage · giới hạn kết nối đồng thời | `DB_POOL_SIZE=3`, `DB_MAX_OVERFLOW=2`, `DB_STATEMENT_TIMEOUT_MS=15000`, sao lưu JSON định kỳ qua `/workspace?tab=backup` |
| **Redis (Cache/Rate limit)** | **Render Key Value Free** hoặc **Upstash Redis Free** | 25 MB RAM / giới hạn lệnh/ngày | Chỉ làm cache TTL ngắn & rate limit; **không lưu trạng thái quan trọng**; mất Redis tự động rơi về in-memory fallback |
| **Vector DB** | **Qdrant Cloud Free** | 1 GB RAM/storage | Cô lập theo `(user_id, workspace_id)`, chỉ index tài liệu đã `APPROVED`, xóa vector sạch khi purge thùng rác |
| **Lưu trữ tệp** | **Cloudflare R2 Free** *(ưu tiên vì 0đ phí egress)* | 10 GB storage | `STORAGE_BACKEND=s3` (file upload & file PDF xuất ra không phụ thuộc đĩa ephemeral của Render) |
| **LLM & Embedding** | **Gemini API Free · Groq Free · OpenRouter Free** | RPM/RPD theo từng key | Xoay vòng 3 key/provider (`key_pool.py`), `LLM_AUTO_FALLBACK`, `CircuitBreaker`, hạn mức `DAILY_CHAT_LIMIT_PER_USER=60` |
| **CI/CD kiểm thử** | **GitHub Actions Free** | 2.000 phút/tháng (public repo miễn phí không giới hạn) | Tự động chạy `pytest` + `tsc --noEmit` + `next build` trước khi merge vào `main` |

---

## ✅ Nền tảng đã hoàn thành trên `main`

- [x] **Đợt 1–2 (Core AI, Lecture & Memory):** LangGraph Multi-Agent + Thinking UI, Gemini 3.x compat, xuất PDF chuẩn KaTeX (fallback PyMuPDF Story), Lecture Mode, Symbol Font Fix, `chat_messages` & `conversation_summaries`.
- [x] **Đợt 3 (Scope, Exam Solver & Load Controls):** Hồ sơ `MOON_PROFILE`, Exam Solver kiểm chứng SymPy, Intent Router + Answer Leak Filter, Scope Guard, TokenBucket / CircuitBreaker / StreamGuard / Idempotency.
- [x] **Đợt 4 (Workspace UX, Mobile, Bảo mật & Render Free):** Tự động đọc toàn bộ tài liệu Workspace, `MindmapCanvas` SVG, Mock Exam đa định dạng + AI chấm, Interactive Exercises chấm công bằng, Lịch & Mục tiêu 6 chu kỳ, Mobile Responsive + PWA + Portal overlays, Bảo mật A1–A7, `MemoryGuardMiddleware`, `InlineTaskRunner`, `StorageBackend` (`local`/`s3`), `render.yaml`, `docs/DEPLOY_RENDER.md`, **109/109 test xanh**.

---

## 🔧 Lộ trình Sửa lỗi & Tối ưu (QA + Performance + 100% Free-Tier)

### Giai đoạn 1 — Kiểm soát lỗi & Hồi quy tự động (Ưu tiên cao nhất)
- [x] **GitHub Actions CI miễn phí ([.github/workflows/ci.yml](.github/workflows/ci.yml) & [.github/workflows/security.yml](.github/workflows/security.yml)):** Tự động chạy `pytest` (unit + security + IDOR + chaos), `python -m compileall`, `pip-audit`, `npm audit --omit=dev`, `npx tsc --noEmit`, `npm run build`, `gitleaks` cho mọi commit/PR vào `main`.
- [x] **Rà soát edge cases & cập nhật phụ thuộc:**
  - Đã nâng `next` & `eslint-config-next` lên `16.5.1`, vá `axios`/`zod`/`postcss`/`sharp`/`source-map-js` (`npm audit --omit=dev`: **0 critical / 0 high / 0 moderate**), nâng `pip` lên `26.3.1`.
  - Đã bổ sung kiểm thử hồi quy cho tệp hỏng, zip-slip `.docx`, tên file tiếng Việt ký tự đặc biệt, nhấn đúp gửi tin nhắn (`IdempotencyGuard`) trong `backend/tests/test_roadmap_perf_and_chaos.py`.
- [ ] **Kiểm thử thủ công trên điện thoại thật (iOS Safari & Android Chrome — cần thực hiện sau khi deploy):**
  - Xác nhận bàn phím ảo & `100dvh`, lật thẻ Flashcards 3D trên Safari iOS, Modal xem PDF `blob:` dưới CSP thực thi, Knowledge Graph (Đồ thị/Danh sách) và Lịch 360px.

### Giai đoạn 2 — Tối ưu Bộ nhớ & Tốc độ Backend (Giữ RSS an toàn dưới 512 MB)
- [x] **Lazy import thư viện nặng:** Chuyển `fitz` (PyMuPDF) trong `pdf_extractor.py` & `document_extractor.py` sang lazy import để giảm RSS lúc khởi động và rút ngắn cold start trên Render Free.
- [x] **Composite index DB nhẹ (kèm migration 2 chiều):** Thêm migration `n4d1f8a62e30_perf_composite_indexes.py` tạo composite index trên `chat_messages (user_id, conversation_id, created_at)`, `documents (user_id, deleted_at)`, `quizzes (user_id, workspace_id, deleted_at)`, `flashcard_sets (user_id, workspace_id, deleted_at)`.
- [x] **Tối ưu độ trễ luồng Chat:**
  - Thêm LRU cache truy vấn embedding (`embeddings.py`, TTL 10 phút, tối đa 256 mục) tránh gọi lặp API embedding.
  - Thêm truy xuất trước (`RETRIEVAL_FIRST_ENABLED`) và bỏ node Planner cho hỏi đáp thông thường (`SKIP_PLANNER_SIMPLE_CHAT_ENABLED`) giúp giảm 1 vòng gọi LLM.
- [x] **Dọn rác định kỳ không cần Cron trả phí:** Thêm `cleanup_expired_generated_files()` (lazy-cleanup tự động xóa file tạm `generated/` quá 24h, throttle 1 lần/giờ) trong `export_service.py`.

### Giai đoạn 3 — Tối ưu Tốc độ Tải trang Frontend (Mobile & Mạng yếu)
- [x] **Giảm re-render khi stream SSE:** Bọc `React.memo` cho `MessageBubble` kết hợp bộ đệm stream theo nhịp `TICK_MS` trong `useChat.ts`.
- [x] **Phân trang / tải thêm cho danh sách tin nhắn dài:** `MessageList.tsx` hiển thị 30 tin nhắn gần nhất kèm nút *"Xem thêm tin nhắn cũ hơn"* để giảm số DOM node trên di động.
- [ ] **Kiểm đo Lighthouse (Mobile) trên bản deploy thật (cần chạy trên URL Vercel/Render sau khi deploy):** Mục tiêu **Performance ≥ 85**, **LCP < 2.5s**, **CLS < 0.05**.

### Giai đoạn 4 — Vận hành bền vững trên Free-Tier
- [x] **Tài liệu chuyển DB miễn phí dài hạn (Neon/Supabase) & sao lưu:** Đã cập nhật đầy đủ trong [docs/DEPLOY_RENDER.md](docs/DEPLOY_RENDER.md).
- [x] **Kiểm thử sự cố (Chaos check tự động — `test_roadmap_perf_and_chaos.py`):**
  - Redis chết → `RateLimitMiddleware` & `AuthRateLimiter` rơi về in-memory, **0 lỗi 500**.
  - Key Gemini/Groq dính `429` → `key_pool.py` tự xoay key sang key kế tiếp.
  - Quá tải RAM / luồng đồng thời → `MemoryGuardMiddleware` & `StreamConcurrencyGuard` trả `503`/`429` + `Retry-After` lịch sự trong khi `/health` vẫn `200 OK`.

---

## ❌ Những hạng mục KHÔNG nằm trong kế hoạch (Giữ gọn & 0đ chi phí)

- ❌ Không thêm tính năng sản phẩm mới (Web Search, Live Quiz Battle, Audio Podcast, Browser Extension, gửi Email SMTP/Celery Beat).
- ❌ Không dùng hạ tầng trả phí (Celery Worker riêng trên Render, Chromium headless trên server, Ollama/GPU cloud, Kubernetes).
- ❌ Không bật các kỹ thuật nghiên cứu đã đo thấy chậm hoặc không cần thiết trên Free-tier (`Cross-encoder` local, `GraphRAG-lite`, `Self-RAG` relevance grading).
