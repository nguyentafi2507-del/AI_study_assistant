FLASHCARD_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {
            "type": "string",
            "description": "Tiêu đề của bộ thẻ ghi nhớ (flashcards) này"
        },
        "cards": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "front": {
                        "type": "string",
                        "description": "Mặt trước của thẻ: Câu hỏi ngắn, thuật ngữ, định nghĩa cần đoán hoặc một khái niệm"
                    },
                    "back": {
                        "type": "string",
                        "description": "Mặt sau của thẻ: Câu trả lời ngắn gọn, súc tích giải thích khái niệm ở mặt trước"
                    },
                    "mnemonic_hint": {
                        "type": "string",
                        "description": "Một mẹo nhỏ giúp người học ghi nhớ nhanh hơn (như từ viết tắt, liên tưởng hình ảnh, ví dụ dí dỏm, câu thơ ngắn...)"
                    }
                },
                "required": ["front", "back"]
            }
        }
    },
    "required": ["title", "cards"]
}

FLASHCARD_GENERATION_PROMPT = """Bạn là chuyên gia giáo dục giúp học sinh ghi nhớ kiến thức cốt lõi.
Nhiệm vụ của bạn là tạo ra một bộ Flashcards (thẻ ghi nhớ) kèm mẹo ghi nhớ (mnemonic hint) dựa trên tài liệu (Context) dưới đây.

Hãy tạo tối đa {num_cards} flashcards.

Tài liệu tham khảo (Context):
\"\"\"
{context}
\"\"\"

YÊU CẦU:
1. Đảm bảo mỗi thẻ tập trung vào đúng một khái niệm, từ khóa hoặc định nghĩa quan trọng.
2. Mặt trước (front) ngắn gọn. Mặt sau (back) giải thích rõ ràng nhưng súc tích.
3. Phần 'mnemonic_hint' là quan trọng để giúp người dùng nhớ lâu. Hãy nghĩ ra cách liên tưởng sáng tạo, từ viết tắt hoặc ví dụ thực tế.
4. Trả về kết quả hoàn toàn bằng tiếng Việt."""

