# 🔌 API Reference — Moon (AI Study Assistant)

**Base URL:** `http://localhost:8000/api/v1`  
**Swagger UI:** `http://localhost:8000/docs` · **ReDoc:** `http://localhost:8000/redoc`  
**Xác thực:** Mọi endpoint (trừ `/auth/register`, `/auth/login`, `/auth/refresh`, `/health`) yêu cầu header `Authorization: Bearer <access_token>`.

---

## 1. General & Health
| Method | Endpoint | Mô tả |
|---|---|---|
| `GET` | `/` | Thông tin trạng thái ứng dụng & LLM provider đang dùng |
| `GET` | `/health` | Kiểm tra sức khỏe PostgreSQL, Redis và Qdrant (`200` / `503`) |

---

## 2. Authentication (`/auth`)
| Method | Endpoint | Mô tả |
|---|---|---|
| `POST` | `/auth/register` | Đăng ký tài khoản mới |
| `POST` | `/auth/login` | Đăng nhập, trả về `access_token` và `refresh_token` |
| `POST` | `/auth/refresh` | Làm mới cặp token JWT |
| `GET` | `/auth/me` | Lấy thông tin người dùng hiện tại |
| `PUT` | `/auth/me` | Cập nhật tên hiển thị (`full_name`) của người dùng |
| `GET` | `/auth/me/summary` | Thông tin chi tiết tài khoản, thống kê học tập toàn hệ thống & hồ sơ Agent Memory |
| `POST` | `/auth/logout` | Thu hồi `refresh_token` khi đăng xuất |

---

## 2.5. Study Workspaces & Workspace Document Library (`/workspaces`)
| Method | Endpoint | Mô tả |
|---|---|---|
| `POST` | `/workspaces` | Tạo Không gian học tập (`StudyWorkspace`) mới |
| `GET` | `/workspaces` | Danh sách không gian học tập kèm số lượng tài liệu, hội thoại, quiz, flashcard |
| `GET` | `/workspaces/by-conversation/{conversation_id}` | Tìm không gian học tập chứa cuộc trò chuyện hiện tại (phục vụ Active Workspace UI) |
| `GET` | `/workspaces/{workspace_id}` | Chi tiết một không gian học tập |
| `PATCH` | `/workspaces/{workspace_id}` | Cập nhật tên, môn học, mô tả, mục tiêu học tập |
| `DELETE` | `/workspaces/{workspace_id}` | Xóa mềm không gian học tập (tài liệu gốc vẫn giữ nguyên trong thư viện) |
| `GET` | `/workspaces/{workspace_id}/documents` | Danh sách tài liệu thuộc không gian học tập |
| `POST` | `/workspaces/{workspace_id}/documents` | Upload tài liệu mới trực tiếp vào không gian học tập (tạo `WorkspaceDocument`) |
| `POST` | `/workspaces/{workspace_id}/documents/attach` | Gắn tài liệu đã có từ thư viện cá nhân vào không gian học tập |
| `DELETE` | `/workspaces/{workspace_id}/documents/{document_id}` | Gỡ liên kết tài liệu khỏi không gian học tập (không xóa file gốc) |
| `GET` | `/workspaces/{workspace_id}/conversations` | Danh sách cuộc trò chuyện thuộc không gian học tập |
| `POST` | `/workspaces/{workspace_id}/conversations` | Tạo cuộc trò chuyện mới trong không gian học tập |
| `GET` | `/workspaces/{workspace_id}/progress` | Thống kê tiến độ học tập tổng hợp theo không gian học tập |
| `POST` | `/workspaces/{workspace_id}/chat` | Chat với AI Study Agent khóa chặt vào ngữ cảnh `workspace_id` |

---

## 3. Documents (`/documents`)
| Method | Endpoint | Mô tả |
|---|---|---|
| `POST` | `/documents/upload` | Upload tài liệu (PDF, DOCX, TXT/MD, EPUB, ảnh scan) kèm `conversation_id` và/hoặc `workspace_id` |
| `GET` | `/documents` | Danh sách tài liệu chưa xóa (hỗ trợ lọc `?conversation_id=` hoặc `?workspace_id=`) |
| `GET` | `/documents/{id}` | Chi tiết một tài liệu |
| `GET` | `/documents/{id}/status` | Kiểm tra trạng thái xử lý Celery (`PENDING` / `PROCESSING` / `READY` / `ERROR`) |
| `DELETE` | `/documents/{id}` | Chuyển tài liệu vào Thùng rác (soft-delete) |
| `DELETE` | `/documents/conversation/{conversation_id}` | Xóa sạch toàn bộ dữ liệu của một cuộc trò chuyện |

