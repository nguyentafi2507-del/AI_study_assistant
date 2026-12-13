# 🚀 Hướng dẫn triển khai Moon lên Render Free

> Tài liệu này mô tả cách chạy **Moon (AI Study Assistant)** an toàn, ổn định và không hết RAM trong giới hạn **Render Free** (512 MB RAM, ~0.1 CPU, tự ngủ sau 15 phút, đĩa tạm ephemeral, không có Celery Background Worker riêng).

## 1. Kỳ vọng thực tế & Công suất trên Render Free

- **Mục tiêu:** Phù hợp demo, bảo vệ đồ án, hoặc thử nghiệm với **2–6 người dùng đồng thời** (tối đa `MAX_CONCURRENT_STREAMS_GLOBAL=6`, `1` luồng SSE/người dùng).
- **Suy giảm có kiểm soát:** Khi vượt ngưỡng RAM (`85%` của 512 MB ≈ `435 MB`) hoặc quá tải luồng SSE/hàng đợi tác vụ nền, backend trả `503 Service Unavailable` / `429 Too Many Requests` kèm `Retry-After` và frontend tự thử lại (backoff) thay vì bị OOM-kill.
- **Cold start:** Sau 15 phút không truy cập, Render đưa instance vào ngủ; lần gọi đầu tiên mất ~30–60s. `/health` trả lời ngay (< 5 ms), và frontend hiển thị *"Máy chủ đang khởi động hoặc tạm bận, vui lòng chờ..."*.
- **Lưu ý về ping giữ thức:** Không tích hợp ping giữ thức trong ứng dụng vì Render Free có hạn mức **750 giờ/tháng** cho mỗi workspace.

## 2. Kiến trúc triển khai khuyến nghị (Miễn phí)

| Thành phần | Dịch vụ khuyến nghị | Lý do |
|---|---|---|
| **Backend FastAPI** | Render Web Service (`free`, Docker, `MOON_PROFILE=render_free`) | 1 worker Uvicorn, `TASKS_INLINE=true`, `DISABLE_CHROMIUM_PDF=true`, `MEMORY_GUARD_ENABLED=true` |
| **Frontend Next.js** | Vercel Hobby / Cloudflare Pages | Giữ trọn 750 giờ Render cho backend; tải tĩnh qua CDN cực nhanh |
| **PostgreSQL** | Render Postgres Free (30 ngày) hoặc Neon / Supabase Free | Lưu toàn bộ dữ liệu tài khoản, workspace, quiz, flashcard, trạng thái job |
| **Redis (Cache/Rate limit)** | Render Key Value Free (25 MB) | Chỉ dùng cache ngắn hạn & rate-limit; mất Redis tự động rơi về in-memory fallback |
| **Vector DB (Qdrant)** | Qdrant Cloud Free (1 GB) | Render không cung cấp Qdrant |
| **Lưu trữ tệp (Uploads/Exports)** | Cloudflare R2 Free (10 GB) hoặc Backblaze B2 (`STORAGE_BACKEND=s3`) | Đĩa Render là ephemeral (mất khi ngủ/restart) |
| **LLM & Embedding** | Gemini API / Groq / OpenRouter | Không chạy Ollama hay model local trên 512 MB RAM |

## 3. Các bước triển khai

1. **Tạo dịch vụ ngoài (bạn tự thực hiện):**
   - Tạo cluster trên **Qdrant Cloud Free**, lấy `QDRANT_HOST` và API key (nếu dùng).
   - Tạo bucket trên **Cloudflare R2** (hoặc S3/B2), lấy `S3_BUCKET`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`.
   - Lấy API key từ **Google AI Studio (Gemini)** và/hoặc **Groq**.
2. **Triển khai Backend trên Render:**
   - Kết nối repo GitHub vào Render → chọn **Blueprint** → trỏ tới [render.yaml](../render.yaml).
   - Điền các biến `sync: false` (`CORS_ORIGINS`, `QDRANT_HOST`, `GEMINI_API_KEY_1`, `S3_*`).
   - Đảm bảo `DATABASE_URL` dùng driver `postgresql+asyncpg://...` (nếu Render cung cấp `postgres://`, đổi prefix thành `postgresql+asyncpg://` và thêm `?ssl=require` nếu cần).
   - `APP_SECRET_KEY` và `JWT_SECRET_KEY` bắt buộc dài ≥ 32 ký tự ngẫu nhiên (Render Blueprint tự sinh nhờ `generateValue: true`).
