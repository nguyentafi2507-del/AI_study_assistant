# 📊 Báo cáo Giai đoạn 2.2 — Chốt tích hợp BKT & Đóng phạm vi nghiên cứu

> **Dự án:** Moon — AI Study Assistant  
> **Giai đoạn:** Giai đoạn 2.2 (Chốt kỹ thuật, kiểm thử biên & cập nhật lộ trình)  
> **Ngày thực hiện:** 2026-12-08  
> **Trạng thái:** ✅ Hoàn thành · **Không bật mặc định bất kỳ cờ nào**

---

## 1. Xử lý backslash LaTeX đơn trong `parse_llm_json`

- **File đã sửa:** `backend/app/services/session_utils.py`
- **Vấn đề thực tế gặp ở Giai đoạn 2.1:** Khi `ollama:qwen3:8b` sinh JSON chứa công thức LaTeX với backslash đơn như `\sigma(z)`, `\frac{1}{1+e^{-z}}`, `\theta_{t+1}`, `\nabla_\theta`, `\hat{y}`, hàm `json.loads` chuẩn gặp 2 lỗi:
  1. Nổ `JSONDecodeError: Invalid \escape` với các lệnh như `\sigma`, `\hat`, `\sum`, `\int`, `\sqrt`.
  2. Âm thầm biến các lệnh bắt đầu bằng `f / t / b / n / r` (như `\frac`, `\theta`, `\beta`, `\nabla`, `\rho`) thành ký tự điều khiển (`\x0c`, `\t`, `\x08`, `\n`, `\r`) làm hỏng công thức KaTeX!
- **Cách xử lý đã triển khai (`_repair_latex_backslashes_in_json`):**
  1. Dùng regex `_LATEX_COLLISION_RE` chỉ double-escape các lệnh LaTeX bắt đầu bằng `f/t/b/n/r` (`\frac`, `\forall`, `\theta`, `\text`, `\times`, `\to`, `\tau`, `\beta`, `\begin`, `\boxed`, `\nabla`, `\neq`, `\nu`, `\rho`, `\right`, `\rangle`, `\rightarrow`...) khi đứng sau số lẻ dấu `\`.
  2. Dùng regex `_INVALID_JSON_ESCAPE_RE` double-escape mọi backslash đơn không phải escape JSON hợp lệ (`"`, `\`, `/`, `b`, `f`, `n`, `r`, `t`, `uXXXX`).
  3. Giữ nguyên mọi escape JSON hợp lệ (`\n`, `\t`, `\"`, `\\`) và các chuỗi đã double-escape (`\\frac`).
- **Kiểm chứng bằng mẫu lỗi thật:** `test_parse_llm_json_handles_single_backslash_latex_real_sample` trong `backend/tests/test_bkt_mastery.py` xác nhận parse thành công và giữ nguyên vẹn `\sigma(z)`, `\frac{1}{1 + e^{-z}}`, `\theta_{t+1}`, `\nabla_\theta`, `\hat{y}`.

---

## 2. Xử lý `concept_mastery` khi người dùng tạo lại Knowledge Graph & đổi tên node

- **Lựa chọn triển khai:** **Giữ nguyên bản ghi `concept_mastery` cũ và đánh dấu `"node cũ"` (`is_legacy_node: true`, `node_status: "legacy"`).**
- **Lý do chọn giữ & đánh dấu thay vì tự động ánh xạ sang node gần nhất:**
  - Không làm mất dữ liệu lịch sử luyện tập của người học.
  - Tránh gộp nhầm hai khái niệm khác nhau khi KG mới chia tách hoặc đổi cấu trúc (tránh sai lệch `p_known`).
  - Nếu KG sau đó tạo lại có đúng tên node cũ, bản ghi tự động chuyển lại thành `node_status: "active"` mà không mất tiến độ.
- **Chi tiết kỹ thuật (`backend/app/services/bkt_service.py`):**
  - `_load_workspace_kg_snapshots` chỉ đọc **KG mới nhất** (`limit(1)`) làm tập node đang hoạt động của Workspace.
  - `list_concept_mastery` trả thêm `has_knowledge_graph` ở cấp response và `is_legacy_node` / `node_status` (`"active"` | `"legacy"`) cho từng khái niệm.
