# 📊 Báo cáo Giai đoạn 2 — Bayesian Knowledge Tracing (BKT)

> **Dự án:** Moon — AI Study Assistant  
> **Giai đoạn:** Giai đoạn 2 — Corbett & Anderson (1994), *Bayesian Knowledge Tracing*  
> **Ngày thực hiện:** 2026-12-07  
> **Trạng thái:** ✅ Hoàn thành · **Cờ mặc định: `BKT_ENABLED = False`** · Chờ duyệt chuyển sang Giai đoạn 3/4

---

## 1. Danh sách file đã thêm / sửa & Migration

| File | Trạng thái | Nội dung thay đổi |
|---|---|---|
| `backend/alembic/versions/j0f7b4c28a96_bkt_concept_mastery.py` | **Migration mới** | Thêm bảng `concept_mastery` (ràng buộc duy nhất `(user_id, workspace_id, concept)` + indexes + `ON DELETE CASCADE`), bảng `bkt_daily_item_logs` (chống tính lặp 1 lần/mục/ngày), và cột nullable `concept` trên `quiz_questions`, `flashcards`; có đầy đủ `upgrade()` và `downgrade()`. |
| `backend/app/config.py` & `.env.example` | Đã sửa | Giữ `BKT_ENABLED=False`; bổ sung các tham số BKT cấu hình được: `BKT_P_INIT=0.2`, `BKT_LEARN=0.15`, `BKT_SLIP=0.1`, `BKT_GUESS_MCQ=0.25`, `BKT_GUESS_TRUE_FALSE=0.5`, `BKT_GUESS_OPEN=0.1`, `BKT_EXERCISE_PASS_SCORE=6.0`, `BKT_FLASHCARD_HARD_POLICY="skip"`, `BKT_MIN_ATTEMPTS_FOR_RECOMMENDATION=3`. |
| `backend/app/models/adaptive.py`, `study_content.py`, `__init__.py` | Đã sửa | Thêm ORM `ConceptMastery`, `BktDailyItemLog` và cột nullable `concept` trên `QuizQuestion`, `Flashcard`. |
| `backend/app/services/bkt_service.py` | **Thêm mới** | Hàm thuần `bkt_update` (kẹp `[0.001, 0.999]`, an toàn mẫu số = 0), `normalize_concept`, `resolve_concept_with_kg`, `round_p_known_display` (làm tròn 0.05), `mastery_label`, `record_bkt_observation` (chống lặp trong ngày + an toàn ngoại lệ), `list_concept_mastery`, `get_bkt_adaptive_recommendations` (ưu tiên khái niệm tiên quyết yếu trong KG). |
| `backend/app/services/quiz_service.py` | Đã sửa | Yêu cầu AI gắn thêm trường `concept` tùy chọn cho câu hỏi Quiz và lưu chuẩn hóa. |
| `backend/app/services/flashcard_service.py` | Đã sửa | Yêu cầu AI gắn thêm `concept` cho Flashcard; cập nhật BKT sau `review_flashcard` (`forgot`=sai, `good`/`easy`=đúng, `hard` tuân theo `BKT_FLASHCARD_HARD_POLICY`, mặc định **`skip`** — không cập nhật). |
| `backend/app/services/progress_service.py` | Đã sửa | Sau khi lưu `QuizAttempt` (kể cả Mock Exam), cập nhật BKT cho các câu có `concept` trong khối `try/except` an toàn. |
| `backend/app/api/v1/adaptive.py` | Đã sửa | Thêm `GET /api/v1/adaptive/concept-mastery?workspace_id=...`; bổ sung khuyến nghị BKT vào `GET /adaptive/recommendations` khi `BKT_ENABLED=True` (không thay thế logic cũ); gắn `concept` cho Exercises & cập nhật BKT sau `grade_exercise`. |
| `frontend/src/hooks/useAdaptive.ts`, `KnowledgeGraphViewer.tsx`, `adaptive/page.tsx` | Đã sửa (tối thiểu) | Tô màu node Knowledge Graph theo `p_known_estimate` (đỏ `< 0.45` → vàng `0.45–0.74` → xanh `>= 0.75`), node chưa có dữ liệu giữ nguyên màu cũ; hiển thị nhãn + làm tròn 0.05 + ghi chú *"Ước lượng BKT với tham số khởi đầu, chưa hiệu chỉnh theo dữ liệu thật"* trong Node Details. |
| `backend/tests/test_bkt_mastery.py` | **Thêm mới** | 4 test suites kiểm tra công thức BKT, chuẩn hóa/làm tròn/nhãn, chống lặp trong ngày, khớp node KG, chính sách `hard=skip`, dữ liệu cũ `concept=None`, cô lập user/workspace, và nộp Quiz vẫn thành công khi BKT lỗi. |
| `benchmarks/run_bkt_eval.py` & `benchmarks/phase2_bkt_eval.json` | **Thêm mới** | Script đánh giá chuyên biệt cho BKT (mô phỏng 200 người học có seed + kiểm tra chất lượng gắn nhãn `concept` bằng `ollama:qwen3:8b` trên 36 câu hỏi mẫu). |
| `benchmarks/PHASE2_REPORT.md` | **Thêm mới** | File báo cáo này. |

