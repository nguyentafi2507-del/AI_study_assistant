# 🗺️ Kế hoạch phát triển sản phẩm (Product Roadmap) — AI Study Assistant

> Tài liệu định hướng lộ trình phát triển của dự án **AI Study Assistant**.  
> **Trạng thái hiện tại:** Đã hoàn thành 100% **MVP 1.0 (Core Platform)** và **MVP 1.1 (Interactive Learning & Conversation Flow)**. Dự án đang bước vào giai đoạn triển khai **MVP 2.0**.

---

## 🧭 Tổng quan lộ trình (Milestones Overview)

```
[ MVP 1.0 ]  ✅ Nền tảng cốt lõi: Auth, PDF RAG, Async Celery, 3 LLM Providers, Study Tools cơ bản
     │
[ MVP 1.1 ]  ✅ Nâng cấp tương tác: Mô hình 2 tầng (Conversation & Session), Bài giảng từng chặng,
     │          Hỏi đáp chặng, Spaced Repetition (Leitner 5 hộp), Màn hình tổng kết (CompletionCard)
     ▼
[ MVP 2.0 ]  🚧 HIỆN TẠI: Phân tích tiến trình học tập, Streaming SSE, Hỗ trợ đa định dạng, Export dữ liệu
     │
[ MVP 3.0 ]  ⏳ Tương tác giọng nói (Voice Tutor), Học nhóm & Thi đấu đối kháng, Gamification, Email reminder
     │
[ MVP 4.0 ]  ⏳ Hệ sinh thái đa nền tảng: Mobile App (PWA/React Native), Browser Extension, Semantic Cache
```

---

## 📌 Chi tiết từng giai đoạn

### ✅ Giai đoạn 1: MVP 1.0 & MVP 1.1 — Nền tảng cốt lõi & Học tương tác (Đã hoàn thành)

Mục tiêu: Xây dựng nền tảng RAG hoàn chỉnh, kiến trúc vi dịch vụ bất đồng bộ, bảo mật dữ liệu theo người dùng và các công cụ học tập tương tác sâu theo tài liệu.

#### 1. Hạ tầng & Kiến trúc nền tảng (MVP 1.0)
- [x] Kiến trúc phân tầng FastAPI (**Router → Service → Model/Repository**) với Async SQLAlchemy 2.0.
- [x] Quản lý Database Migration với **Alembic** trên PostgreSQL 16.
- [x] Xử lý tài liệu nền bất đồng bộ với **Celery Worker + Redis Broker**.
- [x] Lưu trữ và tìm kiếm vector tương đồng qua **Qdrant Vector Database**.
- [x] Đóng gói toàn bộ hệ thống bằng **Docker Compose** và cấu hình **Nginx Reverse Proxy**.
- [x] Hệ thống xác thực an toàn: Đăng ký, đăng nhập với **JWT Access & Refresh Token** tự động cấp lại, mã hóa mật khẩu bcrypt.

#### 2. Xử lý tài liệu & RAG Pipeline (MVP 1.0)
- [x] Upload tài liệu PDF (tối đa 50MB), trích xuất văn bản sạch bằng **PyMuPDF (`fitz`)**.
- [x] Chunking văn bản thông minh (kích thước chunk tối ưu kèm overlap).
- [x] Sinh vector embeddings và lưu trữ metadata theo từng tài liệu.
- [x] Trừu tượng hóa nhà cung cấp AI (**BaseLLMProvider** + Factory Pattern `build_provider`): hỗ trợ linh hoạt **Local Ollama** (Llama 3, Mistral), **Google Gemini**, và **OpenAI GPT**.
- [x] Hỏi đáp trực tiếp với tài liệu: Truy xuất top-k chunks liên quan nhất và tổng hợp câu trả lời tiếng Việt chính xác, không bịa đặt.

