# Contributing to AI Study Assistant

Cảm ơn bạn đã quan tâm đến dự án! Mọi đóng góp đều được hoan nghênh.

---

## 🚀 Bắt đầu

```bash
# 1. Fork repo và clone về máy
git clone https://github.com/your-username/AI_study_assistant.git
cd AI_study_assistant

# 2. Setup môi trường
cp .env.example .env
# Chỉnh sửa .env với config của bạn

# 3. Chạy với Docker
docker compose up --build
```

---

## 🌿 Quy trình làm việc

```
main  ←──── merge ──── feature/your-feature-name
                          │
                          └── commit → commit → push → Pull Request
```

1. Tạo branch mới từ `main`:
   ```bash
   git checkout -b feature/ten-tinh-nang
   ```
2. Code và commit theo convention (xem bên dưới).
3. Push và tạo Pull Request lên branch `main`.

---

## 📝 Commit Convention

Sử dụng [Conventional Commits](https://www.conventionalcommits.org/):

```
feat: thêm tính năng export PDF
fix: sửa lỗi RAG không tìm được chunk
docs: cập nhật hướng dẫn cài đặt Gemini
refactor: tách AIService thành module nhỏ hơn
test: thêm unit test cho quiz_service
chore: cập nhật dependencies
```

---

## 🏗️ Thêm tính năng mới

| Muốn thêm... | Làm ở đâu |
|---|---|
| **LLM Provider mới** | `backend/app/ai/` — kế thừa `BaseLLMProvider`, cập nhật `ai_service.get_llm_provider()` |
| **API Endpoint mới** | `backend/app/api/v1/` (router) + `backend/app/services/` (business logic) |
| **Trang dashboard mới** | `frontend/src/app/(dashboard)/your-page/` |
| **Component React mới** | `frontend/src/components/` |
| **Custom hook** | `frontend/src/hooks/` |
| **DB model mới** | `backend/app/models/` + chạy `alembic revision --autogenerate` |
| **Prompt AI mới** | `backend/app/ai/prompts/` |
| **Background task** | `backend/app/tasks/` |

---

## ✅ Chạy Tests

```bash
cd backend
pip install -r requirements.txt
pytest app/tests/ -v
```

---

## 💡 Báo lỗi / Đề xuất

Mở [Issue](https://github.com/your-username/AI_study_assistant/issues) với template:
- **Bug:** Mô tả lỗi, bước tái hiện, log lỗi, môi trường.
- **Feature Request:** Mô tả tính năng mong muốn và lý do.

---

## 📄 License

Bằng cách đóng góp, bạn đồng ý rằng code của bạn sẽ được phát hành dưới [MIT License](./LICENSE).