---

## 4. Study & LangGraph Multi-Agent (`/study`)
| Method | Endpoint | Mô tả |
|---|---|---|
| `POST` | `/study/chat` | Chat đồng bộ với Multi-Agent (`workspace_id`, `session_id`, `document_scope`, `allow_external`, `use_agent`, `tutor_mode`, `require_approval`, `language`, `history`) |
| `POST` | `/study/chat/stream` | Chat SSE streaming (events: `plan`, `tool_start`, `tool_end`, `approval_required`, `sources`, `artifacts`, `token`, `evaluation`, `done`) |
| `POST` | `/study/agent/stream` | Alias cho `/study/chat/stream` |
| `POST` | `/study/quiz` | Sinh đề trắc nghiệm từ 1 tài liệu hoặc toàn bộ phiên |
| `GET` | `/study/quizzes?conversation_id=` | Danh sách Quiz của phiên |
| `GET` | `/study/quiz/{quiz_id}?conversation_id=` | Chi tiết một Quiz |
| `DELETE` | `/study/quiz/{quiz_id}?conversation_id=` | Chuyển Quiz vào Thùng rác |
| `POST` | `/study/flashcards` | Sinh bộ thẻ nhớ kèm mẹo mnemonic |
| `GET` | `/study/flashcard-sets?conversation_id=` | Danh sách bộ thẻ nhớ |
| `GET` | `/study/flashcard-sets/{set_id}?conversation_id=` | Chi tiết bộ thẻ |
| `POST` | `/study/flashcards/review` | Ghi nhận kết quả ôn 1 thẻ (cập nhật hộp Leitner 1–5 & `next_review_at`) |
| `DELETE` | `/study/flashcard-sets/{set_id}?conversation_id=` | Chuyển bộ thẻ vào Thùng rác |
| `POST` | `/study/summary` | Tóm tắt tài liệu (`brief`, `detailed`, `bullet_points`, `executive`, `mindmap`) |
| `GET` | `/study/summaries?conversation_id=` | Danh sách bản tóm tắt |

---

## 5. Learning Path (`/learning-path`)
| Method | Endpoint | Mô tả |
|---|---|---|
| `POST` | `/learning-path/generate` | Tạo lộ trình 4–8 chặng (hỗ trợ `allow_external`) |
| `GET` | `/learning-path?conversation_id=` | Danh sách lộ trình của phiên |
| `GET` | `/learning-path/{id}?conversation_id=` | Chi tiết lộ trình & các chặng |
| `PUT` | `/learning-path/{id}?conversation_id=` | Cập nhật lộ trình |
| `DELETE` | `/learning-path/{id}?conversation_id=` | Chuyển lộ trình vào Thùng rác |
| `POST` | `/learning-path/steps/{step_id}/lesson` | Sinh bài giảng Markdown cho chặng (có bản `/stream`) |
| `POST` | `/learning-path/steps/{step_id}/chat` | Hỏi đáp AI chuyên sâu trong chặng |
| `POST` | `/learning-path/steps/{step_id}/quiz` | Tạo Quiz trực tiếp từ bài giảng chặng |
| `POST` | `/learning-path/steps/{step_id}/flashcards` | Tạo Flashcards trực tiếp từ bài giảng chặng |
| `POST` | `/learning-path/steps/{step_id}/complete` | Đánh dấu hoàn thành chặng |

---

## 6. Progress Analytics (`/progress`)
| Method | Endpoint | Mô tả |
|---|---|---|
| `GET` | `/progress/dashboard?conversation_id=&days=14&tz_offset=` | Dashboard 6 phân khu P0/P1: `summary` (Overview), `quiz_performance`, `daily` & `activity_breakdown`, `learning_paths`, `knowledge_mastery` + `leitner`, `weaknesses`, `due_cards`, `history` |
| `POST` | `/progress/quiz-attempts` | Ghi nhận kết quả làm Quiz / Mock Exam |
| `POST` | `/progress/sessions` | Ghi nhận thời lượng học theo hoạt động (`chat`, `quiz`, `flashcards`, `learning_path`, `reading`, `summary`) |

