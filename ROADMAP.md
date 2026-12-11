# 🗺️ Lộ trình Bảo trì, Sửa lỗi & Tối ưu Hiệu năng (100% Free-Tier) — Moon AI Study Assistant

> **Định hướng hiện tại (Feature-Freeze):** Toàn bộ tính năng sản phẩm cốt lõi của Moon đã hoàn thiện và ổn định trên nhánh `main` (Workspace-centric, LangGraph Multi-Agent + Thinking UI, RAG + Approval Gate, Quiz & Mock Exam đa định dạng, Flashcards 3D SRS, Learning Path, Adaptive Studio & Knowledge Graph, Trung tâm học tập + Lịch/Mục tiêu 6 chu kỳ, Responsive Mobile + PWA, Bảo mật A1–A7, Hồ sơ `MOON_PROFILE=render_free`, **109/109 test xanh**).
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

## 🔧 Lộ trình Sửa lỗi & Tối ưu sắp tới (Chỉ QA + Performance + Free-Tier)

### Giai đoạn 1 — Kiểm soát lỗi & Hồi quy tự động (Ưu tiên cao nhất)
- [ ] **GitHub Actions CI miễn phí (`.github/workflows/ci.yml`):** Tự động chạy `pytest` (unit + security + IDOR), `python -m compileall`, `npx tsc --noEmit`, `npm run build` cho mọi commit/PR vào `main`.
- [ ] **Kiểm thử thủ công trên điện thoại thật (iOS Safari & Android Chrome):**
  - Xác nhận bàn phím ảo & `100dvh` trên màn hình Chat, không tự zoom ô nhập, safe-area tai thỏ/Home indicator.
  - Xác nhận lật thẻ Flashcards 3D không nháy trên Safari iOS và luồng xem/tải PDF trên di động.
  - Kiểm tra thao tác cảm ứng trên Knowledge Graph (chuyển **Đồ thị / Danh sách**) và Lịch 360px.
- [ ] **Rà soát edge cases từ dữ liệu thật:**
  - Upload tệp hỏng, PDF nhiều trang scan, tệp trùng SHA-256, tên file tiếng Việt có ký tự đặc biệt.
  - Mất mạng tạm thời giữa chừng SSE stream, nhấn đúp nút Gửi / Tạo Quiz / Tạo Flashcards, và trạng thái phục hồi khi Render Free ngủ dậy (~45–60s).
  - Rà soát cảnh báo `npm audit` (`next@16.2.12 → 16.5+`, `axios`, `zod`, `katex`) và nâng cấp theo đợt có kiểm thử hồi quy UI đầy đủ.

### Giai đoạn 2 — Tối ưu Bộ nhớ & Tốc độ Backend (Giữ RSS an toàn dưới 512 MB)
- [ ] **Lazy import triệt để thư viện nặng:** Chuyển `fitz` (PyMuPDF), `sympy`, `python-docx`, `openpyxl`, `matplotlib` sang import khi cần ở các module còn import top-level → mục tiêu giảm RSS lúc khởi động từ ~220 MB xuống **< 160 MB** và giảm thời gian cold start trên Render Free.
- [ ] **Loại N+1 query & bổ sung chỉ mục DB nhẹ:**
  - Đo số query thực tế ở `/workspaces`, `/workspace/calendar`, `/workspace/notifications`, `/progress/{chat_id}`, `/adaptive/recommendations`.
  - Thêm composite index `(user_id, conversation_id, created_at)` trên `chat_messages` và `(user_id, workspace_id, deleted_at)` trên bảng tài liệu/nội dung học tập (kèm Alembic migration 2 chiều).
- [ ] **Tối ưu độ trễ luồng Chat thường (dựa trên số liệu đo P5):**
  - Đệm embedding truy vấn theo `(user_id, normalized_query)` (TTL 10 phút, giới hạn dung lượng LRU nhỏ trong Redis/RAM) để giảm thời gian gọi API embedding lặp lại ở bước `search_documents`.
  - Gộp có điều kiện `reviewer` + `refiner` cho câu hỏi đơn giản để giảm ~8–12% tổng thời gian phản hồi và tiết kiệm quota LLM Free.
- [ ] **Dọn rác định kỳ không cần Cron trả phí:** Tự động dọn file tạm trong `generated/` quá hạn (TTL 24h) và bản ghi thùng rác quá 30 ngày theo kiểu lazy-cleanup nhẹ khi người dùng thao tác (không cần Render Cron Job).

### Giai đoạn 3 — Tối ưu Tốc độ Tải trang Frontend (Mobile & Mạng yếu)
- [ ] **Giảm re-render khi stream SSE:** Bọc `React.memo` cho `MessageBubble` đã hoàn tất và gom cập nhật token SSE theo `requestAnimationFrame` để máy điện thoại cấu hình thấp không bị giật khi AI trả lời dài kèm nhiều công thức LaTeX.
- [ ] **Phân trang / tải thêm cho danh sách dài:** Áp dụng tải thêm (pagination / "Xem thêm") cho lịch sử tin nhắn dài, danh sách tài liệu lớn và danh sách Quiz/Flashcards để giảm dung lượng JSON và DOM nodes.
- [ ] **Kiểm đo Lighthouse (Mobile) trên bản deploy thật:**
  - Mục tiêu thực tế trên Free-tier (sau khi server đã thức): **Performance ≥ 85**, **LCP < 2.5s**, **CLS < 0.05**.
  - Ghi nhận số đo trước/sau vào `benchmarks/SECURITY_PERF_BASELINE.md`.

### Giai đoạn 4 — Vận hành bền vững trên Free-Tier
- [ ] **Chuyển DB miễn phí không hết hạn 30 ngày:** Dùng Neon Free hoặc Supabase Free thay cho Render Postgres Free khi triển khai lâu dài; giữ hướng dẫn `pg_dump` / `pg_restore` và JSON Backup trong [docs/DEPLOY_RENDER.md](docs/DEPLOY_RENDER.md).
- [ ] **Kiểm thử sự cố (Chaos check nhẹ cho Free-tier):**
  - Tắt Redis tạm thời → xác nhận RateLimit tự rơi về in-memory, app không trả 500.
  - Giả lập 1 key Gemini/Groq hết RPD (`429`) → xác nhận tự xoay key và auto-fallback sang provider còn lại.
  - Giả lập 10–30 kết nối đồng thời trên Render Free → xác nhận `MemoryGuard` & `LoadShedder` trả `503 + Retry-After` lịch sự, **không OOM-kill**.

---

## ❌ Những hạng mục KHÔNG nằm trong kế hoạch (Giữ gọn & 0đ chi phí)

- ❌ Không thêm tính năng sản phẩm mới (Web Search, Live Quiz Battle, Audio Podcast, Browser Extension, gửi Email SMTP/Celery Beat).
- ❌ Không dùng hạ tầng trả phí (Celery Worker riêng trên Render, Chromium headless trên server, Ollama/GPU cloud, Kubernetes).
- ❌ Không bật các kỹ thuật nghiên cứu đã đo thấy chậm hoặc không cần thiết trên Free-tier (`Cross-encoder` local, `GraphRAG-lite`, `Self-RAG` relevance grading).
