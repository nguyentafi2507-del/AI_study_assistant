# YÊU CẦU TRIỂN KHAI: Tích hợp kỹ thuật từ bài báo vào Moon AI Study Assistant (theo từng giai đoạn)

> Đưa toàn bộ file này cho AI code. Hãy đọc kỹ **Nguyên tắc chung** trước khi viết bất kỳ dòng code nào.

## 0. Bối cảnh

Moon là ứng dụng trợ lý học tập AI. Stack: FastAPI async + SQLAlchemy 2.0 + Alembic (hiện 10 migrations, 21 model) trên PostgreSQL 16; Qdrant (vector); Redis + Celery; LangGraph multi-agent (Planner → Solver → MAGiCore Reviewer → Refiner → Evaluator); Hybrid Search (Vector + BM25 tiếng Việt → RRF k=60 → Reranker đa tín hiệu); Knowledge Graph theo Workspace; Quiz / Flashcards (Leitner SRS) / Learning Path / Mock Exam; Adaptive Engine dựa trên ngưỡng điểm; Frontend Next.js 16. Có sẵn Pytest (4 files · 13 tests) và `test_e2e_and_benchmark.py`.

Hãy đọc `STRUCTURE.md`, `ROADMAP.md`, `WORKFLOW.md` và **tự khảo sát code thực tế** để tìm đúng file/hàm. **Không đoán đường dẫn hay tên hàm.** Nếu không tìm thấy, hỏi lại tôi.

## 1. Mục tiêu

Tích hợp có kiểm soát 5 ý tưởng từ bài báo, mỗi ý tưởng độc lập, đo được, bật/tắt được:

| Giai đoạn | Bài báo | Nội dung |
|---|---|---|
| 1 | Liu 2023, *Lost in the Middle* | Sắp xếp lại thứ tự chunk trong prompt, giảm k |
| 2 | Corbett & Anderson 1994, *BKT* | Theo dõi mức nắm vững theo từng khái niệm |
| 3 | Nogueira & Cho 2019, *BERT Re-ranking* | Cross-encoder rerank (tùy chọn, có fallback) |
| 4 | Asai 2023, *Self-RAG* | Bản mô phỏng nhẹ bằng node LangGraph |
| 5 | Edge 2024, *GraphRAG* | Bản nhẹ, **chỉ làm khi tôi yêu cầu rõ** |
| (không làm) | Bang 2023, *GPTCache* | Chỉ ghi thiết kế, **không code** |

## 2. Nguyên tắc chung (BẮT BUỘC)

1. **Làm tuần tự, dừng sau mỗi giai đoạn.** Hoàn thành một giai đoạn, chạy test và đánh giá, báo cáo kết quả, rồi **chờ tôi xác nhận** mới sang giai đoạn kế. Không làm gộp nhiều giai đoạn trong một lượt.
2. **Feature flag cho mọi tính năng.** Thêm vào cấu hình (env + settings), mặc định **TẮT** (trừ khi giai đoạn nói khác). Khi tắt, hành vi phải **y hệt hiện tại**.
3. **Không để các hạn chế chồng lên nhau.** Mỗi tính năng phải chạy đúng khi các tính năng khác tắt. Không giai đoạn nào được phụ thuộc cứng vào giai đoạn khác.
4. **Có đường lui.** Mọi thành phần mới thất bại (model chưa tải, LLM lỗi, timeout) phải **tự quay về hành vi cũ** và ghi log, không được làm hỏng lượt chat.
5. **Không phá vỡ bảo mật hiện có.** Giữ nguyên `AgentContext` xác thực, chỉ truy xuất tài liệu `APPROVED`, khóa theo `user_id` và `deleted_at IS NULL`. Không thêm đường truy xuất nào bỏ qua `authorized_document_ids`.
6. **Đo trước, đo sau.** Mỗi giai đoạn phải có số liệu so với baseline (xem Giai đoạn 0). Nếu không cải thiện hoặc vượt ngân sách độ trễ, **để flag tắt và báo cáo**, đừng cố ép bật.
7. **Thay đổi nhỏ, dễ review.** Không refactor ngoài phạm vi. Không đổi tên, di chuyển file không cần thiết. Mọi thay đổi DB phải qua Alembic migration mới (đánh số tiếp theo, có `downgrade`).
8. **Test cho mọi thứ mới.** Thêm test Pytest; toàn bộ 13 test cũ phải vẫn qua.
9. **Cập nhật tài liệu** (`STRUCTURE.md`, `WORKFLOW.md`, `ROADMAP.md`) ở cuối mỗi giai đoạn, chỉ phần liên quan.
10. **Không bịa số liệu.** Mọi con số báo cáo phải đến từ lần chạy thật; nếu không chạy được, nói rõ.