---

## 2. Lựa chọn thiết kế & Cờ cấu hình mặc định

- **Cờ bật/tắt:** `BKT_ENABLED = False` (khi tắt: không ghi bảng `concept_mastery` / `bkt_daily_item_logs`, không thay đổi API `recommendations` hay hành vi hiện tại).
- **Chính sách Flashcard `hard`:** Mặc định **`BKT_FLASHCARD_HARD_POLICY = "skip"`** (chỉ `forgot` = sai, `good`/`easy` = đúng; `hard` **không cập nhật BKT** để tránh nhiễu ranh giới, có thể đổi sang `"wrong"` qua `.env`).
- **Chống tính lặp trong ngày:** Bảng `bkt_daily_item_logs` giới hạn tối đa **1 lần cập nhật BKT cho mỗi `(item_type, item_key)` mỗi ngày**, ngăn việc ôn lặp lại cùng một thẻ/câu hỏi trong ngày làm thổi phồng `p_known`.
- **Hiển thị tránh độ chính xác giả:** API trả `p_known_estimate` làm tròn về bội số **0.05** cùng nhãn **Chưa đủ dữ liệu / Yếu / Trung bình / Vững** và trường `disclaimer` ghi rõ tham số chưa hiệu chỉnh theo dữ liệu thật.
- **Ngưỡng tối thiểu cho khuyến nghị:** `BKT_MIN_ATTEMPTS_FOR_RECOMMENDATION = 3`. BKT **chỉ thực sự có ý nghĩa khi mỗi khái niệm có đủ tối thiểu 3 lần luyện tập độc lập**; dưới 3 lần, giao diện hiển thị `"Chưa đủ dữ liệu"` và Adaptive Engine không đưa vào khuyến nghị ôn bù.

---

## 3. Kết quả Đánh giá (Không dùng benchmark RAG)

### 3.1. (a) Kiểm thử Pytest & TypeScript
- **Frontend TypeScript (`npx tsc --noEmit`):** **0 lỗi**.
- **Backend Pytest:** **29/29 tests PASSED** (`25` test cũ + `4` test suites mới của Giai đoạn 2) trong `57.44s`.

### 3.2. (b) Mô phỏng người học có tham số biết trước (`benchmarks/phase2_bkt_eval.json`)
Mô phỏng **200 người học**, `seed = 42`, `12` lượt luyện tập/người với tham số thật `p_init = 0.20, learn = 0.15, slip = 0.10, guess = 0.25`:

| Chỉ số mô phỏng | Kết quả đo thực tế |
|---|---:|
| Mọi lượt trả lời đúng đều có $\Delta p_{\text{known}} \ge 0$ | **True (100%)** |
| $\Delta p_{\text{known}}$ trung bình khi trả lời đúng | **+0.1306** |
| $\Delta p_{\text{known}}$ trung bình khi trả lời sai (lúc $p \ge 0.5$) | **-0.2214** |
| Hội tụ sau 12 bước — Nhóm đã nắm vững (179 người) | `mean final p_known` = **0.9678** |
| Hội tụ sau 12 bước — Nhóm chưa nắm vững (21 người) | `mean final p_known` = **0.3966** |
| Chuỗi mẫu (5 đúng liên tiếp rồi 2 sai) | `0.20 → 0.55 → 0.84 → 0.96 → 0.99 → 1.00 → 0.98 → 0.91` |

**Độ chính xác phân loại nắm vững ($p_{\text{known}} \ge 0.5$) theo số lần thử:**
| Số lần thử (`attempts`) | Brier Score (càng thấp càng tốt) | Độ chính xác phân loại |
|---:|---:|---:|
| 1 lần | 0.1934 | 71.0% |
| **3 lần (ngưỡng đề xuất)** | **0.1723** | **73.0%** |
| 6 lần | 0.0970 | 87.5% |
| 12 lần | 0.0382 | 94.0% |

