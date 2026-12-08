# 📊 Báo cáo Giai đoạn 2.1 — Sửa gắn nhãn khái niệm theo Knowledge Graph & Kiểm chứng PostgreSQL

> **Dự án:** Moon — AI Study Assistant  
> **Giai đoạn:** Giai đoạn 2.1 (Nâng cấp chất lượng gắn nhãn BKT trước khi chuyển giai đoạn tiếp theo)  
> **Ngày thực hiện:** 2026-12-07  
> **Trạng thái:** ✅ Hoàn thành · **Không bật cờ (`BKT_ENABLED = False`)** · Chờ duyệt bước tiếp theo

---

## 1. Thay đổi đã thực hiện (Ràng buộc gắn nhãn theo Knowledge Graph)

| File | Thay đổi |
|---|---|
| `backend/app/services/bkt_service.py` | Thêm `get_workspace_kg_labels`, `build_kg_concept_instruction`, và `match_allowed_kg_concept`. Khi Workspace **đã có KG**: đưa danh sách node vào prompt yêu cầu LLM **chọn đúng 1 tên trong danh sách hoặc trả `null`**, và backend lọc cứng chỉ chấp nhận tên nằm trong danh sách. Khi **chưa có KG**: đặt `concept = null` (không cho LLM tự bịa tên tự do, không cập nhật BKT). |
| `backend/app/services/quiz_service.py` | Cập nhật `QUIZ_PROMPT`, `_normalize_question`, `generate_quiz`, `generate_quiz_from_context` để chèn danh sách node KG của Workspace và lọc cứng `concept`. |
| `backend/app/services/flashcard_service.py` | Cập nhật `FLASHCARD_PROMPT`, `generate_flashcards`, `generate_flashcards_from_context` theo cùng quy tắc KG-constrained. |
| `backend/app/api/v1/adaptive.py` | Cập nhật `EXERCISE_GEN_PROMPT` và `generate_exercises` theo cùng quy tắc KG-constrained. |
| `backend/tests/test_bkt_mastery.py` | Bổ sung unit tests cho `match_allowed_kg_concept` và `build_kg_concept_instruction` (khớp đúng node, loại bỏ tên tự bịa, trả `None` khi chưa có KG). |
| `benchmarks/run_bkt_phase2_1_eval.py` & `benchmarks/phase2_1_eval.json` | Script & kết quả đo lại trên 36 câu mẫu + so sánh chất lượng sinh Quiz/Flashcard trước/sau. |

---

## 2. Kết quả đo lại gắn nhãn khái niệm trên 36 câu mẫu (`ollama:qwen3:8b`)

So sánh trực tiếp giữa **Giai đoạn 2 (đặt tên tự do)** và **Giai đoạn 2.1 (chọn từ danh sách 10 node KG/Workspace hoặc trả `null`)**:

| Chỉ số (`ollama:qwen3:8b`, 36 câu) | Giai đoạn 2 (tự do) | Giai đoạn 2.1 (ràng buộc KG) |
|---|---:|---:|
| Chọn đúng node chuẩn (trên 30 câu có trong KG) | 21/30 (58.3% tổng 36) | **24/30 (80.0%)** |
| Trả `null` đúng trên 6 câu ngoài tài liệu/KG | *(không tách)* | **6/6 (100.0%)** |
| Trả `null` thận trọng trên 30 câu có trong KG | — | **5/30 (16.7%)** |
| Tổng tỷ lệ `null` (trên 36 câu) | 0/36 | **11/36 (30.6%)** |
| **TỔNG NHÃN SAI (chọn nhầm node khác)** | 15/36 (phân mảnh/sai) | **1/36 (2.8%)** ✅ |

### Liệt kê ĐẦY ĐỦ mọi nhãn SAI (chỉ có 1/36 câu):
| ID | Phạm vi | Nhãn LLM chọn | Nhãn chuẩn | Nguyên nhân |
|---|---|---|---|---|
| `ml_08` | In-scope | `gradient descent` | `scaled dot-product attention` | Câu hỏi diễn đạt gián tiếp (*"Nếu không chia cho căn bậc hai kích thước chiều khóa trước khi tính softmax trong cơ chế chú ý thì **gradient** sẽ gặp trục trặc gì?"*) khiến model bị kéo theo từ `"gradient"` sang node `Gradient Descent`. |

*Đánh giá:* Đạt sát mục tiêu **"nhãn sai gần 0 (1/36 = 2.8%), chấp nhận nhiều null (30.6%)"**, triệt tiêu 100% tình trạng phân mảnh tên khái niệm và 100% không gắn nhãn bừa cho 6 câu ngoài tài liệu.

---

## 3. Kết quả chạy thật Alembic `upgrade` / `downgrade` / `upgrade` trên PostgreSQL 16

Chạy thật trong Docker đối với dịch vụ `postgres` (`PostgresqlImpl`):
```bash
docker compose run --rm --no-deps -e RUN_MIGRATIONS=false backend sh -c \
  "alembic upgrade head && alembic current && alembic downgrade i9e6a3b17f85 && alembic current && alembic upgrade head && alembic current"
```

Kết quả thực tế (exit code `0`, 0 lỗi):
```text
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Running upgrade i9e6a3b17f85 -> j0f7b4c28a96, Add BKT concept_mastery, bkt_daily_item_logs, and nullable concept columns on quiz_questions & flashcards.
j0f7b4c28a96 (head)
INFO  [alembic.runtime.migration] Running downgrade j0f7b4c28a96 -> i9e6a3b17f85, Add BKT concept_mastery, bkt_daily_item_logs, and nullable concept columns on quiz_questions & flashcards.
i9e6a3b17f85
INFO  [alembic.runtime.migration] Running upgrade i9e6a3b17f85 -> j0f7b4c28a96, Add BKT concept_mastery, bkt_daily_item_logs, and nullable concept columns on quiz_questions & flashcards.
j0f7b4c28a96 (head)
```