## 3. Giai đoạn 0: Nền tảng đo lường và cờ cấu hình (làm TRƯỚC TIÊN)

**Mục tiêu:** có thước đo để biết các giai đoạn sau có giúp ích hay không.

Việc cần làm:
1. Thêm hệ thống cờ cấu hình, ví dụ:
   - `RAG_CONTEXT_REORDER` (bool, mặc định false)
   - `RAG_CONTEXT_TOP_K` (int, mặc định = giá trị k hiện tại)
   - `BKT_ENABLED` (bool, mặc định false)
   - `RERANKER_MODE` (`rule` | `cross_encoder`, mặc định `rule`)
   - `SELF_RAG_RELEVANCE_GRADING`, `SELF_RAG_GROUNDING_CHECK` (bool, mặc định false)
2. Mở rộng bộ benchmark (dựa trên `test_e2e_and_benchmark.py`):
   - Bộ **30–50 câu hỏi** có đáp án chuẩn và trang nguồn kỳ vọng, trên 2–3 Workspace mẫu (có cả tiếng Việt, có câu công thức LaTeX, có câu mà tài liệu **không** chứa đáp án).
   - Script chạy lại được bằng một lệnh, nhận danh sách cờ, xuất bảng kết quả (JSON + bảng Markdown).
3. Các chỉ số tối thiểu:
   - Độ chính xác truy xuất: hit@k hoặc recall@k theo trang/chunk kỳ vọng.
   - Độ chính xác câu trả lời (so với đáp án chuẩn) và **tỷ lệ bám nguồn** (câu trả lời có được chunk chống lưng không). Có thể dùng cách chấm theo tinh thần RAGAs (faithfulness, context relevance), nhưng lưu ý LLM-chấm-LLM có thiên lệch.
   - Độ trễ: p50 và p95 mỗi lượt, tách riêng thời gian truy xuất và thời gian sinh.
   - Số lần gọi LLM mỗi lượt.
4. **Chạy và lưu baseline** (mọi cờ tắt) vào `benchmarks/baseline.json`. Mọi giai đoạn sau so với file này.

**Tiêu chí hoàn thành:** chạy được baseline, có file kết quả, test cũ qua.

## 4. Giai đoạn 1: Lost in the Middle (rủi ro thấp nhất)

**Ý tưởng:** LLM dùng tốt thông tin ở đầu và cuối ngữ cảnh, kém ở giữa.

Việc cần làm:
1. Viết hàm thuần (pure function) sắp xếp lại danh sách chunk đã xếp hạng: chunk hạng 1 ở đầu, hạng 2 ở cuối, các chunk yếu hơn dồn vào giữa (ví dụ thứ tự 1, 3, 5, …, 6, 4, 2). Đặt ở chỗ build prompt từ kết quả truy xuất.
2. Chỉ áp dụng khi `RAG_CONTEXT_REORDER = true`. **Không đổi điểm số hay thứ tự trả về cho phần hiển thị nguồn (`SourceOut`)**: chỉ đổi thứ tự chunk **bên trong prompt gửi LLM**, người dùng vẫn thấy nguồn theo thứ tự xếp hạng.
3. Cho phép chỉnh `RAG_CONTEXT_TOP_K` (đề xuất thử 5, 8 và giá trị hiện tại).
4. Với chỉ thị quan trọng trong prompt (tutor mode, ngôn ngữ, câu hỏi hiện tại): kiểm tra chúng không bị chôn giữa ngữ cảnh dài, nếu cần đặt ở đầu hoặc cuối.

**Kiểm thử:**
- Unit test hàm sắp xếp (số chunk chẵn/lẻ, 0/1/2 chunk, giữ nguyên tập hợp chunk, không trùng lặp).
- Chạy benchmark ma trận: {reorder tắt/bật} × {k = hiện tại, 8, 5}. Báo cáo bảng.

