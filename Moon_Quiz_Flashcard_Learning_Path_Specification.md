# Đặc tả chức năng Quiz, Flashcard và Learning Path -- Moon

> **Mục tiêu tài liệu:** Mô tả phạm vi, hành vi, dữ liệu, luồng sử dụng
> và tiêu chí hoàn thành cho ba chức năng Quiz, Flashcard và Learning
> Path trong Moon -- AI Study Assistant.
>
> **Nguyên tắc kiến trúc:** Workspace là trung tâm của hoạt động học
> tập. Quiz, Flashcard Set và Learning Path được tạo và quản lý trong
> một Workspace cụ thể. Các chức năng có thể dùng chung tài liệu được
> cấp quyền, dữ liệu kiến thức và tiến độ học tập của Workspace.

------------------------------------------------------------------------

## 1. Bối cảnh và nguyên tắc thiết kế chung

### 1.1. Vai trò của ba chức năng

  -----------------------------------------------------------------------
  Chức năng               Vai trò chính           Câu hỏi mà chức năng
                                                  trả lời
  ----------------------- ----------------------- -----------------------
  Quiz                    Đánh giá mức độ hiểu và Người học đã hiểu nội
                          vận dụng kiến thức      dung đến đâu?

  Flashcard               Ghi nhớ và củng cố kiến Người học còn nhớ những
                          thức theo thời gian     khái niệm nào?

  Learning Path           Lập kế hoạch và định    Người học nên học gì,
                          hướng quá trình học     theo thứ tự nào tiếp
                                                  theo?
  -----------------------------------------------------------------------

Ba chức năng không nên hoạt động như ba công cụ AI tách biệt. Chúng cần
chia sẻ dữ liệu học tập để hỗ trợ vòng lặp:

**Học → Ôn tập → Đánh giá → Phân tích điểm yếu → Điều chỉnh kế hoạch →
Học tiếp.**

### 1.2. Phạm vi Workspace

-   Người dùng phải chọn hoặc tạo Workspace trước khi tạo nội dung học
    tập.
-   Mỗi Quiz, Flashcard Set và Learning Path thuộc về một
    `workspace_id`.
-   Nội dung được tạo trong Workspace phải tuân thủ quyền truy cập tài
    liệu của Workspace đó.
-   AI chỉ được sử dụng tài liệu đã được phép sử dụng trong Workspace
    hiện tại, trừ khi người dùng chủ động bật và cho phép sử dụng kiến
    thức bên ngoài.
-   Không được lấy tài liệu hoặc dữ liệu riêng tư từ Workspace khác để
    tạo câu hỏi, thẻ ghi nhớ hay lộ trình.
-   Người dùng có thể tạo nội dung từ một hoặc nhiều tài liệu, một chủ
    đề, hoặc toàn bộ phạm vi tài liệu được phép trong Workspace.

### 1.3. Nguyên tắc trải nghiệm

1.  Người dùng có thể tự tạo nội dung hoặc yêu cầu AI tạo.
2.  Nội dung do AI tạo phải có thể xem trước, chỉnh sửa và xóa trước khi
    lưu.
3.  Nội dung cần chỉ rõ nguồn tham khảo khi được tạo từ tài liệu; nên
    lưu tài liệu và số trang/đoạn nguồn nếu có.
4.  Không tự động đánh dấu hoàn thành chỉ vì người dùng mở một nội dung.
5.  Lưu tiến độ và lịch sử để người dùng có thể tiếp tục ở lần truy cập
    sau.
6.  Các đề xuất thích ứng phải giải thích ngắn gọn lý do đề xuất.
7.  Không giả định điểm Quiz hoặc đánh giá Flashcard là thước đo tuyệt
    đối về năng lực; cần kết hợp nhiều lần quan sát.

------------------------------------------------------------------------

# 2. Quiz -- Kiểm tra và đánh giá kiến thức

## 2.1. Mục tiêu

Quiz giúp người học kiểm tra mức độ hiểu, ghi nhớ và vận dụng kiến thức
trong Workspace. Kết quả Quiz là một nguồn dữ liệu quan trọng để hệ
thống nhận diện chủ đề người học đã nắm vững hoặc còn yếu.

Quiz không chỉ hiển thị điểm số. Sau khi hoàn thành, người dùng cần
hiểu: - Mình làm đúng và sai ở đâu. - Vì sao đáp án đúng là đúng. -
Những kiến thức nào đang chưa vững. - Nên ôn tập hoặc học tiếp nội dung
nào.

## 2.2. Các cách tạo Quiz

### A. Tạo Quiz bằng AI

Người dùng chọn: - Phạm vi kiến thức: - Một chủ đề/khái niệm. - Một hoặc
nhiều tài liệu. - Toàn bộ tài liệu được phép trong Workspace. - Một
Learning Path Step (nếu có liên kết). - Số lượng câu hỏi. - Độ khó: Dễ,
Trung bình, Khó hoặc Hỗn hợp. - Dạng câu hỏi. - Mục tiêu: kiểm tra
nhanh, ôn tập, kiểm tra sau bài học hoặc kiểm tra tổng hợp.

