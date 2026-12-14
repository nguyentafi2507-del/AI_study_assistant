"""Kiểm thử đa chủ đề (Code, Ngôn ngữ, Toán, Xã hội, Chính trị, Nghệ thuật) & các trường hợp xấu nhất."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image

from app.ai.agent.tools import allowed_tools_for_message
from app.core.document_extractor import extract_document
from app.core.exceptions import BadRequestException
from app.core.upload_guard import validate_magic_bytes, validate_uploaded_file_safety
from app.core import vision_ocr


def test_multidomain_file_extraction_and_upload_guard(tmp_path: Path):
    """Kiểm tra nạp & kiểm duyệt tài liệu cho 6 lĩnh vực: Code, Ngôn ngữ, Toán, Xã hội, Chính trị, Nghệ thuật."""
    # 1. Code (.py) -> tự bọc fenced code block & qua upload_guard
    py_file = tmp_path / "quicksort.py"
    py_file.write_text("def quicksort(arr):\n    return sorted(arr)  # O(n log n)\n", encoding="utf-8")
    validate_uploaded_file_safety(str(py_file), ".py")
    res_py = extract_document(str(py_file))
    assert res_py.segments[0].text.startswith("```py\n")
    assert "def quicksort" in res_py.segments[0].text

    # 2. Ngôn ngữ đa chữ viết (JP / KR / ZH / VI) định dạng UTF-16 BOM
    lang_file = tmp_path / "languages.txt"
    lang_file.write_text("日本語の文法 · 한국어 문법 · 中文语法 · Ngữ pháp Tiếng Việt", encoding="utf-16")
    res_lang = extract_document(str(lang_file))
    assert "日本語" in res_lang.segments[0].text
    assert "한국어" in res_lang.segments[0].text
    assert "Tiếng Việt" in res_lang.segments[0].text

    # 3. Xã hội / Chính trị / Nghệ thuật (.md có bảng & trích dẫn)
    soc_file = tmp_path / "lich_su_chinh_tri_nghe_thuat.md"
    soc_file.write_text(
        "# Điều 1 Hiến pháp & Lịch sử Mỹ thuật\n\n"
        "| Giai đoạn | Tác phẩm / Sự kiện | Tác giả |\n"
        "| --- | --- | --- |\n"
        "| Phục Hưng | Mona Lisa | Leonardo da Vinci |\n",
        encoding="utf-8",
    )
    validate_uploaded_file_safety(str(soc_file), ".md")
    res_soc = extract_document(str(soc_file))
    assert "Mona Lisa" in res_soc.segments[0].text


def test_vision_ocr_preprocessing_handles_tiny_transparent_huge_webp_and_corrupt(tmp_path: Path, monkeypatch):
    """Tiền xử lý ảnh Vision OCR: ảnh nhỏ (upscale), ảnh nền trong suốt RGBA, ảnh quá lớn (downscale), .webp và bytes hỏng."""
    # Ảnh nhỏ có nền trong suốt RGBA (hay gặp ở ảnh chụp/cắt công thức toán)
    tiny_rgba = Image.new("RGBA", (320, 120), (0, 0, 0, 0))
    buf_tiny = io.BytesIO()
    tiny_rgba.save(buf_tiny, format="PNG")
    out_bytes, out_mime = vision_ocr._preprocess_image_for_ocr(buf_tiny.getvalue(), "image/png")
    assert out_mime in ("image/png", "image/jpeg")
    with Image.open(io.BytesIO(out_bytes)) as processed:
        assert processed.mode == "RGB"
        assert max(processed.size) > 320  # đã được phóng to cho sắc nét

    # Ảnh quá lớn (3000x2000) -> tự thu về <= MAX_VISION_DIM để không bị bỏ qua Vision OCR
    huge_img = Image.new("RGB", (3000, 2000), (255, 255, 255))
    buf_huge = io.BytesIO()
    huge_img.save(buf_huge, format="JPEG", quality=85)
    out_huge, _ = vision_ocr._preprocess_image_for_ocr(buf_huge.getvalue(), "image/jpeg")
    with Image.open(io.BytesIO(out_huge)) as processed_huge:
        assert max(processed_huge.size) <= vision_ocr.MAX_VISION_DIM

    # Ảnh .webp hợp lệ -> qua upload_guard & direct Vision OCR
    webp_path = tmp_path / "chart_dan_so.webp"
    Image.new("RGB", (600, 400), (240, 240, 240)).save(webp_path, format="WEBP")
    validate_uploaded_file_safety(str(webp_path), ".webp")

    monkeypatch.setenv("VISION_OCR_IN_TESTS", "1")
    monkeypatch.setattr(
        vision_ocr,
        "_call_gemini_vision",
        lambda b64, mime: "[Biểu đồ: Dân số 2020-2025]\n| Năm | Triệu người |\n| --- | --- |\n| 2025 | 101.2 |",
    )
    res_webp = extract_document(str(webp_path))
    assert res_webp.used_ocr is True
    assert "Biểu đồ: Dân số" in res_webp.segments[0].text

    # Bytes hỏng -> không crash, trả lại nguyên bytes
    corrupt_bytes, corrupt_mime = vision_ocr._preprocess_image_for_ocr(b"not-an-image", "image/png")
    assert corrupt_bytes == b"not-an-image"
    assert corrupt_mime == "image/png"


def test_multidomain_chat_tool_gating_and_negation():
    """Tất cả 6 lĩnh vực & câu phủ định ('đừng tạo flashcard/quiz/xuất file') không bao giờ kích hoạt nhầm tool."""
    read_only = {"list_documents", "search_documents"}
    prompts = [
        # Toán
        "Giải đề thi toán có phân số lồng nhau này giúp tôi, đừng tạo flashcard hay quiz nhé",
        "Giải phương trình này từng bước, không cần xuất file PDF",
        # Code
        "Debug đoạn code Python và giải thích độ phức tạp thuật toán",
        # Ngôn ngữ
        "Dịch đoạn văn tiếng Nhật này sang tiếng Việt và giải thích ngữ pháp N2",
        # Xã hội
        "Phân tích biểu đồ tăng trưởng dân số và so sánh nguyên nhân lịch sử",
        # Chính trị
        "Giải thích cơ chế tam quyền phân lập trong tài liệu Hiến pháp này",
        # Nghệ thuật
        "Phân tích bố cục, ánh sáng và trường phái hội họa của bức tranh này",
        # Trường hợp xấu nhất: toàn emoji hoặc siêu dài
        "😭😭😭 ??? !!!",
        "Giải thích khái niệm này " + ("chi tiết " * 500),
    ]
    for p in prompts:
        assert allowed_tools_for_message(p) == read_only, f"Sai tool cho prompt: {p[:80]!r}"


def test_worst_case_malicious_or_corrupt_uploads(tmp_path: Path):
    """Từ chối sạch (BadRequestException 400, không 500) với tệp giả mạo đuôi, rỗng, hoặc nhị phân giả mã nguồn."""
    # File rỗng
    with pytest.raises(BadRequestException):
        validate_magic_bytes(".pdf", b"")

    # File .exe đổi đuôi thành .png
    fake_png = tmp_path / "virus.png"
    fake_png.write_bytes(b"MZ\x90\x00\x03\x00\x00\x00fake-exe-payload")
    with pytest.raises(BadRequestException):
        validate_uploaded_file_safety(str(fake_png), ".png")

    # File .webp giả mạo
    fake_webp = tmp_path / "fake.webp"
    fake_webp.write_bytes(b"RIFF\x00\x00\x00\x00FAKEnotwebp")
    with pytest.raises(BadRequestException):
        validate_uploaded_file_safety(str(fake_webp), ".webp")

    # File nhị phân đổi đuôi thành .py
    fake_py = tmp_path / "binary.py"
    fake_py.write_bytes(b"\x7fELF\x02\x01\x01\x00binary")
    with pytest.raises(BadRequestException):
        validate_uploaded_file_safety(str(fake_py), ".py")