**Ngưỡng chấp nhận:** không giảm độ chính xác quá 1 điểm phần trăm so với baseline và độ trễ không tăng đáng kể (thực tế gần như không đổi). Chọn cấu hình tốt nhất làm khuyến nghị, **nhưng giữ mặc định tắt cho đến khi tôi duyệt**.

## 5. Giai đoạn 2: BKT, mức nắm vững theo khái niệm

**Ý tưởng:** mỗi khái niệm là một "kỹ năng"; mỗi lần trả lời đúng/sai cập nhật xác suất người học **đã biết** khái niệm đó (Bayesian Knowledge Tracing).

Việc cần làm:
1. **Migration mới** thêm bảng `concept_mastery`: `id`, `user_id`, `workspace_id`, `concept` (chuẩn hóa chữ thường, trim), `p_known` (float 0–1), `attempts` (int), `correct_count` (int), `updated_at`. Ràng buộc duy nhất `(user_id, workspace_id, concept)`, có index phù hợp, `ON DELETE` nhất quán với các bảng hiện có.
2. **Gắn khái niệm cho câu hỏi:** khi AI sinh Quiz, Flashcards, Mock Exam, Exercises, yêu cầu LLM trả thêm trường `concept` cho từng mục. Đối với dữ liệu cũ hoặc tạo thủ công **không có khái niệm**, bỏ qua (không cập nhật BKT), **không được lỗi**. Nếu có thể, ưu tiên ánh xạ về tên node có sẵn trong Knowledge Graph của Workspace để tránh nhiều tên khác nhau cho cùng một khái niệm; nếu không khớp, dùng tên chuẩn hóa như một khái niệm mới.
3. **Hàm BKT thuần** (dễ test): nhận `p_known`, `correct`, `guess`, `slip`, `learn`; trả về `p_known` mới theo công thức chuẩn:
   - đúng: `p' = p(1-s) / [p(1-s) + (1-p)g]`
   - sai: `p' = p·s / [p·s + (1-p)(1-g)]`
   - rồi `p_new = p' + (1-p')·t`
   - Kẹp giá trị trong `[0.001, 0.999]` để tránh suy biến, xử lý an toàn khi mẫu số bằng 0.
4. **Tham số mặc định** đặt trong cấu hình, không hard-code rải rác. Gợi ý khởi đầu: `p_init = 0.2`, `learn = 0.15`, `slip = 0.1`; `guess` theo loại câu (`MCQ` 4 đáp án ≈ 0.25, `TRUE_FALSE` ≈ 0.5, điền khuyết/tự luận ≈ 0.1). Ghi rõ đây là giá trị khởi đầu, chưa hiệu chỉnh.
5. **Điểm cập nhật:** sau khi chấm `QuizAttempt` (cả Mock Exam), sau `flashcards/review` (`forgot`/`hard` coi là sai; `good`/`easy` coi là đúng), và sau chấm Exercise (điểm ≥ ngưỡng cấu hình coi là đúng). Cập nhật trong **cùng transaction** hoặc cơ chế an toàn; lỗi BKT **không được làm hỏng việc nộp bài**.
6. **API:** `GET /api/v1/adaptive/concept-mastery?workspace_id=...` trả danh sách khái niệm + `p_known` + `attempts`, chỉ của người dùng hiện tại.
7. **Tích hợp Adaptive Engine:** khi `BKT_ENABLED`, bổ sung (không thay thế) khuyến nghị: liệt kê khái niệm yếu nhất (`p_known` thấp và `attempts` đủ), ưu tiên khái niệm tiên quyết yếu trước nếu Knowledge Graph có quan hệ tiên quyết. Khi tắt, giữ nguyên logic cũ.
8. **Frontend (tối thiểu):** tô màu node Knowledge Graph theo `p_known` (đỏ → vàng → xanh) và hiện giá trị trong Node Details. Node chưa có dữ liệu giữ màu hiện tại. Không làm thêm màn hình mới ngoài phạm vi.

**Kiểm thử:**
- Unit test công thức (đúng/sai liên tiếp, giá trị biên, khoảng [0,1], đơn điệu hợp lý).
- Test API chỉ trả dữ liệu của chính người dùng; test cô lập giữa các Workspace; test dữ liệu cũ không có `concept`.
- Test nộp Quiz vẫn thành công khi BKT lỗi (giả lập ngoại lệ).