*Nhận xét:* Số liệu mô phỏng xác nhận công thức BKT hoạt động đúng lý thuyết (tăng khi đúng, giảm mạnh khi sai lúc $p$ cao, hội tụ tốt về `0.97` vs `0.40`), đồng thời chứng minh **ở 1–2 lần thử đầu ước lượng còn rất nhiễu**, nên ngưỡng tối thiểu **3 lần thử** trước khi khuyến nghị là cần thiết.

### 3.3. (c) Kiểm tra chất lượng gắn nhãn `concept` của LLM thật (`ollama:qwen3:8b`, 36 câu hỏi mẫu)
| Chỉ số gắn nhãn `concept` (`ollama:qwen3:8b`) | Kết quả |
|---|---:|
| Tỷ lệ trả về đúng định dạng JSON & ngắn gọn ($\le 6$ từ) | **35/36 (97.2%)** |
| Tỷ lệ khớp khái niệm chuẩn (so với danh sách tham chiếu) | **21/36 (58.3%)** |
| Độ trễ trung bình mỗi lần gắn nhãn độc lập | **436.9 ms** *(thực tế chạy gộp trong prompt sinh Quiz/Flashcard nên không tốn thêm lượt gọi LLM)* |

**Phân tích 15/36 câu không khớp tên khái niệm chuẩn:**
- Phần lớn là **cụm từ đồng nghĩa/phân mảnh** do câu hỏi diễn đạt lại không có danh sách node KG làm ngữ cảnh: ví dụ `'nơ-ron bị chết'` (thay vì `'dying relu'`), `'độ lệch lớp'` (thay vì `'mất cân bằng lớp'`), `'thứ tự token'` (thay vì `'positional encoding'`), `'đẩy trang'` (thay vì `'lru'`), `'thời gian truy cập hiệu dụng'` (thay vì `'tlb'`).
- Có 3 câu gắn nhãn quá chung chung: `ml_12` → `'tỷ lệ xác suất'`, `sys_03` → `'cấp số nhân'`, `ml_08` → `'tràn số'`.
- **Hàm ý thực tế:** Khi Workspace đã có Knowledge Graph, cơ chế `resolve_concept_with_kg` giúp gom tên khái niệm về node chuẩn; với Workspace chưa có KG, khái niệm vẫn có thể bị phân mảnh thành 2–3 tên gần nghĩa nếu tạo nhiều Quiz rời rạc.

---

## 4. Đánh giá thẳng thắn & Đề xuất bước tiếp theo

- **Có đáng bật `BKT_ENABLED` không?**
  - **Về mặt kỹ thuật & độ trễ:** Hoàn toàn an toàn để bật (0 thêm lượt gọi LLM trong chat, không ảnh hưởng RAG, lỗi BKT được cô lập hoàn toàn không làm hỏng nộp bài).
  - **Rủi ro/giới hạn còn lại:** (1) Tham số BKT hiện là giá trị khởi đầu chưa hiệu chỉnh theo dữ liệu người học thật; (2) Nếu chưa có Knowledge Graph trong Workspace, LLM nhỏ (`qwen3:8b`) có tỷ lệ phân mảnh tên khái niệm khoảng ~40% khi câu hỏi diễn đạt gián tiếp. Hiện giữ mặc định **`BKT_ENABLED = False`** cho đến khi bạn duyệt bật.
- **Đề xuất bước tiếp theo (Giai đoạn 3 hay chuyển thẳng Giai đoạn 4?):**
  - Theo điều kiện của **Giai đoạn 3 (Cross-encoder re-ranking)**: *"Chỉ làm giai đoạn này nếu benchmark Giai đoạn 0/1 cho thấy reranker hiện tại hay xếp sai (recall@k thấp hơn kỳ vọng). Nếu không, bỏ qua và báo cáo."*
  - Ở Giai đoạn 0.5/1 trên corpus 199 chunks (nhiều nhiễu + 19 câu diễn đạt khác từ vựng), reranker luật hiện tại đạt **Hit@8 = 96.7%** (29/30), chỉ trượt đúng 1 câu (`math_05`), **MRR = 0.6944** (14 câu hạng 1, 11 câu hạng 2, 4 câu hạng 3), với độ trễ chỉ `1.8 ms`. Do đó **Giai đoạn 3 có thể cân nhắc bỏ qua** để chuyển sang **Giai đoạn 4 (Self-RAG bản mô phỏng)** — hoặc nếu bạn vẫn muốn thử nghiệm Cross-encoder để cải thiện `MRR` từ `0.6944` lên cao hơn, mình sẽ làm Giai đoạn 3 trước.

Chờ xác nhận của bạn: **bỏ qua Giai đoạn 3 để sang Giai đoạn 4**, hay **vẫn làm Giai đoạn 3**?
