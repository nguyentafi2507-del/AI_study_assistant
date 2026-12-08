# YÊU CẦU TRIỂN KHAI MỘT LƯỢT: Hoàn tất tích hợp bài báo vào Moon (có cổng quyết định "làm hay bỏ")

> Giao nguyên file này cho AI code, kèm `STRUCTURE.md`, `ROADMAP.md`, `WORKFLOW.md`, `MOON_RESEARCH_INTEGRATION_PROMPT.md` và các báo cáo `benchmarks/PHASE0_5_REPORT.md`, `PHASE1_REPORT.md`, `PHASE2_REPORT.md`.
> Chạy **một lượt liên tục**. Không có điểm dừng để duyệt, nên **cổng quyết định** (mục 3) quyết định bài báo nào được giữ, bài nào bị bỏ. **Bỏ qua một kỹ thuật vì số liệu không ủng hộ là kết quả hợp lệ**, không phải thất bại.

---

## 0. Bối cảnh và các kết luận đã chốt (KHÔNG làm lại)

Moon: FastAPI + SQLAlchemy 2.0 + Alembic (đến migration `j0f7b4c28a96`) / PostgreSQL 16 / Qdrant / Redis + Celery / LangGraph multi-agent / Next.js 16. Có 31 test Pytest, `tsc` sạch, bộ `benchmarks/`.

| Bài báo | Trạng thái | Ghi chú |
|---|---|---|
| Liu 2023, Lost in the Middle | **Đã làm, giữ cờ TẮT** | Không phát hiện hiệu ứng trên 36 câu |
| Corbett & Anderson 1994, BKT | **Đã cài, `BKT_ENABLED=False`** | Còn tồn đọng cần sửa ở Bước 1 |
| Nogueira & Cho 2019, Cross-encoder | **Chưa quyết định** | Mới đề xuất bỏ, dựa trên benchmark TF-IDF chứ chưa phải truy xuất thật |
| Asai 2023, Self-RAG | **Chưa quyết định** | Chấm liên quan: bỏ (từ chối bịa đã 6/6). Kiểm tra bám nguồn: xem Bước 4 |
| Edge 2024, GraphRAG | **Chưa quyết định** | Xem Bước 5 |
| Bang 2023, GPTCache / Semantic Cache | **Chỉ thiết kế, không code** | Rủi ro rò rỉ dữ liệu; chưa có dữ liệu hỏi lặp thật |

Hạn chế đã biết của benchmark hiện tại (phải khắc phục trước khi kết luận tiếp): corpus tự sinh 199 chunk; truy xuất bằng **TF-IDF chứ không qua Qdrant + embedding thật**; chỉ 36 câu (1 câu = 2,8 điểm %); bộ chấm từ khóa nhạy ký hiệu; chỉ số bám nguồn đã biết bị thổi phồng ở `math_05` (đúng nhờ kiến thức sẵn có chứ không nhờ tài liệu).

## 1. Nguyên tắc bất biến

1. **Mọi tính năng nằm sau cờ, mặc định TẮT.** Khi tắt, hành vi y hệt hiện tại.
2. **Mỗi kỹ thuật độc lập**, không phụ thuộc cứng vào kỹ thuật khác.
3. **Mỗi bước một nhánh git** (`paper/<số>-<tên>`); chỉ merge vào `integration/papers-final` khi **qua cổng** (mục 2). Bước bị bỏ hoặc thất bại thì **không merge**.
4. **Không nới lỏng bảo mật:** giữ `AgentContext`, chỉ truy xuất tài liệu `APPROVED`, khóa theo `user_id` và `deleted_at IS NULL`. Mọi bảng/endpoint/cache mới phải có **test cô lập hai user**.
5. Thay đổi DB qua Alembic mới, có `downgrade`, **chạy thật `upgrade → downgrade → upgrade` trên PostgreSQL 16 (Docker)**, dán đầu ra thật vào báo cáo.
6. **Không sửa/xóa test cũ** để cho qua. 31 test hiện tại luôn phải qua.
7. **Không bịa số liệu.** Cái gì không chạy được (thiếu Qdrant, Ollama, GPU) thì ghi **"chưa kiểm chứng"** và bước phụ thuộc là `SKIPPED (thiếu môi trường)`.
8. **Không hỏi lại giữa chừng.** Chọn phương án an toàn và dễ hoàn tác nhất, ghi vào `DECISIONS` trong `PROGRESS.md`.
9. **Chống tự lừa mình:** mẫu nhỏ thì chỉ báo **số câu đổi trạng thái kèm tên câu**, không viết "tăng X%" khi chênh dưới 3 câu. Một chênh lệch dưới 3 câu **không được dùng làm bằng chứng** giữ hay bỏ kỹ thuật.