**Ngưỡng chấp nhận:** test qua, migration có downgrade chạy được, không đổi hành vi khi `BKT_ENABLED = false`.

## 6. Giai đoạn 3: Cross-encoder re-ranking (tùy chọn, làm có điều kiện)

**Chỉ làm giai đoạn này nếu** benchmark Giai đoạn 0/1 cho thấy reranker hiện tại hay xếp sai (recall@k thấp hơn kỳ vọng). Nếu không, **bỏ qua và báo cáo**.

Việc cần làm:
1. Thêm lớp reranker cắm được, chọn bằng `RERANKER_MODE`. Giữ nguyên reranker luật hiện tại làm mặc định và làm **fallback**.
2. Cross-encoder: chọn model **đa ngôn ngữ, hỗ trợ tiếng Việt** (ví dụ họ `bge-reranker` của BAAI; hãy kiểm tra tên model và giấy phép thực tế trước khi dùng, không đoán). Tải **lazy** (lần đầu dùng), cache trong bộ nhớ tiến trình, cấu hình tên model và thiết bị (CPU/GPU) qua env.
3. Luồng: RRF lấy top N ứng viên (N cấu hình, đề xuất 20–30) → cross-encoder chấm lại → giữ top k. Giới hạn **số cặp tối đa** và **timeout**; vượt timeout hoặc lỗi thì dùng kết quả reranker luật.
4. Chạy suy luận ở luồng/thread pool, **không chặn event loop** của FastAPI.
5. Không đưa dependency nặng vào đường chạy mặc định nếu flag tắt (import lười).

**Kiểm thử:** test fallback khi model không tải được; test timeout; benchmark so sánh `rule` vs `cross_encoder` về recall@k **và độ trễ p50/p95**.

**Ngưỡng chấp nhận:** recall@k cải thiện có ý nghĩa **và** độ trễ truy xuất thêm nằm trong ngân sách (đề xuất không quá +1.5 giây p95 trên cấu hình triển khai thực của tôi; hỏi tôi nếu cần xác định lại). Nếu không đạt, giữ tắt.

## 7. Giai đoạn 4: Self-RAG bản mô phỏng (chỉ 2 phần có giá trị cao nhất)

**Ý tưởng:** mô phỏng các "token phản tỉnh" bằng node LangGraph dùng LLM chấm, **không huấn luyện model**.

Chỉ cài **hai** thành phần, mỗi cái một cờ riêng:

1. **Chấm độ liên quan (`SELF_RAG_RELEVANCE_GRADING`):** sau khi truy xuất/rerank, một lệnh gọi LLM **gộp** (batch tất cả chunk trong một prompt, không gọi riêng từng chunk) đánh giá chunk nào liên quan. Loại chunk không liên quan. Nếu loại hết: **tối đa MỘT lần** viết lại truy vấn và tìm lại; nếu vẫn không có, trả lời rõ ràng "tài liệu trong phạm vi đã chọn không đề cập", hoặc chuyển nguồn ngoài **chỉ khi** `allow_external` đang bật. Không được tạo vòng lặp vô hạn.
2. **Kiểm tra bám nguồn (`SELF_RAG_GROUNDING_CHECK`):** mở rộng bước `MAGiCore Reviewer` hiện có (không tạo node trùng lặp) để kiểm tra các ý chính của câu trả lời có được chunk nào chống lưng không, và gắn số trang vào ý đó. Chỉ chạy với câu hỏi **dựa trên tài liệu** và bài giảng/giải bài dài, đúng điều kiện Reviewer đang chạy; bỏ qua câu ngắn/xã giao.

**Không làm** (ghi chú cho giai đoạn sau, nếu cần): cổng "có cần truy xuất không" và chấm "hữu ích" riêng (Evaluator hiện có đã gần đủ; có thể chỉ thêm tiêu chí "bám nguồn" vào điểm).

Ràng buộc chung:
- Giới hạn cứng số lần gọi LLM thêm mỗi lượt (đề xuất ≤ 2) và có timeout; lỗi → bỏ qua bước, dùng hành vi cũ.
- Prompt chấm phải an toàn với LaTeX (không dùng `str.format()` trên chuỗi chứa `{}`), theo đúng cách backend hiện đang làm.
- Phát thêm sự kiện SSE **chỉ khi cần** và tương thích ngược với frontend hiện tại.
- Vẫn bị ràng buộc bởi `authorized_document_ids`.