- **Kiểm chứng:** `test_bkt_kg_regeneration_marks_legacy_nodes` tạo KG v1 (`Gradient Descent`) → ghi BKT → tạo lại KG v2 (`Tối ưu hóa`, `Overfitting`) → xác nhận `"gradient descent"` được giữ nguyên `attempts=1`, `is_legacy_node=True`, `node_status="legacy"`.

---

## 3. Gợi ý tạo Knowledge Graph trên trang Adaptive

- **File đã sửa:** `frontend/src/app/(dashboard)/chat/[chatId]/adaptive/page.tsx`
- Khi Workspace chưa có Knowledge Graph (`!kg.isLoading && !kg.data`), trang Adaptive hiển thị banner gọn ở đầu tab *Học thích ứng*:
  > **"Tạo Knowledge Graph để theo dõi mức nắm vững theo khái niệm"** kèm nút chuyển nhanh **`Tạo ngay →`** sang tab *Đồ thị kiến thức*.

---

## 4. Ảnh minh họa Đồ thị Kiến thức tô màu BKT với dữ liệu mẫu

![BKT Knowledge Graph Preview](./bkt_kg_preview.png)

*Hình minh họa (`benchmarks/bkt_kg_preview.png`) thể hiện đúng bảng màu & bố cục của `KnowledgeGraphViewer.tsx`:*
- **Xanh lá (`Vững`, $\ge 75\%$):** `Hồi quy tuyến tính` (~85%, 7 lần)
- **Vàng (`Trung bình`, $45\text{--}74\%$):** `Hồi quy Logistic` (~60%, 5 lần)
- **Đỏ (`Yếu`, $< 45\%$):** `Gradient Descent` (~30%, 4 lần — đang chọn) và `Backpropagation` (~35%, 3 lần)
- **Màu gốc (chưa có dữ liệu BKT):** `Scaled Dot-Product`
- **Panel chi tiết bên phải:** Hiển thị hộp **`Ước lượng BKT: Yếu · ~30% (4 lần)`**, dòng ghi chú tham số khởi đầu chưa hiệu chỉnh theo dữ liệu thật, cùng đề xuất ưu tiên ôn khái niệm tiên quyết đang yếu.

---

## 5. Cập nhật `ROADMAP.md` (Đóng phạm vi Giai đoạn 3 & 4 theo số liệu)

Đã cập nhật mục 5 trong `ROADMAP.md`:
- **Giai đoạn 3 — Cross-encoder Re-ranking: KHÔNG LÀM.**
  - *Số liệu:* Reranker luật đạt `Hit@8 = 96.7%` (29/30) trên corpus 199 chunks (19 câu diễn đạt khác từ vựng) với độ trễ chỉ `1.86 ms` p50 / `2.21 ms` p95.
  - *Điều kiện xem lại:* Tài liệu thật dài hàng trăm trang làm `Hit@8 < 90%` hoặc `MRR < 0.60`.
- **Giai đoạn 4 — Self-RAG bản mô phỏng: KHÔNG LÀM.**
  - *Số liệu:* LLM thật `ollama:qwen3:8b` (3 runs, 108 lượt) đạt **`100.0% ± 0.0%` từ chối bịa (6/6 câu ngoài tài liệu)** và **`97.2% ± 0.0%` bám nguồn** với `1.00` lượt gọi LLM/lượt (`p95 = 3.77s`).
  - *Điều kiện xem lại:* Đổi sang model có tỷ lệ bịa đặt > 10% hoặc xuất hiện nhiều trường hợp pretraining leakage trên dữ liệu thật.
- **GraphRAG-lite** và **Semantic Cache (GPTCache):** Giữ nguyên mục thiết kế (không code) trong `ROADMAP.md`.

---

## 6. Kiểm chứng tổng kết & Trạng thái cờ cấu hình

- **Pytest:** **31/31 tests PASSED** (`29` test cũ + `2` test mới của Giai đoạn 2.2) trong `66.24s`.
- **Frontend TypeScript (`npx tsc --noEmit`):** **0 lỗi**.
- **Trạng thái toàn bộ feature flags (mặc định TẮT, không đổi hành vi người dùng hiện tại):**
  - `RAG_CONTEXT_REORDER = False` · `RAG_CONTEXT_TOP_K = 8`
  - `BKT_ENABLED = False`
  - `RERANKER_MODE = "rule"`
  - `SELF_RAG_RELEVANCE_GRADING = False` · `SELF_RAG_GROUNDING_CHECK = False`
