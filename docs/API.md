# 🔌 API Reference — Moon (AI Study Assistant)

**Base URL:** `http://localhost:8000/api/v1`  
**Swagger UI:** `http://localhost:8000/docs` · **ReDoc:** `http://localhost:8000/redoc`  
**Xác thực:** Mọi endpoint nghiệp vụ (trừ `/`, `/health`, `/ready`, `/auth/register`, `/auth/login`, `/auth/refresh`) yêu cầu header `Authorization: Bearer <access_token>`.

---

## 1. General, Health & Observability
| Method | Endpoint | Mô tả |
|---|---|---|
| `GET` | `/` | Thông tin trạng thái ứng dụng & LLM provider mặc định |
| `GET` | `/health` | Kiểm tra sức khỏe PostgreSQL, Redis và Qdrant (`200` / `503`) |
| `GET` | `/ready` | Kiểm tra sẵn sàng phân biệt `ready` / `degraded` / `unhealthy` (F6) |
| `GET` | `/metrics/light` | Số liệu vận hành nhẹ: luồng SSE đang mở, circuit breaker, load shedding, đếm 429 (không lộ nội dung/key) |

---

## 2. Authentication (`/auth`)
| Method | Endpoint | Mô tả |
|---|---|---|
| `POST` | `/auth/register` | Đăng ký tài khoản mới |
| `POST` | `/auth/login` | Đăng nhập, trả về `access_token` và `refresh_token` |
| `POST` | `/auth/refresh` | Làm mới cặp token JWT |
| `GET` | `/auth/me` | Lấy thông tin người dùng hiện tại |
| `PUT` | `/auth/me` | Cập nhật tên hiển thị (`full_name`) |
| `GET` | `/auth/me/summary` | Tổng quan tài khoản, thống kê học tập & hồ sơ `UserMemory` |
| `POST` | `/auth/logout` | Thu hồi `refresh_token` |

---

## 3. Study Workspaces (`/workspaces`)
| Method | Endpoint | Mô tả |
|---|---|---|
| `POST` | `/workspaces` | Tạo Không gian học tập (`StudyWorkspace`) mới |
| `GET` | `/workspaces` | Danh sách không gian học tập kèm số lượng tài liệu, hội thoại, quiz, flashcard |
| `GET` | `/workspaces/by-conversation/{conversation_id}` | Tìm không gian học tập chứa cuộc trò chuyện hiện tại |
| `GET` | `/workspaces/{workspace_id}` | Chi tiết một không gian học tập |
| `PATCH` | `/workspaces/{workspace_id}` | Cập nhật tên, môn học, mô tả, mục tiêu học tập |
| `DELETE` | `/workspaces/{workspace_id}` | Xóa mềm không gian học tập (giữ nguyên tài liệu gốc) |
| `GET` | `/workspaces/{workspace_id}/documents` | Danh sách tài liệu thuộc không gian học tập |
| `POST` | `/workspaces/{workspace_id}/documents` | Upload tài liệu trực tiếp vào không gian học tập |
| `POST` | `/workspaces/{workspace_id}/documents/attach` | Gắn tài liệu có sẵn từ thư viện cá nhân vào không gian |
| `DELETE` | `/workspaces/{workspace_id}/documents/{document_id}` | Gỡ liên kết tài liệu khỏi không gian (không xóa file gốc) |
| `GET` | `/workspaces/{workspace_id}/conversations` | Danh sách cuộc trò chuyện của không gian |
| `POST` | `/workspaces/{workspace_id}/conversations` | Tạo cuộc trò chuyện mới trong không gian |
| `GET` | `/workspaces/{workspace_id}/progress` | Tiến độ học tập tổng hợp theo không gian |
| `POST` | `/workspaces/{workspace_id}/chat` | Chat với AI Agent khóa chặt vào `workspace_id` |

---

## 4. Documents & Approval Gate (`/documents`)
| Method | Endpoint | Mô tả |
|---|---|---|
| `POST` | `/documents/upload` | Upload tài liệu (PDF, DOCX, TXT/MD, EPUB, ảnh scan) kèm `conversation_id` / `workspace_id` |
| `GET` | `/documents` | Danh sách tài liệu chưa xóa (`?conversation_id=`, `?workspace_id=`) |
| `GET` | `/documents/{id}` | Chi tiết tài liệu, trạng thái xử lý & kết quả phân loại AI |
| `GET` | `/documents/{id}/status` | Kiểm tra tiến độ Celery (`PENDING` / `PROCESSING` / `READY` / `ERROR`) |
| `POST` | `/documents/{id}/approve` | Duyệt tài liệu (kích hoạt giai đoạn 2: chunking, embedding & Qdrant) |
| `POST` | `/documents/{id}/reject` | Từ chối tài liệu (chặn truy xuất RAG) |
| `POST` | `/documents/{id}/retry-classification` | Chạy lại bước phân loại AI |
| `DELETE` | `/documents/{id}` | Xóa mềm tài liệu vào Thùng rác |
| `DELETE` | `/documents/conversation/{conversation_id}` | Xóa toàn bộ dữ liệu của một cuộc trò chuyện |