AI tạo bản nháp để người dùng xem trước và chỉnh sửa trước khi lưu hoặc
bắt đầu làm bài.

### B. Tự tạo Quiz

Người dùng có thể: - Tạo Quiz mới. - Thêm câu hỏi thủ công. - Chọn loại
câu hỏi và nhập đáp án. - Đặt lời giải thích. - Sắp xếp thứ tự câu
hỏi. - Lưu bản nháp và tiếp tục chỉnh sửa.

### C. Tạo lại hoặc bổ sung câu hỏi

Cho phép AI: - Tạo thêm câu hỏi cho Quiz hiện tại. - Tạo phiên bản khác
để tránh lặp nguyên câu hỏi cũ. - Tạo câu hỏi tập trung vào những kiến
thức người dùng thường trả lời sai.

## 2.3. Các dạng câu hỏi

Nên hỗ trợ theo từng giai đoạn:

  -----------------------------------------------------------------------
  Dạng câu hỏi            Mô tả                   Ưu tiên
  ----------------------- ----------------------- -----------------------
  Trắc nghiệm một đáp án  Chọn một đáp án đúng    MVP

  Trắc nghiệm nhiều đáp   Có nhiều đáp án đúng    MVP hoặc giai đoạn kế
  án                                              tiếp

  Đúng/Sai                Xác định nhận định đúng MVP
                          hay sai                 

  Điền khuyết             Điền thuật ngữ hoặc nội Giai đoạn 2
                          dung còn thiếu          

  Trả lời ngắn            Người học tự nhập câu   Giai đoạn 2
                          trả lời                 

  Ghép cặp                Ghép khái niệm với định Giai đoạn 2
                          nghĩa                   
  -----------------------------------------------------------------------

Với câu hỏi tự luận hoặc trả lời ngắn được AI chấm, cần hiển thị tiêu
chí chấm và cho phép người dùng xem lại kết quả. Không nên tuyên bố độ
chính xác tuyệt đối của việc chấm tự động.

## 2.4. Thông tin của một Quiz

Một Quiz nên có: - `id` - `workspace_id` - Tiêu đề. - Mô tả hoặc mục
tiêu kiểm tra. - Chủ đề/phạm vi kiến thức. - Danh sách nguồn tài liệu. -
Số lượng câu hỏi. - Độ khó. - Trạng thái: Draft, Published/Ready,
Archived. - Người tạo hoặc nguồn tạo: User/AI. - Thời gian tạo và cập
nhật.

Mỗi câu hỏi nên có: - Nội dung câu hỏi. - Loại câu hỏi. - Các lựa chọn
(nếu có). - Đáp án đúng hoặc tiêu chí đáp án. - Giải thích đáp án. - Chủ
đề/khái niệm được kiểm tra. - Nguồn tài liệu và vị trí nguồn nếu có. -
Độ khó dự kiến.

## 2.5. Luồng làm Quiz

1.  Người dùng mở mục Quiz trong Workspace.
2.  Chọn một Quiz có sẵn hoặc tạo Quiz mới.
3.  Xem mô tả, phạm vi, số câu và độ khó.
4.  Bắt đầu làm bài.
5.  Trả lời từng câu hoặc xem toàn bộ câu hỏi tùy thiết kế giao diện.
6.  Có thể đánh dấu câu hỏi để xem lại.
7.  Nộp bài.
8.  Hệ thống chấm điểm và lưu một bản ghi kết quả riêng.
9.  Hiển thị trang phân tích kết quả.
10. Người dùng có thể xem lại từng câu, giải thích và nguồn tham khảo.

Nếu người dùng thoát giữa chừng, có thể lưu trạng thái làm bài để tiếp
tục. Cần phân biệt bài làm đang diễn ra với một lần làm bài đã nộp.

## 2.6. Màn hình kết quả và phân tích

Trang kết quả nên có:

### Tổng quan

-   Điểm số và tỷ lệ đúng.
-   Số câu đúng, sai, bỏ trống.
-   Thời gian làm bài (nếu có đo).
-   So sánh với lần làm trước (nếu có dữ liệu).

### Phân tích theo chủ đề

Ví dụ:

  Chủ đề               Kết quả Nhận định
  ------------------ --------- ----------------
  Entropy                  40% Cần ôn tập
  Information Gain         60% Chưa ổn định
  Gini Index               90% Đã nắm khá tốt

### Xem lại câu hỏi

Với từng câu: - Câu hỏi và câu trả lời của người dùng. - Đáp án đúng. -
Giải thích. - Vì sao lựa chọn của người dùng chưa đúng (nếu có). - Chủ
đề/khái niệm liên quan. - Nguồn tài liệu và trang tham khảo.

### Hành động tiếp theo

-   Tạo Flashcard từ câu trả lời sai.
-   Ôn lại chủ đề còn yếu.
-   Làm lại Quiz hoặc tạo Quiz mới.
-   Yêu cầu AI giải thích sâu hơn.
-   Cập nhật gợi ý học tập hoặc Learning Path.

## 2.7. Lưu lịch sử và dữ liệu học tập

Mỗi lần nộp bài phải tạo một `QuizAttempt` riêng, không ghi đè kết quả
cũ.

