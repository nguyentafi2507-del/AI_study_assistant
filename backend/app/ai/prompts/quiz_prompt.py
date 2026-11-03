QUIZ_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {
            "type": "string",
            "description": "Tiêu đề của bộ câu hỏi trắc nghiệm dựa trên nội dung được cung cấp"
        },
        "questions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "question_text": {"type": "string", "description": "Nội dung câu hỏi ôn tập"},
                    "question_type": {
                        "type": "string", 
                        "enum": ["MCQ", "OPEN"],
                        "description": "Loại câu hỏi: MCQ (Trắc nghiệm nhiều lựa chọn) hoặc OPEN (Tự luận ngắn)"
                    },
                    "options": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Danh sách 4 đáp án lựa chọn nếu câu hỏi là MCQ. Để rỗng hoặc null nếu câu hỏi là OPEN."
                    },
                    "correct_answer": {
                        "type": "string", 
                        "description": "Đáp án đúng chính xác. Đối với MCQ, phải khớp hoàn toàn với một trong các lựa chọn ở options. Với OPEN, là câu trả lời mẫu ngắn gọn."
                    },
                    "explanation": {
                        "type": "string", 
                        "description": "Lời giải thích cặn kẽ tại sao đáp án đó lại đúng."
                    }
                },
                "required": ["question_text", "question_type", "correct_answer"]
            }
        }
    },
    "required": ["title", "questions"]
}

QUIZ_GENERATION_PROMPT = """Bạn là một trợ lý học tập AI chuyên nghiệp.
Nhiệm vụ của bạn là tạo ra một bộ câu hỏi ôn tập chất lượng cao dựa trên đoạn tài liệu (Context) được cung cấp dưới đây.

Độ khó yêu cầu: {difficulty}
Số lượng câu hỏi yêu cầu: {num_questions}

Tài liệu tham khảo (Context):
\"\"\"
{context}
\"\"\"

YÊU CẦU:
1. Chỉ sử dụng thông tin có trong đoạn tài liệu trên để đặt câu hỏi. Không tự ý bịa đặt hoặc sử dụng kiến thức bên ngoài nếu không có căn cứ từ tài liệu.
2. Đảm bảo câu hỏi có tính thực tế, kiểm tra khả năng hiểu bài của học viên.
3. Nếu yêu cầu MCQ, bạn phải cung cấp chính xác 4 lựa chọn trong mảng 'options'.
4. Trả về kết quả hoàn toàn bằng tiếng Việt."""

