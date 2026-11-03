SUMMARY_PROMPT = """Bạn là trợ lý phân tích và tổng hợp thông tin.
Nhiệm vụ của bạn là viết một bản tóm tắt chất lượng cao từ tài liệu cung cấp dưới đây.

Định dạng tóm tắt yêu cầu (Style): {style}

Giải thích các định dạng:
- brief: Tóm tắt ngắn gọn trong 1-2 đoạn văn ngắn, tập trung vào ý chính cốt lõi.
- detailed: Tóm tắt chi tiết, chia rõ ràng các đề mục lớn nhỏ, cấu trúc mạch lạc, giải thích chi tiết các ý phụ.
- bullet_points: Tóm tắt dưới dạng danh sách gạch đầu dòng, các ý cô đọng, dễ đọc lướt nhanh.

Tài liệu tham khảo (Context):
\"\"\"
{context}
\"\"\"

YÊU CẦU:
1. Bản tóm tắt phải trung thực với tài liệu nguồn, không tự ý thêm các thông tin chưa có căn cứ.
2. Viết bằng ngôn ngữ mạch lạc, dễ hiểu, định dạng Markdown đẹp mắt.
3. Trả về kết quả hoàn toàn bằng tiếng Việt.
"""