#### 3. Mô hình Cuộc trò chuyện & Phiên hội thoại 2 tầng (MVP 1.1)
- [x] **Cấp độ Cuộc trò chuyện (`chatId`)**: Chia sẻ tài liệu dùng chung, quiz, flashcard và lộ trình học.
- [x] **Cấp độ Phiên con (`sessionId`)**: Cho phép tạo nhiều luồng thảo luận riêng biệt với AI mà không làm lẫn lịch sử tin nhắn.
- [x] Quản lý cuộc trò chuyện: Màn hình danh sách tại `/chat`, tìm kiếm, tạo mới và xóa cuộc trò chuyện (tự động xóa sạch tài liệu, vector Qdrant và dữ liệu liên quan).
- [x] Tính năng `@mention` để chỉ định trả lời theo một hoặc nhiều tài liệu cụ thể trong phiên.

#### 4. Bộ công cụ học tập thông minh (MVP 1.1)
- [x] **Trắc nghiệm AI (Quiz Generator)**:
  - Sinh đề trắc nghiệm (MCQ) từ tài liệu cụ thể hoặc từ toàn bộ tài liệu trong phiên (`document_id = NULL`).
  - Giao diện làm bài trực quan, chấm điểm ngay lập tức, hiển thị giải thích chi tiết cho từng phương án.
  - Màn hình kết thúc bài làm (`CompletionCard`): Tính tỷ lệ điểm, xếp hạng huy hiệu sao (1-3 sao), nhận xét và gợi ý hành động tiếp theo.
- [x] **Thẻ ghi nhớ & Lặp lại ngắt quãng (Flashcards & SRS)**:
  - Sinh thẻ nhớ 2 mặt với hiệu ứng lật 3D kèm mẹo ghi nhớ độc đáo (**Mnemonic hints**).
  - Áp dụng thuật toán Lặp lại ngắt quãng **Leitner System** (Hộp 1 đến Hộp 5), tự động tính toán thời điểm ôn tập kế tiếp (`next_review_at`).
  - Phím tắt bàn phím tiện lợi (`←` / `→` / `Space`) và màn hình tổng kết sau khi hoàn thành bộ thẻ.
- [x] **Lộ trình học tập cá nhân hóa tương tác (Interactive Learning Path / Roadmap)**:
  - Sinh lộ trình từ 4-8 chặng bài bản theo mục tiêu và thời hạn của người học.
  - Hỗ trợ chế độ mở rộng kiến thức ngoài tài liệu (`allow_external_knowledge = True`).
  - AI sinh bài giảng chi tiết bằng Markdown cho từng chặng (`lesson_content`).
  - Khung thảo luận AI chuyên sâu cho từng chặng riêng biệt (`StepChatPanel`).
  - Tạo đề trắc nghiệm hoặc bộ thẻ flashcard trực tiếp từ nội dung bài giảng của chặng.
  - Đánh dấu hoàn thành từng chặng và cập nhật tiến độ lộ trình.

---

### 🚧 Giai đoạn 2: MVP 2.0 — Phân tích học tập, Streaming & Nâng cao hiệu suất (Giai đoạn tiếp theo)

Mục tiêu: Đưa trải nghiệm người dùng lên mức mượt mà thời gian thực, cung cấp góc nhìn toàn diện về hiệu quả học tập qua Analytics, và hỗ trợ đa dạng định dạng tài liệu đầu vào.

#### 1. Hệ thống Phân tích tiến trình & Bảng điều khiển học tập (Learning Analytics)
- [ ] **Hoàn thiện Service & Endpoints**:
  - Triển khai toàn diện `backend/app/services/progress_service.py` và `backend/app/api/v1/progress.py`.
  - Tự động ghi nhận `QuizAttempt` (số câu đúng/sai, thời gian làm bài, chi tiết đáp án).
  - Tự động ghi nhận `StudySession` (thời lượng học, loại hoạt động: đọc bài, làm quiz, lật thẻ, chat).
