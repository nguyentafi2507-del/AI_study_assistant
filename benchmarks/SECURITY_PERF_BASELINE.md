# 📊 Baseline Bảo mật, Bộ nhớ & Hiệu năng (Bước 1 — §3)

> Đo đạc trước khi gia cố bảo mật, tối ưu bộ nhớ và thêm hồ sơ `render_free`.

## 1. Bộ nhớ (RSS) & Khởi động

| Thành phần / Mốc đo | Giá trị Baseline | Ghi chú |
|---|---|---|
| `ai_study_assistant-backend-1` (Docker, idle sau khởi động) | **220.7 MiB** | Chạy 1 worker Uvicorn, chưa lazy-import một số module nặng |
| `ai_study_assistant-celery_worker-1` (Docker) | **2,722 MiB (2.72 GiB)** | Không thể chạy trên Render Free (512 MB); bắt buộc có chế độ `TASKS_INLINE=true` |
| `ai_study_assistant-frontend-1` (Docker) | **80.3 MiB** | Next.js server; nên tách sang nền tảng static/edge miễn phí để giữ 750 giờ Render cho backend |
| `postgres-1` / `redis-1` / `qdrant-1` | 51.1 MiB / 15.7 MiB / 614.8 MiB | Qdrant bắt buộc dùng Qdrant Cloud Free khi lên Render |
| Độ trễ `/` (5 lần gọi) | **3.8 – 5.6 ms** (lần đầu 32.3 ms) | Không chạm DB/Redis |
| Độ trễ `/health` (5 lần gọi) | **18.2 – 24.4 ms** | Đang chạm cả Postgres + Redis + Qdrant → dễ timeout khi cold start trên Render |
| Độ trễ `/ready` (5 lần gọi) | **16.8 – 26.0 ms** | Phù hợp cho readiness probe |

### Thư viện chiếm RAM & thời gian import lớn (đo trên Python `.venv`)

| Thư viện | +RSS | Import time | Khuyến nghị |
|---|---:|---:|---|
| Python base | 17.2 MB | — | — |
| `fastapi` | +24.4 MB | 372 ms | Bắt buộc ở startup |
| `sqlalchemy` | +15.0 MB | 416 ms | Bắt buộc ở startup |
| `sympy` | +29.4 MB | 470 ms | **Lazy import** (chỉ nạp khi giải toán) |
| `fitz` (PyMuPDF) | +24.2 MB | 55 ms | **Lazy import** (chỉ nạp khi trích xuất / xuất PDF) |
| `python-docx` | +5.2 MB | 146 ms | **Lazy import** (chỉ nạp khi xử lý `.docx`) |

## 2. Kết quả tải thử (`benchmarks/load_baseline.json` — MockLLMServer)

| Mức đồng thời | Controls OFF (unhandled error rate) | Controls ON (unhandled error rate) | Controlled 429/503 (ON) | Leaked streams |
|---:|---:|---:|---:|---:|
| 1 | 0.0% | 0.0% | 0 | 0 |
| 10 | 0.0% | 0.0% | 0 | 0 |
| 25 | 4.0% | 4.0% | 0 | 0 |
| 50 | 28.0% | 4.0% | 25 | 0 |
| 100 | 35.0% | 3.0% | 75 | 0 |

**Nhận xét:** Cơ chế `LOAD_CONTROLS_ENABLED` / `LOAD_SHEDDING_ENABLED` đã tồn tại và giảm lỗi chưa xử lý từ 35% xuống 3% ở 100 đồng thời, nhưng cần thêm **ngân sách RAM (memory guard 512 MB)**, **chế độ `TASKS_INLINE`** khi không có Celery worker, và **fallback rate-limit trong RAM** khi Redis tạm mất kết nối.

## 3. Kiểm kê Bảo mật Baseline

| Hạng mục | Hiện trạng Baseline | Mức độ rủi ro | Kế hoạch xử lý |
|---|---|---|---|
| **A1. Secret & JWT** | `APP_SECRET_KEY` / `JWT_SECRET_KEY` có giá trị mặc định yếu, chưa từ chối khởi động ở `production`; JWT chưa có claim `iat`; đăng nhập/đăng ký chưa có rate-limit riêng theo IP + tài khoản | **Cao** | Bắt buộc validate secret ≥ 32 ký tự ở `production`; thêm `iat` vào JWT; thêm auth rate-limit/lockout tạm thời |
| **A2. IDOR / Phân quyền** | Hầu hết router lọc theo `current_user.id`, `load_generated_file` ép `uuid.UUID(file_id)` và lưu theo `user_id`, nhưng chưa có bộ test ma trận IDOR tự động toàn diện | **Trung bình** | Rà soát & thêm bộ test ma trận IDOR tự động (2 user A/B trên tất cả nhóm tài nguyên) |
| **A3. Upload tệp** | Đã kiểm tra đuôi mở rộng & kích thước tối đa 50 MB, lưu tên UUID; **chưa kiểm tra magic bytes**, **chưa chống zip bomb** (DOCX/EPUB), **chưa giới hạn số trang PDF / số pixel ảnh / tổng số tệp trên user** | **Cao** | Thêm validator magic bytes + zip bomb guard + giới hạn trang PDF/pixel ảnh/quota user (cấu hình theo profile) |
| **A4. Web security & Headers** | CORS hardcode `localhost:3000`; chưa có security headers (`HSTS`, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`, `X-Frame-Options`, `CSP`); `/docs` & `/redoc` luôn bật kể cả production; rate limiter dùng `request.client.host` chưa đọc `X-Forwarded-For` an toàn | **Cao** | CORS đọc từ `CORS_ORIGINS`; thêm `SecurityHeadersMiddleware` + Next.js `headers()`; tắt `/docs` ở production; hỗ trợ proxy IP tin cậy |
| **A5. XSS Markdown/KaTeX** | `react-markdown` không bật `rehype-raw` (an toàn HTML thô), nhưng chưa cấu hình tường minh `trust: false` cho KaTeX và chưa chặn URL `javascript:` / thêm `rel="noopener noreferrer"` cho link ngoài | **Trung bình** | Siết `rehypeKatex` (`trust: false`), thêm `urlTransform` chặn `javascript:`/`vbscript:` và `a` target blank + `rel="noopener noreferrer"` |
| **A6. AI Safety & Quota** | `AgentContext` khóa `authorized_document_ids`; chưa có hạn mức chat/ngày theo user và chưa lọc ký tự điều khiển khi chèn memory/tài liệu vào prompt | **Trung bình** | Thêm per-user daily chat quota (bật ở `render_free`) & sanitize control chars |
| **A7. Secrets, Log & Deps** | `.gitignore` đã chặn `.env`; `logging.py` chưa có bộ lọc che token/password/key & `request_id`; `Dockerfile` đang chạy `root` và dùng `--reload`; `npm audit --omit=dev` báo 12 lỗ hổng (`axios`, `follow-redirects`, `zod`, `next` 16.2.12 → 16.5.1, `katex`) | **Cao** | Thêm log redaction filter + `request_id`; tối ưu `Dockerfile` non-root multi-stage; ghi nhận & xử lý phụ thuộc an toàn |

## 4. Frontend Bundle Baseline

- Build hiện tại: Next.js 16.2.12 (Turbopack), 15 routes (`/` tĩnh, `/chat/[chatId]/*` động).
- `next.config.ts`: `output: "standalone"` đang comment; chưa có `headers()` bảo mật.
- Các thành phần nặng (`KnowledgeGraphViewer`, `MockExamSection`, `InteractiveExercisesSection`, `MindmapCanvas`) đang import trực tiếp thay vì `next/dynamic`.