---

## 4. Tham số `guess` cho Flashcard & Kiểm chứng chất lượng sinh Quiz/Flashcard

### 4.1. Tham số `guess` dùng cho Flashcard
- Trong `backend/app/services/flashcard_service.py`, `review_flashcard` truyền `question_type="OPEN"` vào `bkt_service.record_bkt_observation(...)` → áp dụng **`BKT_GUESS_OPEN = 0.10`** (10%).
- **Lý do:** Ôn Flashcard là tự nhớ lại (active recall) trước khi lật thẻ, không có 4 đáp án trắc nghiệm để khoanh bừa (như MCQ `0.25`) hay đoán 50/50 (như Đúng/Sai `0.50`), nên xác suất đoán đúng ngẫu nhiên thấp (`0.10`). Ghi chú: người dùng tự đánh giá chủ quan nên vẫn có thể có thiên lệch tự tin — đã được nêu rõ trong `disclaimer` tham số chưa hiệu chỉnh.

### 4.2. So sánh chất lượng sinh Quiz & Flashcard TRƯỚC vs. SAU khi thêm `concept` (`ollama:qwen3:8b`)
Cùng đầu vào 5 chunk đầu của `Giao_trinh_Machine_Learning_Co_Ban.pdf`:

| Loại học liệu | Trước (không có `concept`) | Sau (có `concept` ràng buộc KG) |
|---|---|---|
| **Quiz (3 câu MCQ)** | **3/3** câu hợp lệ, đủ 4 lựa chọn, có giải thích | **3/3** câu hợp lệ, đủ 4 lựa chọn, có giải thích; gắn nhãn `['gradient descent', 'hồi quy tuyến tính', 'overfitting']` |
| **Flashcards (3 thẻ)** | **3/3** thẻ hợp lệ, đủ `front`/`back`/`mnemonic_hint` | **3/3** thẻ hợp lệ, đủ `front`/`back`/`mnemonic_hint` (giữ nguyên LaTeX `$\\hat{y} = w^T x + b$`); gắn nhãn `['hồi quy tuyến tính', 'gradient descent', 'overfitting']` |

**Trích mẫu đối chiếu:**
- *Quiz sau:* `"Kỹ thuật nào giúp giảm hiện tượng overfitting bằng cách làm cho mô hình không quá phụ thuộc vào các đặc trưng cụ thể?"` → Đáp án: `"Dropout"` · `concept: "overfitting"`.
- *Flashcard sau:* `front: "Hồi quy tuyến tính là gì?"` · `back: "Hồi quy tuyến tính là phương pháp dự đoán $\hat{y} = w^T x + b$ bằng cách tối thiểu hóa Mean Squared Error."` · `concept: "hồi quy tuyến tính"`.
- **Kết luận:** Chất lượng sinh Quiz và Flashcards **không hề suy giảm** khi bổ sung trường `concept` ràng buộc theo danh sách node KG. *(Lưu ý nhỏ phát hiện trong thực nghiệm: đôi khi `qwen3:8b` xuất backslash LaTeX đơn `\sigma` trong JSON không escape kép; đã ghi nhận để giữ phòng vệ parser).*

---

## 5. Mô tả giao diện Node Knowledge Graph sau khi tô màu BKT

Trong `frontend/src/components/study/KnowledgeGraphViewer.tsx`:
- **Tô màu trực tiếp trên SVG Node** theo `p_known_estimate` (làm tròn 0.05):
  - **Đỏ (`weak` — Cần ôn, `p_known_estimate < 0.45`)**: nền `rgba(244, 63, 94, 0.16)`, viền `#fb7185` (`rgba(251, 113, 133, 0.55)`).
  - **Vàng (`learning` — Đang học, `0.45 <= p_known_estimate < 0.75`)**: nền `rgba(245, 158, 11, 0.16)`, viền `#fbbf24` (`rgba(251, 191, 36, 0.55)`).
  - **Xanh lá (`mastered` — Đã nắm vững, `p_known_estimate >= 0.75`)**: nền `rgba(34, 197, 94, 0.16)`, viền `#4ade80` (`rgba(74, 222, 128, 0.55)`).
  - **Node chưa có dữ liệu BKT (`attempts == 0` hoặc `BKT_ENABLED=False`)**: giữ nguyên màu mặc định hiện tại (không đổi giao diện cũ).
- **Panel Chi tiết khái niệm (Node Details)** bên phải đồ thị: khi bấm vào 1 node có dữ liệu BKT, hiển thị thêm một hộp nổi bật màu tím nhạt (`rgba(139, 92, 246, 0.12)`) ngay dưới phần mô tả:
  - Dòng trên: **`Ước lượng BKT: Yếu / Trung bình / Vững / Chưa đủ dữ liệu`** (trái) và **`~XX% (N lần)`** làm tròn 0.05 (phải).
  - Dòng dưới (chữ nhỏ): *"Mức nắm vững là ước lượng từ Bayesian Knowledge Tracing (BKT) với tham số khởi đầu (p_init=0.20, learn=0.15, slip=0.10), chưa hiệu chỉnh theo dữ liệu học tập thực tế."*

---

## 6. Kết quả Pytest & Bước tiếp theo

- **Pytest:** **29/29 tests PASSED** trong `55.23s`.
- **Cờ cấu hình:** `BKT_ENABLED = False` (chưa bật).
- **Chờ bạn xác nhận bước tiếp theo:** chuyển sang **Giai đoạn 3 (Cross-encoder re-ranking)** hay bỏ qua Giai đoạn 3 để sang **Giai đoạn 4 (Self-RAG bản mô phỏng)**?