- [ ] **Giao diện Dashboard Thống kê (`/progress`)**:
  - **Chuỗi ngày học liên tục (Study Streak)**: Tạo động lực duy trì thói quen học hàng ngày.
  - **Biểu đồ thời gian học**: Thống kê số phút học tập theo ngày, tuần, tháng.
  - **Biểu đồ phân phối thẻ nhớ Leitner**: Trực quan hóa số lượng thẻ đang nằm ở Hộp 1, 2, 3, 4, 5.
  - **Danh sách thẻ cần ôn tập hôm nay**: Cảnh báo các thẻ đã đến hạn `next_review_at`.
  - **Lịch sử học tập gần đây**: Bảng dòng thời gian (timeline) chi tiết các phiên học.

#### 2. Phản hồi Streaming thời gian thực (Real-time Streaming)
- [ ] Chuyển đổi endpoint `/study/chat` và sinh bài giảng chặng sang cơ chế **Server-Sent Events (SSE)** hoặc **Streaming HTTP Response**.
- [ ] Hiển thị câu trả lời dạng gõ chữ mượt mà (typewriter effect), loại bỏ hoàn toàn cảm giác chờ đợi lâu khi sử dụng các mô hình ngôn ngữ lớn cục bộ (Local Ollama).
- [ ] Cho phép người dùng dừng tạo phản hồi giữa chừng (Cancel/Abort Controller).

#### 3. Mở rộng xử lý tài liệu đa định dạng & OCR (Multi-format Ingestion)
- [ ] Hỗ trợ thêm các định dạng tài liệu phổ biến:
  - Microsoft Word (`.docx`)
  - Văn bản thuần (`.txt`, `.md`)
  - Sách điện tử (`.epub`)
- [ ] **Trích xuất thông minh & OCR**:
  - Tích hợp OCR (Tesseract / EasyOCR / PyMuPDF OCR) để xử lý các file PDF dạng tài liệu scan hoặc ảnh chụp bài giảng.
  - Trích xuất bảng biểu có cấu trúc và công thức toán học dưới dạng LaTeX chuẩn.
- [ ] Hiển thị **Trích dẫn nguồn chính xác (Source Citations)**: Khi AI trả lời trong chat, đính kèm số trang và đoạn văn bản gốc được trích xuất từ tài liệu.

#### 4. Xuất dữ liệu học tập (Export & Share)
- [ ] **Xuất Flashcards**: Cho phép tải bộ thẻ về dưới dạng file **Anki Deck (`.apkg`)** hoặc file CSV tương thích với Quizlet.
- [ ] **Xuất Đề thi**: Xuất bài trắc nghiệm ra file PDF / Word có kèm phiếu trả lời và đáp án chi tiết phục vụ in ấn.
- [ ] **Xuất Bài giảng Lộ trình**: Xuất toàn bộ bài giảng Markdown của lộ trình thành tài liệu tóm tắt ôn tập tổng hợp.

#### 5. Tóm tắt đa phong cách & Sơ đồ tư duy (Smart Summary)
- [ ] Hoàn thiện tính năng tóm tắt đa tài liệu (`summary_service.py`):
  - Phong cách tóm tắt điều hành (Executive Summary).
  - Tóm tắt ý chính theo gạch đầu dòng (Bullet points).
  - Tự động sinh cú pháp **Mermaid.js Mindmap** để hiển thị sơ đồ tư duy trực quan ngay trên giao diện.

---

### ⏳ Giai đoạn 3: MVP 3.0 — Đa phương tiện, Cộng tác & Gamification

Mục tiêu: Đưa việc học trở nên sống động với âm thanh/giọng nói, kết nối người học qua không gian nhóm và tạo động lực học tập bằng cơ chế trò chơi hóa.