## 2. Cổng kiểm tra chung và chính sách lỗi

### 2.1. Cổng bắt buộc của mỗi bước trước khi merge
- [ ] `pytest` toàn bộ qua (31 test cũ + test mới), `npx tsc --noEmit` sạch; `next build` nếu đụng frontend.
- [ ] Khi cờ của bước **TẮT**: chạy lại benchmark offline cũ (`benchmarks/baseline.json`) → **không đổi**.
- [ ] Test **lỗi có chủ đích** (giả lập thành phần mới ném ngoại lệ/timeout) chứng minh hệ thống **quay về hành vi cũ**, không hỏng lượt chat.
- [ ] Test cô lập hai user cho mọi thứ mới có dữ liệu theo người dùng.
- [ ] Migration (nếu có) đã chạy thật.

### 2.2. Chính sách lỗi
- Bước lỗi: sửa tối đa 2 lần; vẫn lỗi → hoàn tác nhánh, đánh dấu `FAILED` kèm log thật, **tiếp tục bước độc lập kế tiếp**.
- `PROGRESS.md` cập nhật sau mỗi bước với trạng thái `DONE` / `DECIDED-SKIP (số liệu)` / `FAILED` / `SKIPPED (thiếu môi trường)` / `DESIGN-ONLY`. Bị gián đoạn thì tiếp tục từ file này.

## 3. Cổng quyết định "làm hay bỏ" (đây là phần quan trọng nhất)

| Kỹ thuật | Điều kiện để **thực hiện** | Điều kiện để **giữ** (sau khi đo) | Nếu không đạt |
|---|---|---|---|
| Cross-encoder (Bước 3) | Trên truy xuất **thật (Qdrant + embedding thật)** Hit@8 < 90% **hoặc** MRR < 0,60 | Cải thiện ròng ≥ 3 câu truy xuất đúng (Hit@8) hoặc MRR tăng ≥ 0,05; p95 truy xuất tăng ≤ 1,5 s; không câu nào đổi từ đúng sang sai ở khâu trả lời trừ khi đã giải thích | `DECIDED-SKIP`: không code, ghi số đo thật vào `ROADMAP.md` |
| Kiểm tra bám nguồn nhẹ (Bước 4) | Luôn thực hiện thử nghiệm (rẻ, không thêm LLM) | Phát hiện ≥ 70% ca "đúng nhờ kiến thức sẵn có" **và** báo nhầm ≤ 10% trên câu bám nguồn đúng; không thêm lần gọi LLM; độ trễ thêm ≤ 100 ms | Giữ cờ tắt, ghi số đo |
| Chấm liên quan Self-RAG | **Không làm** (từ chối bịa 6/6 trên LLM thật) | — | Ghi vào `ROADMAP.md` kèm số liệu và điều kiện xem lại |
| GraphRAG-lite (Bước 5) | Workspace mẫu có Knowledge Graph và có thể sinh bộ câu hỏi tổng hợp | Độ phủ chủ đề tăng ≥ 20 điểm % so với RAG thường trên bộ câu hỏi tổng hợp, chi phí/độ trễ chấp nhận được (xem Bước 5) | `DECIDED-SKIP` |
| Semantic Cache / GPTCache (Bước 6) | **Không code** | — | Chỉ cập nhật mục thiết kế |