Nên lưu: - Người dùng và Quiz. - Thời điểm bắt đầu/kết thúc. - Câu trả
lời cho từng câu. - Điểm và trạng thái chấm. - Thời gian trả lời nếu
có. - Các chủ đề/khái niệm liên quan. - Kết quả phân tích sau bài làm.

Dữ liệu này được dùng cho thống kê và Adaptive Learning.

## 2.8. Tiêu chí hoàn thành Quiz

-   [ ] Tạo Quiz thủ công.
-   [ ] Yêu cầu AI tạo Quiz theo phạm vi Workspace.
-   [ ] Xem trước và chỉnh sửa nội dung AI tạo.
-   [ ] Hỗ trợ các dạng câu hỏi MVP.
-   [ ] Làm bài và nộp bài.
-   [ ] Chấm điểm nhất quán.
-   [ ] Xem lời giải và nguồn tham khảo.
-   [ ] Lưu nhiều lần làm bài độc lập.
-   [ ] Xem lại lịch sử và tiến bộ.
-   [ ] Tạo Flashcard hoặc đề xuất ôn tập từ câu sai.
-   [ ] Kiểm tra quyền truy cập Workspace và tài liệu.

------------------------------------------------------------------------

# 3. Flashcard -- Ghi nhớ và ôn tập chủ động

## 3.1. Mục tiêu

Flashcard hỗ trợ Active Recall (chủ động nhớ lại) và Spaced Repetition
(lặp lại ngắt quãng). Người học cố gắng nhớ câu trả lời trước khi lật
thẻ, sau đó đánh giá mức độ nhớ để hệ thống lên lịch ôn tập.

Flashcard không nên chỉ là hai ô văn bản trước/sau. Nó cần có lịch sử ôn
tập và cơ chế xác định thời điểm nên xem lại.

## 3.2. Cấu trúc tổ chức

Trong mỗi Workspace, người dùng có thể tạo nhiều Flashcard Set theo chủ
đề.

Ví dụ Workspace `Machine Learning`: - Set: Linear Regression. - Set:
Decision Tree. - Set: Random Forest. - Set: Evaluation Metrics.

Mỗi Set có: - Tiêu đề. - Mô tả. - Chủ đề. - Nguồn tài liệu. - Danh sách
Flashcard. - Số thẻ đã học/chưa học. - Ngày tạo và cập nhật.

## 3.3. Cấu trúc một Flashcard

Một Flashcard nên có: - `id` - `flashcard_set_id` - Mặt trước (Front):
câu hỏi, thuật ngữ hoặc gợi ý. - Mặt sau (Back): câu trả lời, định nghĩa
hoặc giải thích. - Ví dụ minh họa (tùy chọn). - Hình ảnh/công thức (tùy
chọn). - Chủ đề hoặc khái niệm liên quan. - Nguồn tài liệu, số
trang/đoạn nguồn nếu có. - Mức độ ghi nhớ. - Trạng thái và thời điểm ôn
tiếp theo.

Ví dụ:

**Front:** Information Gain là gì?

**Back:** Information Gain đo mức giảm độ bất định sau khi chia dữ liệu
theo một thuộc tính. Trong Decision Tree, nó có thể được dùng để lựa
chọn thuộc tính phân chia.

**Source:** Tài liệu Decision Tree, trang 12.

## 3.4. Các cách tạo Flashcard

### A. AI tạo từ tài liệu

Người dùng chọn: - Một hoặc nhiều tài liệu. - Một chủ đề. - Toàn bộ tài
liệu được phép trong Workspace.

AI trích xuất các khái niệm quan trọng và tạo thẻ gồm mặt trước, mặt
sau, giải thích và nguồn.

### B. AI tạo từ Quiz

Người dùng có thể tạo Flashcard từ: - Câu trả lời sai. - Câu hỏi đánh
dấu cần ôn. - Các khái niệm có kết quả thấp.

### C. Tạo thủ công

Cho phép người dùng tự nhập Front, Back, ví dụ và nguồn.

### D. Chỉnh sửa nội dung

Người dùng có thể: - Sửa hai mặt thẻ. - Thêm/xóa thẻ. - Di chuyển thẻ
giữa các Set trong cùng phạm vi được phép. - Đánh dấu thẻ quan trọng. -
Tạm ẩn hoặc lưu trữ thẻ.

AI không được tự ý thay đổi nội dung do người dùng viết mà không có thao
tác xác nhận.

## 3.5. Luồng học Flashcard

1.  Người dùng mở Flashcard trong Workspace.
2.  Chọn một Set hoặc chọn chế độ ôn tập tổng hợp.
3.  Hệ thống ưu tiên các thẻ đến hạn ôn.
4.  Hiển thị mặt trước.
5.  Người dùng tự suy nghĩ câu trả lời.
6.  Người dùng lật thẻ để xem mặt sau.
7.  Người dùng tự đánh giá mức độ nhớ.
8.  Hệ thống cập nhật mức độ ghi nhớ và lịch ôn tiếp theo.
9.  Chuyển sang thẻ tiếp theo.
10. Kết thúc phiên, hiển thị thống kê.

