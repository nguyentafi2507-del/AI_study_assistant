# Architecture — AI Study Assistant

## Layered Architecture (Backend)

`
Request → API Layer → Service Layer → AI Layer / DB Layer → Response
`

### Luồng xử lý PDF (Async)
1. User upload PDF qua REST API
2. Document Service lưu file, tạo record trong DB với status=PROCESSING
3. Đẩy task vào Celery queue
4. Celery worker: extract text → chunk → embed → lưu ChromaDB
5. Cập nhật status=READY
6. Frontend poll hoặc WebSocket nhận notification

### RAG Pipeline (Retrieval-Augmented Generation)
1. User request tạo quiz/summary cho document X
2. AI Service tạo embedding cho query
3. ChromaDB truy vấn top-k chunks liên quan
4. Ghép chunks vào prompt template
5. Gửi tới LLM Provider
6. Parse output → validate → lưu DB → trả về user

### LLM Provider Abstraction
Tất cả LLM call đi qua interface BaseLLMProvider:
- generate(prompt) -> str
- embed(text) -> list[float]

Khi muốn đổi LLM: chỉ cần implement class mới + đổi config.