Các cờ hiện có: `RAG_CONTEXT_REORDER`, `RAG_CONTEXT_TOP_K`, `BKT_ENABLED`, `RERANKER_MODE`, `SELF_RAG_RELEVANCE_GRADING`, `SELF_RAG_GROUNDING_CHECK`. Thêm mới nếu cần: `GRAPHRAG_LITE_ENABLED`. **Tất cả mặc định TẮT**, không có ngoại lệ.

---

## BƯỚC 0: Chuẩn bị
1. Tạo nhánh `integration/papers-final`, tạo `PROGRESS.md` (bảng trạng thái + mục `DECISIONS`).
2. Chạy và lưu baseline: `pytest` (kỳ vọng 31/31), `tsc`, benchmark offline so `benchmarks/baseline.json`. Lệch thì dừng và ghi rõ nguyên nhân (ngoại lệ duy nhất cho phép dừng sớm).
3. Xác nhận môi trường có: Docker + PostgreSQL, **Qdrant**, **mô hình embedding đang dùng trong sản phẩm**, Ollama/API LLM. Ghi cái nào **thiếu**.

## BƯỚC 1: Sửa tồn đọng của BKT (Corbett & Anderson)

1. **Parser LaTeX:** thêm **test âm** cho `parse_llm_json`: JSON **hợp lệ** có `\n` và `\t` thật mà đoạn sau bắt đầu bằng chữ cái (ví dụ `"\nto be continued"`, `"\ntext ..."`, `"\nupdate ..."`, `"\nrule"`, `"\tbeta"`). Kết quả phải **giữ nguyên xuống dòng/tab**, không bị đổi thành `\nu`, `\to`, `\text`, `\tau`, `\right`. Nếu phát hiện lỗi: chỉ nhân đôi `\` khi lệnh LaTeX nằm trong cặp `$...$` hoặc theo sau là `{`, `_`, `^`, `(`. Giữ test dương cũ (`\sigma`, `\frac`, `\theta`, `\nabla`, `\hat`) vẫn qua.
2. **Node legacy:** `get_bkt_adaptive_recommendations` loại node `legacy` khỏi đề xuất ôn tập. Viết test.
3. **Câu đề xuất sai nghĩa:** sửa để đúng quan hệ: A yếu và A là tiên quyết của B → "A đang yếu và là nền tảng của B"; tiên quyết của A yếu → "tiên quyết đang yếu". Test cho cả hai hướng cạnh.
4. **Giao diện:** thêm mũi tên chiều tiên quyết lên cạnh trong `KnowledgeGraphViewer.tsx` (không phá Zoom/Pan/Filter/Search/Highlight); nâng độ tương phản chữ ghi chú nhỏ trong panel BKT (≥ 4.5:1).
5. **Đo lại chất lượng gắn nhãn trên KG thật:** trước đây chọn đúng 24/30 là trên danh sách 10 node khớp sẵn với nhãn chuẩn. Hãy **sinh KG tự động từ tài liệu mẫu bằng chính chức năng sinh KG của Moon** (nhiều node, tên không đều, có node trùng ý), rồi đo lại trên 36 câu: số chọn đúng, số `null`, **liệt kê mọi nhãn sai**. Chỉ báo cáo, không đổi ngưỡng. Ghi rõ nếu nhãn sai tăng đáng kể.
6. `BKT_ENABLED` vẫn `False`.

Cổng: mục 2.1.

## BƯỚC 2: Benchmark v3, đo trên pipeline THẬT (nền cho các quyết định)

Mục tiêu: loại bỏ các hạn chế đã biết để các cổng ở mục 3 dựa trên số đo đáng tin hơn.

1. **Chế độ `--real`:** chạy truy xuất qua **Qdrant + embedding thật + BM25 thật + RRF + reranker luật hiện tại** (đúng đường chạy của sản phẩm), không dùng TF-IDF mô phỏng. Nạp corpus benchmark vào một collection riêng (dọn sau khi chạy, không đụng dữ liệu người dùng).
2. **Mở rộng corpus** thêm tài liệu dài hơn và nhiễu hơn (OCR lỗi giả lập: sai dấu, ngắt dòng giữa chữ, bảng vỡ), tổng 300–500 chunk, thêm ≥ 30 câu mới (có paraphrase mạnh, có câu cần ghép 2 chunk).
3. **Bộ "rò rỉ kiến thức sẵn có" (leak set):** ≥ 12 câu mà **LLM có thể trả lời đúng bằng kiến thức riêng nhưng đáp án KHÔNG có trong tài liệu của Workspace** (ví dụ hỏi công thức/định lý phổ biến trong khi tài liệu mẫu không chứa). Dán nhãn thủ công `leak=true`. Thêm ≥ 12 câu tương ứng **có** trong tài liệu để đo báo nhầm.
4. **Bộ câu hỏi tổng hợp (global set):** ≥ 12 câu kiểu "tóm tắt các chủ đề chính của không gian học này", "các chương liên hệ với nhau ra sao", trên ≥ 3 Workspace. Với mỗi Workspace, lập **danh sách chủ đề chuẩn** (5–8 chủ đề) từ tài liệu để chấm **độ phủ chủ đề** bằng phép khớp từ khóa/đồng nghĩa (xác định, không dùng LLM chấm LLM).
5. **Bộ chấm:** giữ `answer_accuracy_v2` và `legacy`; thêm kiểm tra chống nhạy ký hiệu (chuẩn hóa `q`/`r` trong ký hiệu thuần biến, bỏ `$`, khoảng trắng). Lưu **toàn văn câu trả lời** (không cắt).
6. **Quy trình chạy:** live với LLM thật, **đặt nhiệt độ > 0 (ví dụ 0,3) khi cần đo độ ổn định**, lặp 3 lần cho các chỉ số chất lượng; lặp để đo độ trễ riêng. Báo cáo trung bình ± độ lệch.
7. Lưu kết quả: `benchmarks/baseline_real.json` (offline truy xuất thật) và `benchmarks/baseline_real_live.json` (end-to-end), mọi cờ tắt. **Nhắc lại** hạn chế còn lại (corpus vẫn do tự sinh).

Cổng: nếu không dựng được Qdrant/embedding thật → ghi `SKIPPED (thiếu môi trường)` cho Bước 2 và **các bước 3, 5 phụ thuộc số đo thật cũng `SKIPPED`**; Bước 4 vẫn có thể chạy trên truy xuất mô phỏng nhưng phải ghi rõ giới hạn.

## BƯỚC 3: Cross-encoder (Nogueira & Cho), CÓ ĐIỀU KIỆN

1. **Quyết định thực hiện:** lấy Hit@8 và MRR từ `baseline_real.json`. Nếu **Hit@8 ≥ 90% và MRR ≥ 0,60** → `DECIDED-SKIP`: không viết code, cập nhật `ROADMAP.md` với số đo thật và điều kiện xem lại (tài liệu thật hàng trăm trang cho Hit@k thấp). Dừng bước này tại đây.
2. Nếu thấp hơn ngưỡng, thực hiện:
   - Reranker cắm được qua `RERANKER_MODE` (`rule` mặc định và là **fallback**; `cross_encoder`).
   - Chọn model **đa ngôn ngữ, hỗ trợ tiếng Việt** (ví dụ họ `bge-reranker` BAAI; **kiểm tra tên model và giấy phép thực tế**, không đoán), tải lười, cache trong tiến trình, tên model/thiết bị cấu hình qua env, import lười để không thêm dependency nặng vào đường chạy mặc định.
   - Luồng: RRF lấy top N (cấu hình, đề xuất 20–30) → cross-encoder chấm lại → giữ top k. Giới hạn số cặp, có **timeout**; lỗi/timeout → dùng reranker luật. Chạy suy luận trong thread pool, **không chặn event loop**.
3. Đo `rule` vs `cross_encoder` trên `baseline_real` (truy xuất) và end-to-end live: Hit@k, MRR, số câu đổi trạng thái (kèm tên), p50/p95 truy xuất.
4. **Quyết định giữ** theo mục 3. Không đạt → không bật, giữ code sau cờ hoặc hoàn tác, ghi số đo thật.

Kiểm thử: fallback khi model không tải được; timeout; không chặn event loop; cô lập user.

## BƯỚC 4: Kiểm tra bám nguồn NHẸ (ý tưởng ISSUP của Self-RAG), không thêm lần gọi LLM

Cờ: `SELF_RAG_GROUNDING_CHECK` (đã có, mặc định tắt). `SELF_RAG_RELEVANCE_GRADING` **không triển khai**; để cờ nhưng không làm gì, ghi chú rõ trong cấu hình và `ROADMAP.md`.

1. **Phát hiện bằng phương pháp rẻ, không LLM:** tách câu trả lời thành các ý chính (câu có thực thể/công thức/số), với mỗi ý tính độ hỗ trợ từ các chunk đã đưa vào ngữ cảnh bằng độ trùng từ vựng chuẩn hóa **và/hoặc** độ giống embedding (tái dùng embedding model sẵn có, không thêm model). Ý dưới ngưỡng cấu hình → coi là "chưa có tài liệu chống lưng". Xử lý riêng công thức LaTeX (so khớp chuẩn hóa, không đếm token LaTeX như từ).
2. **Kết quả đưa ra:** khi cờ bật và phát hiện ý không được chống lưng, phát thêm một sự kiện SSE **tương thích ngược** (`grounding_note`) mà frontend cũ bỏ qua được; frontend thêm badge nhỏ "Một phần câu trả lời không có trong tài liệu đã chọn" (chỉ khi `allow_external=False`; nếu người dùng đã cho phép nguồn ngoài thì không cảnh báo). **Không sửa nội dung câu trả lời, không chặn trả lời.**
3. Chỉ chạy với câu hỏi dựa trên tài liệu và bài giải dài (cùng điều kiện Reviewer đang chạy); bỏ qua câu ngắn/xã giao.
4. **Đánh giá bằng leak set** (Bước 2): tỷ lệ phát hiện ca `leak=true` (mục tiêu ≥ 70%) và tỷ lệ báo nhầm trên câu bám nguồn đúng (mục tiêu ≤ 10%); độ trễ thêm (mục tiêu ≤ 100 ms p95). Liệt kê **từng câu** phát hiện sót và báo nhầm.
5. Không đạt ngưỡng → giữ cờ tắt, ghi số đo, không ép bật.

Kiểm thử: lỗi trong bộ kiểm tra không làm hỏng lượt chat; sự kiện SSE mới không làm vỡ frontend cũ; cô lập user.

## BƯỚC 5: GraphRAG-lite (Edge et al.), CÓ ĐIỀU KIỆN

Cờ: `GRAPHRAG_LITE_ENABLED` (mới, mặc định tắt).

1. **Ý tưởng:** tận dụng Knowledge Graph sẵn có của Workspace; **không dựng đồ thị mới**, không tốn lượt LLM trích xuất thêm. Gom node thành cụm (thuật toán phát hiện cộng đồng nhẹ như Louvain/Leiden hoặc nhóm theo cạnh nếu thư viện không có), lấy mô tả node và các chunk nguồn của từng cụm.
2. **Tool mới cho Solver** (ví dụ `summarize_workspace_themes`): chỉ dùng cho câu hỏi tổng hợp toàn Workspace. Luồng map-reduce: mỗi cụm → một tóm tắt (có thể gộp 1–2 lần gọi LLM), rồi gộp thành trả lời. **Giới hạn cứng số lần gọi LLM** mỗi lượt (đề xuất ≤ 4) và timeout.
3. **Cache kết quả theo `(workspace_id, băm tập tài liệu APPROVED hiện tại)`**, theo `user_id` (không dùng chung giữa user), **vô hiệu hóa khi tài liệu được thêm/gỡ/duyệt/xóa hoặc KG tạo lại**. Có test cho việc vô hiệu hóa.
4. Tuân `authorized_document_ids`: chỉ dùng chunk của tài liệu được phép trong phạm vi đã chọn.
5. Không có KG trong Workspace → tool không đăng ký, Agent dùng RAG thường.
6. **Đánh giá bằng global set** (Bước 2): độ phủ chủ đề (khớp chủ đề chuẩn) của RAG thường vs GraphRAG-lite; số lần gọi LLM và độ trễ p50/p95; câu hỏi cụ thể (không tổng hợp) phải **không bị ảnh hưởng** (chạy lại benchmark thường với cờ bật, so `baseline_real_live.json`).
7. Giữ nếu độ phủ tăng ≥ 20 điểm % **và** câu hỏi cụ thể không giảm. Không đạt → `DECIDED-SKIP` (hoàn tác hoặc để sau cờ tắt) và ghi số đo.

Kiểm thử: cô lập user; vô hiệu hóa cache khi đổi tài liệu; lỗi LLM/timeout → quay về RAG thường.

## BƯỚC 6: Semantic Cache / GPTCache: KHÔNG code

Chỉ cập nhật mục thiết kế trong `ROADMAP.md`: khóa cache gồm `user_id`, `workspace_id`, phạm vi tài liệu, `tutor_mode`, ngôn ngữ, `allow_external`; **không dùng chung giữa user**; xóa khi tài liệu đổi; không cache lượt có tool hay Agent Memory; ngưỡng giống cao (cẩn trọng với số liệu/công thức). Thêm điều kiện làm: có dữ liệu thật cho thấy tỷ lệ câu hỏi lặp đủ lớn (đề xuất ≥ 15% lượt) và đã có cơ chế xóa cache khi tài liệu đổi.

## BƯỚC 7: Tổng kết

1. Merge các nhánh đã qua cổng vào `integration/papers-final`; xung đột thì ưu tiên giữ hành vi đúng khi cờ tắt.
2. Chạy kiểm tra cuối với **mọi cờ TẮT**: `pytest` toàn bộ, `tsc`, `next build`, migration `upgrade → downgrade → upgrade`, benchmark offline cũ so `baseline.json` (**không đổi**).
3. Ma trận cờ: chạy end-to-end live với **từng cờ được giữ bật riêng lẻ**, rồi **chỉ tổ hợp những cờ đã được giữ**. Báo cáo độ trễ **cộng dồn** p50/p95 và số lần gọi LLM; so với ngân sách đề xuất: p95 tổng không tăng quá +1,5 s so với `baseline_real_live`. Cấu hình nào vượt ngân sách thì ghi rõ và khuyến nghị tắt bớt.
4. Cập nhật `STRUCTURE.md`, `WORKFLOW.md`, `ROADMAP.md` (mỗi bài báo: `DONE` / `DECIDED-SKIP` / `DESIGN-ONLY` kèm **số đo thật** và điều kiện xem lại) và `.env.example`.
5. Viết `benchmarks/PAPERS_FINAL_REPORT.md` gồm:
   - **Bảng quyết định cuối** cho từng bài báo: Làm/Bỏ, lý do bằng số đo, cờ, mặc định.
   - Danh sách file thêm/sửa, migration mới, cờ mới.
   - Kết quả `pytest`, `tsc`, `next build`, benchmark so baseline, đầu ra migration thật.
   - Kết quả Bước 1 (nhãn khái niệm trên KG thật, liệt kê nhãn sai), Bước 3–5 theo cổng.
   - Mục **"Chưa kiểm chứng"** và **"Hạn chế còn lại"** (corpus tự sinh, mẫu nhỏ, model 8B, ...).
   - Cấu hình **khuyến nghị** để bật và những cờ **không nên** bật, kèm điều kiện xem lại.
6. **Không bật mặc định cờ nào. Không merge vào nhánh chính.** Để nhánh `integration/papers-final` chờ con người xem xét.

---

## Điều KHÔNG được làm
- Không bật mặc định bất kỳ cờ nào; không merge vào nhánh chính.
- Không sửa/xóa test cũ, không nới ngưỡng để cho qua; không ép giữ một kỹ thuật chỉ vì "đã làm xong".
- Không dùng chênh lệch dưới 3 câu làm bằng chứng; không viết "tăng X%" trên mẫu nhỏ.
- Không triển khai `SELF_RAG_RELEVANCE_GRADING` hay Semantic Cache.
- Không thêm lần gọi LLM vào Bước 4.
- Không nới `AgentContext`, Approval Gate hay ràng buộc `user_id`; không dùng chung cache/kết quả giữa các user.
- Không tuyên bố "đã kiểm chứng" khi chưa chạy thật.