## 3.6. Cơ chế Leitner 1--5

Moon hiện định hướng sử dụng Leitner Box từ 1 đến 5. Có thể dùng quy tắc
cơ bản sau:

-   Mỗi thẻ bắt đầu ở Box 1.
-   Nếu người dùng không nhớ hoặc trả lời sai, đưa thẻ về Box 1.
-   Nếu nhớ được, chuyển thẻ lên Box tiếp theo.
-   Thẻ ở Box cao hơn có khoảng cách ôn dài hơn.
-   Thẻ ở Box 5 vẫn cần được ôn lại định kỳ.

Bảng lịch minh họa (có thể điều chỉnh sau khi thử nghiệm):

  Box   Khoảng cách ôn gợi ý
  ----- ----------------------
  1     Mỗi ngày
  2     2 ngày
  3     4 ngày
  4     7 ngày
  5     14 ngày

Đây là lịch khởi đầu đề xuất, không phải quy luật bắt buộc. Có thể điều
chỉnh dựa trên dữ liệu thực tế và trải nghiệm người học.

Nên có các lựa chọn đánh giá dễ hiểu: - Không nhớ. - Khó nhớ. - Nhớ
được. - Nhớ rất tốt.

Cần định nghĩa rõ cách ánh xạ các lựa chọn này sang quy tắc tăng/giảm
Box và lịch ôn. Không nên chỉ đổi màu hoặc hiển thị cảm xúc mà không cập
nhật lịch thực sự.

## 3.7. Các chế độ học

MVP: - Học theo thứ tự trong Set. - Ôn các thẻ đến hạn. - Xáo trộn
thẻ. - Xem lại thẻ đánh dấu.

Giai đoạn sau: - Lọc theo Box. - Lọc theo chủ đề. - Ôn các thẻ tạo từ
câu sai trong Quiz. - Chế độ kiểm tra: nhập câu trả lời trước khi xem
đáp án. - Tìm kiếm và lọc Flashcard.

## 3.8. Thống kê Flashcard

Nên có: - Tổng số thẻ. - Số thẻ chưa học. - Số thẻ đến hạn. - Số thẻ đã
ôn hôm nay. - Phân bố thẻ theo Box. - Số phiên ôn tập. - Lịch sử ôn tập
theo ngày. - Các chủ đề có nhiều thẻ ở Box thấp.

Không nên chỉ dùng số lần lật thẻ làm chỉ số thành thạo. Cần xem xét
lịch sử đánh giá và mức độ ổn định qua nhiều phiên.

## 3.9. Dữ liệu lịch sử ôn tập

Mỗi lần người dùng đánh giá một thẻ nên tạo một bản ghi review riêng,
gồm: - Flashcard và người dùng. - Thời điểm ôn. - Box trước và sau. -
Đánh giá của người dùng. - Thời điểm ôn tiếp theo. - Thời lượng ôn (nếu
có).

Lịch sử này giúp hệ thống tính lịch ôn, phân tích tiến bộ và đề xuất nội
dung.

## 3.10. Tiêu chí hoàn thành Flashcard

-   [ ] Tạo Flashcard Set.
-   [ ] Tạo thẻ thủ công.
-   [ ] AI tạo thẻ từ tài liệu.
-   [ ] AI tạo thẻ từ câu sai trong Quiz.
-   [ ] Xem trước và chỉnh sửa thẻ do AI tạo.
-   [ ] Học và lật thẻ.
-   [ ] Đánh giá mức độ ghi nhớ.
-   [ ] Cập nhật Leitner Box 1--5.
-   [ ] Tính thời điểm ôn tiếp theo.
-   [ ] Có chế độ ôn thẻ đến hạn.
-   [ ] Lưu lịch sử review.
-   [ ] Có thống kê học tập.
-   [ ] Kiểm tra quyền truy cập Workspace.

------------------------------------------------------------------------

# 4. Learning Path -- Lộ trình học tập

## 4.1. Mục tiêu

Learning Path giúp người học đạt một mục tiêu cụ thể bằng cách chia quá
trình học thành các giai đoạn, chủ đề và bước nhỏ có thứ tự.

Khác với danh sách tài liệu, Learning Path phải trả lời được: - Học để
đạt mục tiêu gì? - Cần học những kiến thức nào? - Nên học theo thứ tự
nào? - Mỗi bước cần đạt kết quả gì? - Khi nào có thể chuyển sang bước
tiếp theo? - Nếu người học chưa hiểu, cần quay lại nội dung nào?

## 4.2. Các cách tạo Learning Path

### A. Tạo từ mục tiêu học tập

Người dùng nhập mục tiêu, ví dụ: - Học Machine Learning từ cơ bản. - Nắm
vững Deep Learning trong 8 tuần. - Chuẩn bị kiến thức để làm dự án phân
loại ảnh.

AI đề xuất lộ trình, các giai đoạn, kiến thức tiên quyết và hoạt động
học.

### B. Tạo từ tài liệu Workspace

AI phân tích tài liệu được phép trong Workspace, nhận diện chủ đề và sắp
xếp thành các bước học phù hợp.