**Kiểm thử:** test trường hợp tài liệu **không** chứa đáp án (hệ thống phải thừa nhận thay vì bịa), test không lặp vô hạn, test lỗi LLM → fallback; benchmark đo thay đổi tỷ lệ bám nguồn, **số lần gọi LLM thêm** và độ trễ p95.

**Ngưỡng chấp nhận:** tỷ lệ bám nguồn tăng rõ rệt, độ trễ trong ngân sách thỏa thuận. Bật từng cờ riêng để xem cái nào đáng giữ.

## 8. Giai đoạn 5: GraphRAG bản nhẹ (CHỈ làm khi tôi yêu cầu riêng)

Không triển khai trong lượt này. Chỉ ghi vào `ROADMAP.md` một mục "GraphRAG-lite: nhóm khái niệm trong Knowledge Graph thành cụm, tóm tắt từng cụm, dùng cho câu hỏi tổng hợp toàn Workspace và để cải thiện Learning Path/Mock Exam". Ghi rõ điều kiện: chỉ đáng khi Workspace có nhiều tài liệu, và chi phí gọi LLM cao nên phải chạy theo yêu cầu người dùng và lưu cache kết quả.

## 9. Ghi chú về Semantic Cache (GPTCache): KHÔNG code

Chỉ viết một mục thiết kế ngắn trong `ROADMAP.md` với các ràng buộc bắt buộc nếu sau này làm:
- Khóa cache gồm `user_id`, `workspace_id`, phạm vi tài liệu, `tutor_mode`, ngôn ngữ, `allow_external`.
- **Tuyệt đối không dùng chung giữa các user.**
- Xóa cache khi tài liệu được thêm/gỡ/duyệt/xóa.
- Không cache lượt có dùng tool, câu phụ thuộc Agent Memory cá nhân, hay nội dung cần ngẫu nhiên.
- Ngưỡng độ giống cao; cẩn trọng với câu có số liệu/công thức.

## 10. Quy trình báo cáo sau MỖI giai đoạn

Sau khi xong một giai đoạn, **dừng lại** và trả về:
1. Danh sách file đã thêm/sửa (đường dẫn thật) và migration mới (nếu có).
2. Cờ cấu hình mới và giá trị mặc định.
3. Kết quả `pytest` (số test qua/tổng).
4. Bảng benchmark so với `baseline.json`: chỉ số chất lượng, độ trễ p50/p95, số lần gọi LLM.
5. Đánh giá thẳng thắn: có đáng bật không, rủi ro còn lại, và việc nào bạn **chưa** kiểm chứng được.
6. Đề xuất giai đoạn kế tiếp và **chờ tôi xác nhận**.

## 11. Thứ tự bật cờ khi triển khai (để không chồng chất)

Sau khi mọi giai đoạn xong, **không bật tất cả cùng lúc**. Bật lần lượt, mỗi bước chạy lại benchmark và chỉ giữ nếu có lợi:

1. `RAG_CONTEXT_REORDER` (+ `RAG_CONTEXT_TOP_K` tối ưu)
2. `BKT_ENABLED` (độc lập với RAG, không ảnh hưởng độ trễ chat)
3. `RERANKER_MODE=cross_encoder` (nếu Giai đoạn 3 đạt ngưỡng)
4. `SELF_RAG_RELEVANCE_GRADING`
5. `SELF_RAG_GROUNDING_CHECK`

Cuối cùng chạy một lần benchmark tổng với cấu hình được chọn, đối chiếu **độ trễ cộng dồn** với ngân sách tổng và báo cáo.

## 12. Điều KHÔNG được làm

- Không bật mặc định bất kỳ cờ nào khi chưa được tôi duyệt.
- Không sửa hay xóa test cũ để cho qua.
- Không thêm dependency nặng vào đường chạy mặc định.
- Không đổi schema hiện có theo cách phá dữ liệu cũ.
- Không làm nhiều giai đoạn trong cùng một lượt.
- Không tự quyết khi thiếu thông tin: hãy hỏi tôi.
