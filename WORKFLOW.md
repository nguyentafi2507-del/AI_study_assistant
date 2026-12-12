# 🔄 Luồng hoạt động — Moon (AI Study Assistant)

> Tài liệu này mô tả **cách Moon vận hành từ góc nhìn người dùng đến hệ thống phía sau** bằng ngôn ngữ đơn giản, dễ theo dõi.

---

## 🗺️ 1. Tổng quan hành trình học tập trên Moon

```mermaid
flowchart LR
    A["1. Đăng nhập"] --> B["2. Chọn / Tạo Không gian học tập"]
    B --> C["3. Tải tài liệu môn học"]
    C --> D["4. Học cùng Moon AI"]
    D --> E["Chat & Hỏi đáp"]
    D --> F["Quiz · Thi thử · Bài tập"]
    D --> G["Flashcards 3D · Lộ trình"]
    D --> H["Lịch học · Mục tiêu · Thống kê"]
```

- Mọi dữ liệu đều được **tách riêng theo từng người dùng và từng Không gian học tập (Workspace)** — tài liệu môn Toán không bao giờ bị trộn sang môn Mạng máy tính, và người dùng khác không thể truy cập dữ liệu của bạn.
- Khi đang ở trong một Không gian học tập, **Moon AI tự động đọc toàn bộ tài liệu đã sẵn sàng trong không gian đó**, bạn không cần gắn thẻ thủ công từng file.

---

## 📄 2. Luồng Tải lên & Duyệt tài liệu

Khi bạn tải lên file **PDF, Word (`.docx`), TXT/Markdown, EPUB hoặc ảnh chụp/scan**:

```mermaid
flowchart TD
    U["Người dùng tải file lên"] --> S["Kiểm tra an toàn file<br/>(định dạng thật, dung lượng, số trang, chống trùng)"]
    S --> E["Đọc nội dung văn bản<br/>(PDF / Word / EPUB hoặc OCR nếu là ảnh scan)"]
    E --> C{"AI phân loại độ liên quan<br/>với Không gian học tập"}
    C -->|"Đúng chủ đề"| OK["Tự động duyệt"]
    C -->|"Cần xem lại / Lệch chủ đề"| P["Chờ người dùng xác nhận<br/>(Duyệt hoặc Từ chối)"]
    P -->|"Bấm Duyệt"| OK
    P -->|"Bấm Từ chối"| R["Giữ file an toàn,<br/>AI không đọc nội dung"]
    OK --> I["Chia nhỏ đoạn văn + Đánh số trang<br/>→ Lưu vào kho tìm kiếm (Qdrant + PostgreSQL)"]
    I --> RD["Trạng thái: Sẵn sàng"]
```

- **Chạy nền linh hoạt:**
  - Khi chạy đầy đủ bằng Docker (local / server có RAM lớn): việc đọc & nạp tài liệu chạy qua **Celery Worker**.
  - Khi chạy trên **Render Free (512 MB RAM)**: hệ thống tự chạy nền ngay trong web server (tối đa 1 file nặng/lúc để không bao giờ bị tràn RAM).
- **Bảo vệ dữ liệu:** Chỉ những tài liệu ở trạng thái **Đã duyệt & Sẵn sàng** mới được AI sử dụng. Nếu bạn xóa tài liệu vào Thùng rác, AI sẽ ngừng đọc ngay lập tức và báo rõ file đã bị xóa (có thể khôi phục tại *Trung tâm học tập → Thùng rác*).

---

## 💬 3. Luồng Trò chuyện với Moon AI

Mỗi khi bạn gửi một câu hỏi trong khung Chat:

```mermaid
flowchart TD
    Q["Người dùng gửi câu hỏi"] --> G1{"Kiểm tra giới hạn tải<br/>& phạm vi chủ đề"}
    G1 -->|"Ngoài chủ đề<br/>(khi bật Scope Guard)"| R1["Từ chối lịch sự, ngắn gọn<br/>(không tốn lượt gọi AI)"]
    G1 -->|"Hợp lệ"| G2["Xác định ngữ cảnh<br/>• Lịch sử hội thoại gần nhất<br/>• Tài liệu sẵn sàng trong Workspace<br/>• Chế độ gia sư & ngôn ngữ"]
    G2 --> A["Moon AI Agent xử lý"]
    A --> T["Chủ động dùng công cụ khi cần:<br/>Tra cứu tài liệu · Tóm tắt · Tạo Quiz/Flashcards<br/>Vẽ sơ đồ tư duy · Xuất file PDF/Word/Excel"]
    T --> F["Lọc chất lượng đầu ra<br/>• Ẩn nguồn trích dẫn nếu không liên quan<br/>• Tách rõ phần 'Bổ sung ngoài tài liệu'<br/>• Không lộ tên công cụ nội bộ"]
    F --> UI["Hiển thị trực tiếp (Streaming):<br/>Quá trình suy nghĩ → Câu trả lời Markdown/LaTeX → Nguồn & File"]
```