Cần lưu ý: - Không phải tài liệu nào cũng có quan hệ tiên quyết với tài
liệu khác. - Không ép các chủ đề không liên quan vào cùng một chuỗi. -
Nếu có nhiều cụm kiến thức độc lập, có thể chia thành các module hoặc
nhánh. - Người dùng cần được xem và chỉnh sửa lộ trình trước khi chấp
nhận.

### C. Tạo thủ công

Người dùng có thể tự tạo lộ trình, giai đoạn và các bước học.

### D. Điều chỉnh lộ trình hiện có

AI có thể đề xuất: - Thêm bước giải thích kiến thức nền. - Chia một bước
quá lớn thành các bước nhỏ. - Đề xuất ôn lại bước trước. - Thay đổi thứ
tự khi phát hiện kiến thức tiên quyết chưa vững. - Bổ sung bài tập hoặc
Quiz.

Mọi thay đổi lớn nên được trình bày cho người dùng xác nhận, không âm
thầm thay đổi lộ trình.

## 4.3. Cấu trúc Learning Path

Một Learning Path nên có:

### Thông tin chung

-   `id`
-   `workspace_id`
-   Tiêu đề.
-   Mô tả.
-   Mục tiêu học tập.
-   Trình độ đầu vào.
-   Trình độ hoặc kết quả mong muốn.
-   Thời lượng dự kiến.
-   Ngày bắt đầu và hạn hoàn thành (nếu có).
-   Trạng thái: Draft, Active, Completed, Archived.
-   Nguồn tạo: User/AI.
-   Cấu hình sử dụng kiến thức bên ngoài nếu được hỗ trợ.

### Learning Path Module / Phase

Một lộ trình có thể chia thành nhiều giai đoạn.

Ví dụ: 1. Nền tảng toán học. 2. Machine Learning cơ bản. 3. Các thuật
toán phổ biến. 4. Đánh giá mô hình. 5. Dự án thực hành.

Mỗi giai đoạn có: - Tên. - Mục tiêu. - Mô tả. - Thứ tự. - Danh sách bước
học. - Trạng thái và tiến độ.

### Learning Path Step

Mỗi bước học nên có: - Tiêu đề. - Mô tả. - Mục tiêu cụ thể. - Kiến thức
tiên quyết. - Nội dung bài học. - Tài liệu liên quan. - Khái niệm cần
nắm. - Bài tập hoặc hoạt động thực hành. - Quiz liên quan (nếu có). -
Flashcard Set liên quan (nếu có). - Điều kiện hoàn thành. - Trạng thái:
Locked, Available, In Progress, Completed. - Thứ tự trong lộ trình.

## 4.4. Luồng sử dụng

1.  Người dùng mở Learning Path trong Workspace.
2.  Chọn tạo từ mục tiêu, từ tài liệu hoặc tạo thủ công.
3.  AI tạo bản nháp gồm các giai đoạn và bước học.
4.  Người dùng xem, chỉnh sửa, thêm hoặc xóa bước.
5.  Người dùng xác nhận và kích hoạt lộ trình.
6.  Hệ thống hiển thị tổng quan và bước tiếp theo.
7.  Người dùng mở một bước để học.
8.  Người dùng đọc nội dung, chat với AI, làm bài tập hoặc Quiz.
9.  Hệ thống ghi nhận tiến độ.
10. Khi đạt điều kiện hoàn thành, bước học được đánh dấu Completed.
11. Hệ thống mở bước tiếp theo nếu các điều kiện tiên quyết đã đạt.
12. AI có thể đề xuất điều chỉnh dựa trên kết quả học tập.

## 4.5. Điều kiện hoàn thành một bước

Không nên đánh dấu hoàn thành chỉ vì người dùng mở trang hoặc đọc nội
dung.

Có thể hỗ trợ các điều kiện: - Người dùng tự đánh dấu hoàn thành. - Hoàn
thành một hoạt động học tập bắt buộc. - Đạt mức điểm Quiz tối thiểu. -
Hoàn thành bài tập. - Đạt mức thành thạo tối thiểu ở các khái niệm liên
quan.

Nên cho phép cấu hình điều kiện theo loại bước. Không phải mọi bước đều
cần Quiz.

Nếu có đánh giá tự động, cần hiển thị rõ điều kiện hoàn thành và kết quả
người học đạt được.

## 4.6. Giao diện Learning Path

Nên có hai cách nhìn:

### A. Overview

Hiển thị: - Mục tiêu học tập. - Tiến độ tổng thể. - Số giai đoạn. - Số
bước hoàn thành. - Bước đang học. - Bước tiếp theo. - Thời gian học và
lịch sử gần đây.

### B. Roadmap

Hiển thị các giai đoạn và bước theo thứ tự, có trạng thái rõ ràng: -
Completed. - In Progress. - Available. - Locked.

Nếu lộ trình có nhiều nhánh, giao diện cần thể hiện các nhánh và điều
kiện tiên quyết. Không nên ép mọi nội dung thành một đường thẳng duy
nhất.

### C. Step Detail