---

## 7. Export & Inline PDF Preview (`/export`)
| Method | Endpoint | Mô tả |
|---|---|---|
| `GET` | `/export/quiz/{quiz_id}?conversation_id=&format=pdf\|docx\|xlsx\|csv` | Xuất Quiz |
| `GET` | `/export/flashcards/{set_id}?conversation_id=&format=pdf\|docx\|xlsx\|csv\|apkg` | Xuất Flashcards (gồm cả Anki `.apkg`) |
| `GET` | `/export/learning-path/{path_id}?conversation_id=&format=pdf\|docx\|xlsx\|csv` | Xuất Lộ trình học kèm bài giảng |
| `GET` | `/export/summary/{summary_id}?conversation_id=&format=pdf\|docx` | Xuất Bản tóm tắt |
| `GET` | `/export/generated/{file_id}?inline=true\|false` | Xem trực tiếp hoặc tải file tùy chỉnh do AI Agent tạo |

---

## 8. Workspace Management (`/workspace`)
| Method | Endpoint | Mô tả |
|---|---|---|
| `GET` / `PUT` | `/workspace/memory` | Đọc / cập nhật Bộ nhớ dài hạn của Agent & ngôn ngữ (`vi/en/ja/ko/zh`) |
| `GET` | `/workspace/search?q=` | Tìm kiếm toàn cục (Tài liệu, Quiz, Flashcards, Roadmap, Bookmarks) |
| `GET` | `/workspace/trash` | Danh sách nội dung trong Thùng rác |
| `POST` | `/workspace/trash/restore` | Khôi phục một mục từ Thùng rác |
| `DELETE` | `/workspace/trash/purge?item_type=&item_id=` | Xóa vĩnh viễn một mục khỏi Thùng rác |
| `GET` | `/workspace/notifications` | Trung tâm thông báo (thẻ đến hạn, mục tiêu ngày, deadline) |
| `GET` | `/workspace/calendar?year=&month=&tz_offset=` | Dữ liệu lịch học & lịch ôn tập theo tháng |
| `GET` / `POST` / `DELETE` | `/workspace/goals` (`/{goal_id}`) | Quản lý mục tiêu học tập (ngày/tuần/tháng) kèm tiến độ |
| `GET` / `POST` / `DELETE` | `/workspace/bookmarks` (`/{bookmark_id}`) | Quản lý Đánh dấu kiến thức quan trọng |
| `GET` | `/workspace/evaluations` | Thống kê điểm đánh giá chất lượng AI Agent |
| `GET` / `POST` | `/workspace/backup` & `/workspace/restore` | Sao lưu & khôi phục dữ liệu học tập dạng JSON |

---

## 9. Adaptive Learning Phase 2 (`/adaptive`)
| Method | Endpoint | Mô tả |
|---|---|---|
| `GET` | `/adaptive/recommendations?conversation_id=` | Chẩn đoán điểm yếu, độ khó đề xuất & hành động học thích ứng |
| `GET` / `POST` | `/adaptive/knowledge-graph` (`/generate`) | Lấy / tạo Đồ thị Kiến thức (nodes & edges) từ tài liệu |
| `GET` / `POST` | `/adaptive/planner` (`/generate`, `/{id}/toggle`) | AI lập lịch học từng ngày & đánh dấu hoàn thành |
| `POST` | `/adaptive/mock-exam/generate` | Tạo đề thi thử bấm giờ (Mock Exam) |
| `POST` | `/adaptive/exercises/generate` & `/grade` | Tạo bài tập tương tác (có gợi ý) & AI chấm điểm 0–10 |
| `GET` / `POST` / `PUT` / `DELETE` | `/adaptive/notes` (`/{note_id}`, `/{note_id}/ai-assist`) | Quản lý Ghi chú thông minh + 4 lệnh AI (`expand`, `summarize`, `polish`, `flashcards`) |