### Các điểm đáng chú ý trong khung Chat
- **Quá trình suy nghĩ:** Giao diện hiển thị khung *Quá trình suy nghĩ* có thể mở rộng/thu gọn (giống GPT / Claude / Gemini) thay vì các nhãn kỹ thuật rườm rà.
- **5 chế độ Gia sư:** *Gia sư chuẩn, Socratic gợi mở, Giải thích đơn giản (ELI5), Luyện thi, Phản biện* — đổi trực tiếp ngay trong cuộc trò chuyện.
- **Tìm kiếm thông minh:** Kết hợp tìm theo ngữ nghĩa (**Qdrant Vector**) và tìm theo từ khóa (**BM25**), sau đó lọc lại để chỉ giữ những đoạn thực sự liên quan đến câu hỏi.
- **Phản hồi theo yêu cầu:** Hỏi *"ngắn gọn"* thì trả lời súc tích; hỏi *"theo tài liệu"* thì tách rõ phần nào từ tài liệu và phần nào là kiến thức bổ sung bên ngoài.

---

## 🎓 4. Luồng Học tập, Ôn luyện & Xuất tài liệu

Bên trong mỗi Không gian học tập, bạn có thể dùng các công cụ học tập liên kết chặt với nhau:

1. **Quiz, Thi thử & Bài tập tương tác:**
   - Tạo Quiz trắc nghiệm bằng AI hoặc tự nhập thủ công; câu làm sai có thể chuyển thành bộ Flashcards chỉ với 1 bấm.
   - **Thi thử bấm giờ:** hỗ trợ nhiều dạng (*Trắc nghiệm, Điền khuyết, Tự luận, Kết hợp*), nộp bài xong được AI chấm điểm và nhận xét chi tiết.
   - **Bài tập tương tác:** có gợi ý từng bước và chấm điểm công bằng khi hoàn thành.
2. **Flashcards 3D & Lặp lại ngắt quãng (Leitner 5 hộp):**
   - Lật thẻ 3D (mượt trên cả iPhone/Safari và máy tính), đánh giá 4 mức (*Không nhớ / Khó nhớ / Nhớ được / Rất tốt*) để hệ thống tự hẹn ngày ôn tiếp theo.
3. **Lộ trình học (Roadmap) & Soạn bài giảng:**
   - Chia mục tiêu môn học thành từng chặng; mở từng chặng để đọc bài giảng chi tiết có công thức LaTeX và hỏi đáp ngay bên cạnh.
4. **Ôn tập thông minh (Adaptive Studio):**
   - Gợi ý phần kiến thức còn yếu, vẽ **Đồ thị kiến thức** (có chế độ xem *Đồ thị* và *Danh sách* cho điện thoại), **Lập lịch học AI** gom theo từng mục tiêu, và **Ghi chú thông minh**.
5. **Xuất file & Sơ đồ tư duy:**
   - Xuất bài giảng, tóm tắt, Quiz, Flashcards, Lộ trình ra **PDF, Word, Excel, CSV, Anki (`.apkg`)** và xem trước PDF ngay trong ứng dụng.

---

## 📅 5. Luồng Trung tâm học tập, Lịch & Thông báo

```mermaid
flowchart LR
    P["Lịch học AI<br/>(AI Study Planner)"] --> CAL["Lịch học & Ôn tập"]
    G["Mục tiêu học tập<br/>(6 chu kỳ)"] --> CAL
    FC["Thẻ Flashcards<br/>đến hạn ôn"] --> CAL
    LP["Hạn chót<br/>Lộ trình học"] --> CAL
    CAL --> BELL["Chuông thông báo<br/>(góc trên màn hình)"]
```

- Khi bạn tạo **Mục tiêu học tập** (theo *ngày, 3 ngày, tuần, 2 tuần, tháng hoặc quý*) hoặc tạo **Lịch học AI**, hệ thống tự động gắn lên **Lịch học & Ôn tập** và nhắc nhở qua **Chuông thông báo**.
- Ngoài ra Trung tâm học tập còn có **Đánh dấu (Bookmarks)**, **Hồ sơ trí nhớ AI**, **Thùng rác khôi phục** và **Sao lưu / Khôi phục JSON**.

---

## ⚙️ 6. Ba chế độ cấu hình (`MOON_PROFILE`)

Để dễ chuyển đổi giữa máy cá nhân và triển khai miễn phí trên Internet mà **không cần sửa mã**, Moon dùng 1 biến duy nhất `MOON_PROFILE` trong file `.env`:

| Chế độ | Khi nào dùng? | Điểm khác biệt chính |
|---|---|---|
| `safe` *(mặc định)* | Chạy thử cơ bản, giữ nguyên hành vi gốc | Mọi cờ nâng cao đều tắt |
| `recommended` | Chạy trên máy cá nhân / Docker đầy đủ | Bật trí nhớ hội thoại, lọc nguồn sai ngữ cảnh, nhận diện file đã xóa, rút gọn độ trễ tóm tắt, bảo vệ quá tải |
| `render_free` | Triển khai miễn phí 100% (Render Free 512 MB RAM) | Bật đủ các tối ưu của `recommended` + **bảo mật Production**, **giới hạn RAM chống sập**, **chạy tác vụ nền nội tuyến** (không cần Celery Worker riêng) và **lưu file qua S3/R2** |

- Xem trước các cờ sẽ thay đổi: `python scripts/apply_profile.py render_free`
- Hướng dẫn triển khai miễn phí chi tiết: xem [docs/DEPLOY_RENDER.md](docs/DEPLOY_RENDER.md).