Khi mở một bước, hiển thị: - Mục tiêu. - Nội dung học. - Kiến thức tiên
quyết. - Tài liệu tham khảo. - Hoạt động học tập. - Quiz/Flashcard liên
quan. - Tiêu chí hoàn thành. - Nút tiếp tục hoặc đánh dấu hoàn thành.

## 4.7. Tiến độ và thống kê

Nên theo dõi: - Tỷ lệ hoàn thành toàn lộ trình. - Số bước hoàn
thành/tổng số bước. - Tiến độ từng giai đoạn. - Thời gian học. - Số lần
quay lại bước cũ. - Các bước đang bị mắc kẹt. - Kết quả Quiz liên
quan. - Mức độ thành thạo của kiến thức trong từng bước.

Tiến độ phần trăm nên được tính từ các bước và trọng số đã xác định rõ.
Không nên tính đơn giản theo số lần truy cập.

## 4.8. Tiêu chí hoàn thành Learning Path

-   [ ] Tạo lộ trình từ mục tiêu.
-   [ ] Tạo lộ trình từ tài liệu Workspace.
-   [ ] Tạo lộ trình thủ công.
-   [ ] Xem trước và chỉnh sửa lộ trình AI tạo.
-   [ ] Có giai đoạn/module và các bước học.
-   [ ] Thể hiện kiến thức tiên quyết.
-   [ ] Hỗ trợ các nhánh khi chủ đề không có quan hệ tuyến tính.
-   [ ] Mỗi bước có mục tiêu và điều kiện hoàn thành.
-   [ ] Liên kết tài liệu, Quiz và Flashcard.
-   [ ] Theo dõi trạng thái từng bước.
-   [ ] Tính tiến độ tổng thể.
-   [ ] Đề xuất điều chỉnh dựa trên kết quả học.
-   [ ] Kiểm tra quyền truy cập Workspace.

------------------------------------------------------------------------

# 5. Cách ba chức năng phối hợp với nhau

## 5.1. Ví dụ xuyên suốt

Workspace: `Machine Learning`

Người dùng đang học chủ đề `Decision Tree`.

1.  Learning Path xác định người dùng đang ở bước Decision Tree.
2.  Người dùng đọc tài liệu và trao đổi với AI Agent.
3.  AI tạo Quiz để kiểm tra kiến thức.
4.  Quiz cho thấy người dùng chưa hiểu rõ Entropy và Information Gain.
5.  Người dùng tạo Flashcard từ các câu trả lời sai.
6.  Hệ thống lên lịch ôn các Flashcard đó.
7.  Adaptive Learning ghi nhận mức thành thạo thấp ở hai khái niệm.
8.  Learning Path đề xuất một hoạt động bổ sung về Entropy trước khi
    chuyển sang Random Forest.
9.  Người dùng học lại và làm Quiz đánh giá lần nữa.
10. Hệ thống cập nhật mức độ thành thạo dựa trên dữ liệu mới.

## 5.2. Luồng dữ liệu khái quát

``` text
                 WORKSPACE
                     |
          +----------+----------+
          |          |          |
       QUIZ      FLASHCARD   LEARNING PATH
          |          |          |
      Attempts    Reviews    Step Progress
          |          |          |
          +----------+----------+
                     |
             LEARNING ANALYTICS
                     |
             ADAPTIVE LEARNING
                     |
       +-------------+-------------+
       |             |             |
   Gợi ý ôn tập  Điều chỉnh độ khó  Đề xuất bước học
       |             |             |
       +-------------+-------------+
                     |
                Người học
```

## 5.3. Những dữ liệu cần thống nhất

Ba chức năng nên dùng chung định danh kiến thức/chủ đề khi có thể.

Ví dụ: - `workspace_id`: xác định phạm vi học tập. - `topic_id` hoặc
định danh khái niệm: xác định kiến thức được kiểm tra/ôn tập. -
`document_id`: xác định tài liệu nguồn. - `quiz_id`, `flashcard_set_id`,
`learning_path_id`: xác định nội dung học tập. - `user_id`: xác định
người học. - Timestamp: xác định thời điểm học và đánh giá.

Không nhất thiết phải xây một hệ thống topic hoàn chỉnh ngay từ đầu. Có
thể triển khai theo từng giai đoạn, nhưng cần tránh để Quiz gọi một chủ
đề bằng một tên, Flashcard dùng tên khác và Learning Path không thể liên
kết chúng.

------------------------------------------------------------------------

# 6. Tích hợp với Adaptive Learning

Adaptive Learning là lớp phân tích và đề xuất dựa trên dữ liệu từ ba
chức năng, không phải một chức năng thay thế chúng.

## 6.1. Dữ liệu đầu vào

  Nguồn           Dữ liệu có thể sử dụng
  --------------- -----------------------------------------------------
  Quiz            Đáp án, điểm, số lần sai, thời gian trả lời, chủ đề
  Flashcard       Lịch sử review, đánh giá nhớ, Box, lịch ôn
  Learning Path   Bước hoàn thành, bước bị trì hoãn, số lần quay lại
  Study Session   Thời lượng, tần suất và hoạt động học

## 6.2. Đầu ra đề xuất