3. **Triển khai Frontend trên Vercel:**
   - Root Directory: `frontend`.
   - Đặt biến môi trường: `NEXT_PUBLIC_API_URL=https://<your-render-backend>.onrender.com/api/v1`.
   - Cập nhật `CORS_ORIGINS` trên Render thành domain Vercel của bạn (ví dụ `https://moon-study.vercel.app`).

## 4. Chuyển đổi PostgreSQL khi hết hạn 30 ngày (Render Postgres Free)

1. Xuất bản sao lưu JSON từ giao diện **Trung tâm học tập → Sao lưu dữ liệu** (`/workspace?tab=backup`).
2. Hoặc sao lưu đầy đủ toàn bộ DB bằng `pg_dump`:
   ```bash
   pg_dump "$OLD_DATABASE_URL" --no-owner --no-acl -Fc -f moon_backup.dump
   ```
3. Tạo Postgres mới (ví dụ Neon Free / Supabase Free / Postgres Render mới) và khôi phục:
   ```bash
   pg_restore --no-owner --no-acl -d "$NEW_DATABASE_URL" moon_backup.dump
   ```
4. Cập nhật biến `DATABASE_URL` trên Render → redeploy (migration `alembic upgrade head` chạy tự động trong `entrypoint.sh`).

## 5. Nâng cấp lên gói trả phí (không cần sửa mã)

Khi cần phục vụ nhiều người dùng hơn:
- Bật thêm **Background Worker** chạy Celery (`celery -A app.core.celery_app worker -Q celery,ingest,lecture`) và đặt `TASKS_INLINE=false`.
- Tăng `MEMORY_LIMIT_MB`, `MAX_CONCURRENT_STREAMS_GLOBAL`, `MAX_CONCURRENT_STREAMS_PER_USER`, `DB_POOL_SIZE`, `DAILY_CHAT_LIMIT_PER_USER=0`.
- Đổi `MOON_PROFILE=recommended` nếu không còn ràng buộc 512 MB.

## 6. Bảo mật & Rủi ro còn lại cần lưu ý

- **Bắt buộc ở Production (`S0`):** Khi `APP_ENV=production`, backend từ chối khởi động nếu chạy `MOON_PROFILE=safe` mà chưa bật các cờ bảo mật bắt buộc (`SECURITY_HEADERS_ENABLED`, `AUTH_RATE_LIMIT_ENABLED`, `UPLOAD_MAGIC_BYTES_CHECK`, các giới hạn tải lên) — trừ khi đặt tường minh `ALLOW_INSECURE_PRODUCTION=true`.
- **`TRUST_PROXY_HEADERS`:** Chỉ bật `true` khi chạy sau reverse proxy tin cậy (Render, Vercel, Nginx). Mặc định `false` để tránh giả mạo `X-Forwarded-For` khi chạy trực tiếp.
- **CSP (`S5`):** Hồ sơ `render_free` và `recommended` mặc định chạy CSP ở chế độ thực thi (`CSP_REPORT_ONLY=false`); frontend Next.js đặt `CSP_MODE=enforce` khi build production (`CSP_MODE=report-only` hoặc `off` để quay lui nhanh).
- **Token ở Frontend:** Frontend vẫn lưu access/refresh token trong `localStorage` để giữ tương thích SPA đa tên miền (Vercel ↔ Render); bề mặt XSS đã được giảm mạnh nhờ CSP thực thi, chặn HTML thô trong Markdown, `trust: false` cho KaTeX và chặn `javascript:` URL.
- **Phụ thuộc:** `next` đã nâng lên `16.5.1` và vá các gói high/critical qua `npm audit fix --omit=dev` (còn 4 cảnh báo `low` ở `katex`/`rehype-katex` đã giảm thiểu bằng `trust: false`).
- **Xuất PDF:** Ở `render_free`, xuất PDF dùng **PyMuPDF Story** (không Chromium) để tiết kiệm RAM, nên công thức LaTeX phức tạp trong file PDF sẽ đơn giản hơn so với bản render bằng Chromium trên máy local.
