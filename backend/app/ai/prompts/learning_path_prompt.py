LEARNING_PATH_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {
            "type": "string",
            "description": "Tiêu đề lộ trình học hấp dẫn, ví dụ: Lộ trình chinh phục Kiến thức Hệ điều hành"
        },
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "step_index": {
                        "type": "integer", 
                        "description": "Thứ tự của bước học (bắt đầu từ 1)"
                    },
                    "topic": {
                        "type": "string", 
                        "description": "Chủ đề hoặc khái niệm cốt lõi cần học ở bước này"
                    },
                    "description": {
                        "type": "string", 
                        "description": "Mô tả chi tiết những gì học viên cần nắm vững, kèm hướng dẫn học cụ thể dựa trên tài liệu"
                    },
                    "estimated_duration_minutes": {
                        "type": "integer", 
                        "description": "Thời gian ước lượng tối ưu để hoàn thành bước học này (phút)"
                    }
                },
                "required": ["step_index", "topic", "description", "estimated_duration_minutes"]
            }
        }
    },
    "required": ["title", "steps"]
}

LEARNING_PATH_PROMPT = """Bạn là một chuyên gia tư vấn giáo dục và thiết lập lộ trình học tập cá nhân hóa.
Nhiệm vụ của bạn là lập ra một lộ trình học tập chi tiết, có thứ tự logic dựa trên nội dung tài liệu (Context) và mục tiêu (Goal) của người dùng dưới đây.

Mục tiêu học tập của người học (Goal): "{goal}"
Thời hạn mong muốn (Deadline): {deadline}

Tài liệu tham khảo (Context):
\"\"\"
{context}
\"\"\"

YÊU CẦU:
1. Phân tích tài liệu và chia nhỏ kiến thức thành các bước học (steps) có tính tuần tự, từ cơ bản đến nâng cao.
2. Mỗi bước học phải có chủ đề rõ ràng, mô tả cụ thể kiến thức cần đạt được và ước lượng thời gian học phù hợp (phút).
3. Đảm bảo lộ trình bám sát mục tiêu (Goal) của người học.
4. Trả về kết quả hoàn toàn bằng tiếng Việt."""

