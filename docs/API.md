# API Reference — AI Study Assistant

Base URL: http://localhost:8000/api/v1

## Authentication

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | /auth/register | Đăng ký tài khoản mới |
| POST | /auth/login | Đăng nhập, nhận JWT tokens |
| POST | /auth/refresh | Làm mới access token |
| POST | /auth/logout | Đăng xuất |
| GET | /auth/me | Lấy thông tin user hiện tại |

## Documents

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | /documents/upload | Upload file PDF |
| GET | /documents | Danh sách tài liệu của user |
| GET | /documents/{id} | Chi tiết một tài liệu |
| DELETE | /documents/{id} | Xóa tài liệu |
| GET | /documents/{id}/status | Trạng thái xử lý PDF |

## Study Content

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | /study/quiz/generate | Tạo bộ câu hỏi quiz từ tài liệu |
| GET | /study/quiz/{id} | Lấy bộ quiz |
| POST | /study/flashcards/generate | Tạo flashcards |
| GET | /study/flashcards/{id} | Lấy flashcards |
| POST | /study/summary/generate | Tạo tóm tắt |
| GET | /study/summary/{id} | Lấy tóm tắt |

## Learning Path

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | /learning-path/generate | Tạo lộ trình học |
| GET | /learning-path | Danh sách lộ trình của user |
| GET | /learning-path/{id} | Chi tiết lộ trình |
| PUT | /learning-path/{id} | Cập nhật lộ trình |

## Progress

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /progress | Tổng quan tiến trình |
| POST | /progress/quiz-attempt | Ghi nhận kết quả quiz |
| GET | /progress/history | Lịch sử học tập |