---

## 5. Study, LangGraph Multi-Agent, Vision Consent & Scope Feedback (`/study`)
| Method | Endpoint | Mô tả |
|---|---|---|
| `GET` | `/study/models` | Danh sách model AI khả dụng & trạng thái cấu hình API key |
| `POST` | `/study/chat` | Chat đồng bộ với Multi-Agent (`workspace_id`, `document_scope`, `allow_external`, `mentioned_document_ids`, `use_once_document_ids`, `confirm_vision_consent`, `client_message_id`, `tutor_mode`, `require_approval`, `language`, `history`). *Lưu ý (B5/B6):* `document_scope="all_allowed"` (*deprecated*, ánh xạ về `workspace` khi bật `SIMPLIFIED_SCOPE_ENABLED`), `selected` tự động suy ra từ `@mention`; `tutor_mode` gồm 4 chế độ (`default`, `socratic`, `eli5`, `exam_coach`; `strict_critic` *deprecated*, ánh xạ sang `exam_coach`). |
| `POST` | `/study/chat/stream` | Chat SSE streaming (events: `node_timing`, `thinking`, `sources`, `artifacts`, `approval_required`, `grounding_note`, `token`, `done`, `error`) |
| `POST` | `/study/agent/stream` | Alias cho `/study/chat/stream` |
| `POST` | `/study/vision-consent` | Ghi nhận đồng ý gửi ảnh lên nhà cung cấp đám mây (`once` / `workspace`, B4) |
| `DELETE` | `/study/vision-consent` | Thu hồi đồng ý gửi ảnh đám mây theo user / workspace / provider |
| `POST` | `/study/scope-feedback` | Báo cáo "Câu này thuộc chủ đề" khi Scope Guard từ chối nhầm (E.6) |
| `POST` | `/study/quiz` · `/study/quiz/manual` | Tạo Quiz bằng AI hoặc thủ công (`MCQ` / `TRUE_FALSE`) |
| `GET` / `DELETE` | `/study/quizzes`, `/study/quiz/{quiz_id}` | Danh sách, chi tiết & xóa mềm Quiz |
| `POST` | `/study/flashcards` · `/manual` · `/from-mistakes` | Tạo bộ Flashcard bằng AI, thủ công hoặc từ câu Quiz sai |
| `POST` / `PUT` / `DELETE` | `/study/flashcard-sets/{id}/cards`, `/study/flashcards/{id}` | Thêm / sửa / xóa từng thẻ ghi nhớ |
| `POST` | `/study/flashcards/review` | Ghi nhận ôn thẻ 4 mức SRS (cập nhật hộp Leitner 1–5) |
| `POST` / `GET` | `/study/summary`, `/study/summaries` | Tóm tắt tài liệu (`brief`, `detailed`, `bullet_points`, `executive`, `mindmap`) |

---

## 6. Lecture Mode (`/lecture`) & LLM Capabilities (`/llm`)
| Method | Endpoint | Mô tả |
|---|---|---|
| `GET` | `/llm/models` | Danh sách model động kèm bảng năng lực (`supports_tools`, `supports_vision`, `supports_file_input`, `thinking_mode`) |
| `POST` | `/lecture/estimate` | Ước tính dàn ý, số trang ít chữ (C5), token & cảnh báo quyền riêng tư Native PDF |
| `POST` | `/lecture/jobs` | Khởi tạo tác vụ nền soạn bài giảng (`depth`: `overview`/`standard`/`deep`) |
| `GET` | `/lecture/jobs` | Danh sách tác vụ soạn bài giảng của người dùng hiện tại |
| `GET` | `/lecture/jobs/{job_id}` | Tiến độ, xem trước từng phần đã xong (`sections_preview`), báo cáo kiểm chứng & link tải PDF |
| `POST` | `/lecture/jobs/{job_id}/cancel` | Hủy tác vụ soạn bài giảng đang chạy (P6) |

---

## 7. Learning Path (`/learning-path`), Progress (`/progress`), Export (`/export`), Workspace Utilities (`/workspace`), Adaptive (`/adaptive`)
- **Learning Path**: `POST /learning-path`, `POST /learning-path/manual`, `GET /learning-path`, `POST /learning-path/{id}/steps`, `PUT/DELETE /learning-path/steps/{id}`, `POST /learning-path/steps/{id}/lesson/stream`, `POST /learning-path/steps/{id}/chat`.
- **Progress**: `GET /progress/dashboard`, `POST /progress/quiz-attempt`, `POST /progress/study-session`.
- **Export**: `GET /export/{quiz|flashcards|learning-path|summary}/{id}?format=pdf|docx|xlsx|csv|apkg`, `GET /export/generated/{file_id}?inline=true|false`.
- **Workspace Utilities**: `/workspace/{memory|search|trash|notifications|calendar|goals|bookmarks|evaluations|backup|restore}`.
- **Adaptive**: `/adaptive/{recommendations|knowledge-graph|planner|mock-exam|exercises|notes}` (tích hợp BKT Concept Mastery).