Adaptive Learning có thể: - Đề xuất Flashcard cần ôn hôm nay. - Đề xuất
Quiz theo chủ đề yếu. - Đề xuất giải thích lại một khái niệm. - Đề xuất
bài học bổ sung. - Điều chỉnh độ khó của Quiz. - Đề xuất thay đổi thứ tự
bước học khi có lý do rõ ràng. - Nhắc người dùng quay lại nội dung đã
lâu chưa ôn.

## 6.3. Nguyên tắc đánh giá mức độ thành thạo

Không nên chỉ dựa vào một lần làm Quiz để kết luận người học đã thành
thạo hay chưa.

Nên kết hợp: - Nhiều lần đánh giá. - Độ khó của câu hỏi. - Tính nhất
quán của kết quả. - Lịch sử ôn Flashcard. - Mức độ hoàn thành hoạt động
học. - Thời gian kể từ lần đánh giá gần nhất.

Các ngưỡng và thuật toán tính mastery cần được thiết kế, thử nghiệm và
hiệu chỉnh bằng dữ liệu thực tế. Không nên coi điểm mastery do LLM tự
sinh là một phép đo khách quan nếu không có quy tắc kiểm chứng.

------------------------------------------------------------------------

# 7. Phạm vi triển khai đề xuất

Không nên triển khai mọi tính năng nâng cao ngay từ đầu. Nên ưu tiên một
phiên bản hoạt động đầy đủ từ đầu đến cuối.

## Phase 1 -- MVP

### Quiz

-   Tạo thủ công và tạo bằng AI.
-   Trắc nghiệm một đáp án, nhiều đáp án và Đúng/Sai.
-   Làm bài, chấm điểm, xem giải thích.
-   Lưu lịch sử Quiz Attempt.
-   Phân tích kết quả theo chủ đề cơ bản.

### Flashcard

-   Tạo Set và thẻ thủ công.
-   AI tạo thẻ từ tài liệu.
-   Lật thẻ và tự đánh giá.
-   Leitner Box 1--5.
-   Lịch ôn đến hạn.
-   Lưu lịch sử review.

### Learning Path

-   Tạo từ mục tiêu hoặc tài liệu.
-   Có danh sách giai đoạn và bước học.
-   Có trạng thái và tiến độ.
-   Liên kết tài liệu và Quiz.
-   Cho phép người dùng chỉnh sửa bản nháp AI tạo.

### Tích hợp chung

-   Mọi dữ liệu thuộc Workspace.
-   Kiểm tra quyền truy cập ở backend.
-   Lưu dữ liệu học tập.
-   Có thống kê cơ bản.
-   Tạo đề xuất ôn tập từ kết quả Quiz và Flashcard.

## Phase 2 -- Nâng cao

-   Điền khuyết, trả lời ngắn, ghép cặp.
-   AI chấm câu trả lời mở có tiêu chí rõ ràng.
-   Tạo Flashcard từ câu sai trong Quiz.
-   Flashcard có hình ảnh, công thức và nhiều loại nội dung.
-   Lộ trình có nhánh và điều kiện tiên quyết phức tạp.
-   AI tự đề xuất điều chỉnh Learning Path.
-   Thống kê theo chủ đề và theo thời gian.
-   Adaptive Learning sử dụng nhiều tín hiệu để tính mastery.

## Phase 3 -- Cá nhân hóa sâu

-   Điều chỉnh độ khó theo năng lực.
-   Ước lượng khả năng ghi nhớ và nguy cơ quên.
-   Lập kế hoạch ôn tập theo thời gian người dùng có.
-   Tạo bài kiểm tra tổng hợp theo lỗ hổng kiến thức.
-   Tự đề xuất lộ trình học tiếp theo.
-   Giải thích lý do của từng đề xuất và cho phép người dùng chấp
    nhận/từ chối.

------------------------------------------------------------------------

# 8. Yêu cầu kỹ thuật và chất lượng

## 8.1. Backend

-   Mọi API phải xác thực người dùng và quyền sở hữu Workspace.
-   Không tin `workspace_id`, `user_id` hoặc danh sách tài liệu do
    frontend/LLM tự cung cấp nếu chưa được backend xác thực.
-   AI generation nên hỗ trợ trạng thái xử lý, lỗi và retry phù hợp.
-   Lưu bản nháp trước khi người dùng xác nhận.
-   Các thao tác nộp Quiz và ghi nhận Flashcard Review cần tránh ghi
    trùng khi client retry.
-   Các thống kê cần có quy tắc tính toán nhất quán.

## 8.2. AI Generation

AI cần nhận: - Workspace hiện tại. - Mục tiêu tạo nội dung. - Phạm vi
tài liệu được cấp quyền. - Chủ đề và mức độ người học nếu có. - Schema
đầu ra rõ ràng.

AI cần trả về dữ liệu có cấu trúc để backend kiểm tra trước khi lưu.

Cần kiểm tra: - Nội dung không rỗng. - Đáp án đúng tồn tại và hợp lệ. -
Câu hỏi không bị trùng lặp quá mức. - Giải thích phù hợp với đáp án. -
Nguồn tham khảo thực sự tồn tại. - Không bịa số trang hoặc trích dẫn. -
Nội dung không vượt khỏi phạm vi tài liệu được phép nếu chế độ chỉ dùng
tài liệu Workspace đang bật.