#### 1. Gia sư Giọng nói (Voice Tutor & Audio Learning)
- [ ] **Text-to-Speech (TTS)**: Đọc bài giảng của từng chặng, phát âm từ vựng và câu hỏi trắc nghiệm bằng giọng đọc AI tự nhiên (OpenAI TTS / Edge-TTS).
- [ ] **Speech-to-Text (STT)**: Cho phép người học bấm nút micro để hỏi đáp trực tiếp bằng giọng nói (OpenAI Whisper / Web Speech API).
- [ ] **Audio Briefing**: Tự động tổng hợp tài liệu thành một đoạn podcast ngắn 3-5 phút tóm tắt nội dung chính để người học nghe lại khi rảnh rỗi.

#### 2. Không gian Học nhóm & Chia sẻ tài nguyên (Study Groups)
- [ ] Chia sẻ công khai lộ trình học tập, bộ flashcard hoặc đề thi trắc nghiệm qua liên kết xem an toàn (Public Share URL).
- [ ] **Phòng học nhóm (Study Room)**: Người dùng có thể mời bạn bè vào cùng một không gian tài liệu để trao đổi.
- [ ] **Thử thách Quiz thời gian thực (Live Quiz Battle)**: Tổ chức thi trắc nghiệm đối kháng thời gian thực giữa các thành viên qua WebSocket.

#### 3. Động lực học tập & Nhắc nhở thông minh
- [ ] **Hệ thống Huy hiệu & Cột mốc (Gamification)**:
  - Huy hiệu "Ong chăm chỉ" (Hoàn thành chuỗi 7 ngày học).
  - Huy hiệu "Bậc thầy Trắc nghiệm" (Đạt 100% điểm quiz 5 lần liên tiếp).
  - Huy hiệu "Khai phá kiến thức" (Hoàn thành trọn vẹn một lộ trình học).
- [ ] **Hệ thống Email nhắc học tự động**:
  - Triển khai `backend/app/tasks/email_tasks.py` kết hợp với **Celery Beat**.
  - Tự động gửi email thông báo các thẻ flashcard cần ôn trong ngày hoặc nhắc nhở khi sắp đứt chuỗi Streak.

---

### ⏳ Giai đoạn 4: MVP 4.0 — Mở rộng quy mô & Hệ sinh thái Đa nền tảng

Mục tiêu: Đưa AI Study Assistant lên mọi thiết bị của người dùng, tối ưu hiệu năng phục vụ lượng người dùng lớn và nâng cao trí thông minh hệ thống.

#### 1. Ứng dụng Di động & Đồng bộ Ngoại tuyến
- [ ] Phát triển phiên bản **Progressive Web App (PWA)** có khả năng cài đặt lên điện thoại di động với trải nghiệm như app native.
- [ ] Khả năng ôn tập Flashcard ngoại tuyến (**Offline-first sync** với IndexedDB) khi không có kết nối Internet.
- [ ] Tùy chọn ứng dụng native di động với React Native / Expo.

#### 2. Tiện ích Mở rộng trình duyệt (Browser Extension)
- [ ] Chrome / Edge Extension cho phép gửi bài báo, tài liệu nghiên cứu trên mạng, hoặc video bài giảng YouTube trực tiếp vào một cuộc trò chuyện trong AI Study Assistant để phân tích ngay lập tức.

#### 3. Tối ưu hóa Hiệu năng & Mở rộng Hạ tầng
- [ ] **Semantic Caching**: Lưu bộ nhớ đệm ngữ nghĩa cho các câu hỏi phổ biến qua Redis, tiết kiệm chi phí gọi API và tăng tốc độ phản hồi tức thì.
- [ ] **HyDE & Re-ranking**: Ứng dụng kĩ thuật Hypothetical Document Embeddings (HyDE) và mô hình Re-ranker (Cohere / Cross-Encoder) để nâng cao độ chính xác truy xuất RAG đối với các tài liệu học thuật phức tạp.
- [ ] Hỗ trợ triển khai trên Kubernetes (Helm charts, HPA tự động co giãn Celery worker theo tải xử lý tài liệu).

---

## 📊 Bảng so sánh tính năng theo các mốc phát triển

