# app/tests/conftest.py
# Pytest fixtures dùng chung:
# - test_db: async DB session trỏ vào test database (SQLite in-memory)
# - test_client: FastAPI TestClient với override dependencies
# - test_user: tạo user test sẵn trong DB
# - auth_headers: JWT headers cho authenticated requests
# TODO: Implement