## 8.3. Frontend

-   Thể hiện rõ Workspace hiện tại.
-   Có trạng thái loading, empty, error và success.
-   Cho phép người dùng xem trước nội dung AI tạo.
-   Có xác nhận trước thao tác xóa hoặc thay đổi lớn.
-   Hiển thị tiến độ và trạng thái dễ hiểu.
-   Responsive trên desktop và mobile.
-   Có kiểm thử luồng tương tác, không chỉ kiểm tra trang có render.

## 8.4. Kiểm thử tối thiểu

### Quiz

-   Người dùng Workspace A không truy cập Quiz của Workspace B.
-   Câu hỏi và đáp án được lưu đúng.
-   Nộp bài tạo Attempt mới.
-   Retry không tạo kết quả trùng ngoài ý muốn.
-   Điểm và giải thích hiển thị nhất quán.

### Flashcard

-   Box cập nhật đúng theo đánh giá.
-   Lịch ôn tiếp theo được tính đúng.
-   Review được lưu riêng.
-   Thẻ của Workspace khác không xuất hiện trong phiên ôn hiện tại.

### Learning Path

-   Bước học được sắp xếp đúng.
-   Tiến độ tính đúng.
-   Bước Locked không thể hoàn thành trái điều kiện nếu có prerequisite.
-   Chỉnh sửa lộ trình không làm mất lịch sử học.
-   Lộ trình không tự lấy tài liệu từ Workspace khác.

### AI và quyền truy cập

-   Tài liệu không được phép không xuất hiện trong kết quả tạo nội dung.
-   Nội dung AI tạo có thể được kiểm tra trước khi lưu.
-   Xử lý được trường hợp AI trả về dữ liệu sai schema.
-   Xử lý timeout, retry và lỗi provider.
-   Không để LLM tự quyết định quyền truy cập.

------------------------------------------------------------------------

# 9. Định hướng triển khai trên kiến trúc Moon hiện tại

Theo cấu trúc dự án hiện có, Moon đã có các nhóm model và API nền tảng
cho ba chức năng: - `Quiz`, `QuizQuestion`, `QuizAttempt`. -
`FlashcardSet`, `Flashcard` với Leitner 1--5. - `LearningPath`,
`LearningPathStep`. - Các API trong `api/v1/study.py` và các dịch vụ
liên quan. - Các thành phần Adaptive như `SmartNote`, `StudyPlanItem`,
`KnowledgeGraphSnapshot`.

Vì vậy, trước khi viết thêm model hoặc service, cần kiểm tra code hiện
tại để xác định phần nào đã được triển khai thật, phần nào mới chỉ có
schema hoặc cấu trúc dự kiến.

### Thứ tự công việc kỹ thuật

1.  Kiểm tra model, schema, API, service và frontend hiện có của Quiz.
2.  Chạy thử luồng tạo → làm → nộp → xem kết quả → lưu Attempt.
3.  Hoàn thiện Quiz trước vì đây là nguồn dữ liệu đánh giá quan trọng.
4.  Kiểm tra luồng tạo Set → học thẻ → đánh giá → cập nhật Box → lên
    lịch ôn.
5.  Hoàn thiện Learning Path từ tạo → chỉnh sửa → kích hoạt → học từng
    bước → cập nhật tiến độ.
6.  Thống nhất cách liên kết topic/concept giữa Quiz, Flashcard và
    Learning Path.
7.  Kết nối dữ liệu với Adaptive Learning.
8.  Bổ sung kiểm thử quyền Workspace, dữ liệu và các trường hợp lỗi.

**Không nên xây lại toàn bộ kiến trúc, thay RAG hoặc thay LangGraph chỉ
để triển khai ba chức năng này.** Hãy tận dụng các model, service, API
và cơ chế phân quyền đang có; chỉ bổ sung khi đã xác định được khoảng
trống thực tế.

------------------------------------------------------------------------

# 10. Định nghĩa sản phẩm hoàn chỉnh

Ba chức năng được xem là phối hợp tốt khi người dùng có thể thực hiện
trọn vẹn tình huống sau:

1.  Tạo Workspace cho một môn học.
2.  Thêm tài liệu liên quan.
3.  Yêu cầu AI tạo Learning Path phù hợp với mục tiêu.
4.  Học từng bước trong lộ trình và trao đổi với AI Agent.
5.  Tạo Quiz để kiểm tra mức độ hiểu.
6.  Xem phân tích điểm mạnh, điểm yếu.
7.  Tạo Flashcard từ kiến thức quan trọng hoặc câu trả lời sai.
8.  Ôn Flashcard theo lịch.
9.  Hệ thống cập nhật tiến độ và mức độ thành thạo.
10. AI đề xuất nội dung nên học hoặc ôn tiếp theo.

**Đích đến của Moon không phải là có ba công cụ Quiz, Flashcard và
Learning Path, mà là tạo được một hệ thống biết người học đang học gì,
hiểu đến đâu, dễ quên điều gì và nên học gì tiếp theo.**