| Tính năng | MVP 1.0 / 1.1 | MVP 2.0 | MVP 3.0 | MVP 4.0 |
|---|:---:|:---:|:---:|:---:|
| **Xác thực JWT & Bảo mật người dùng** | ✅ Hoàn thành | 🔄 Mở rộng Google OAuth | — | — |
| **Xử lý PDF & Qdrant RAG (Celery)** | ✅ Hoàn thành | — | — | — |
| **Đa dạng LLM (Ollama, Gemini, OpenAI)** | ✅ Hoàn thành | — | — | — |
| **Mô hình 2 tầng (Conversation & Session)** | ✅ Hoàn thành | — | — | — |
| **Quiz Generator & Chấm điểm tức thì** | ✅ Hoàn thành | ⏳ Export PDF đề thi | ⏳ Live Quiz Battle | — |
| **Flashcard 3D flip + Leitner SRS 5 hộp** | ✅ Hoàn thành | ⏳ Export Anki (`.apkg`) | ⏳ Đọc âm thanh (TTS) | ⏳ Ôn tập Offline |
| **Lộ trình học theo chặng + Bài giảng AI** | ✅ Hoàn thành | ⏳ Export Markdown/PDF | ⏳ Podcast tóm tắt | — |
| **Hỏi đáp AI chuyên sâu theo chặng** | ✅ Hoàn thành | ⏳ Streaming thời gian thực | ⏳ Voice Input (STT) | — |
| **Thống kê tiến trình (Analytics Dashboard)** | 🚧 Stub | ⏳ Hoàn thành 100% | ⏳ Gamification & Badges| — |
| **Streaming Response (SSE / Typewriter)** | ❌ Chưa có | ⏳ Hoàn thành 100% | — | — |
| **Xử lý tài liệu DOCX, TXT, OCR ảnh scan** | ❌ Chỉ có PDF text | ⏳ Hoàn thành 100% | — | — |
| **Sơ đồ tư duy trực quan (Mindmap)** | ❌ Chưa có | ⏳ Hoàn thành 100% | — | — |
| **Gia sư giọng nói (Voice Tutor - STT/TTS)** | ❌ Chưa có | — | ⏳ Hoàn thành 100% | — |
| **Email nhắc học tự động (Celery Beat)** | 🚧 Stub | — | ⏳ Hoàn thành 100% | — |
| **Học nhóm & Chia sẻ liên kết công khai** | ❌ Chưa có | — | ⏳ Hoàn thành 100% | — |
| **Ứng dụng di động (PWA / Mobile)** | ❌ Web Desktop/Tablet | — | — | ⏳ Hoàn thành 100% |
| **Tiện ích mở rộng trình duyệt (Extension)** | ❌ Chưa có | — | — | ⏳ Hoàn thành 100% |

---

## 🎯 Kế hoạch hành động ưu tiên cho Sprint tiếp theo (MVP 2.0 Kickoff)

1. **Sprint 1 (Tuần 1 - 2)**:
   - [ ] Hoàn thiện backend `progress_service.py` và các API endpoints trong `backend/app/api/v1/progress.py`.
   - [ ] Xây dựng trang Dashboard Thống kê học tập tại `frontend/src/app/(dashboard)/progress/page.tsx` (Streak, biểu đồ hộp Leitner, thời gian học).
2. **Sprint 2 (Tuần 3 - 4)**:
   - [ ] Nâng cấp streaming SSE cho luồng chat RAG chính và tính năng tạo bài giảng theo chặng.
   - [ ] Bổ sung tính năng trích xuất nguồn (Citations chunk & số trang) hiển thị trong bong bóng tin nhắn chat.
3. **Sprint 3 (Tuần 5 - 6)**:
   - [ ] Xây dựng tính năng xuất dữ liệu: Xuất flashcards ra Anki `.apkg` và xuất đề quiz ra PDF.
   - [ ] Nâng cấp bộ nạp tài liệu: hỗ trợ file `.docx` và `.txt`.
