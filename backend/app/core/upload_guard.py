"""A3: Kiểm tra an toàn tệp tải lên — magic bytes, chống zip bomb, giới hạn trang PDF & kích thước ảnh."""

from __future__ import annotations

import os
import zipfile
from typing import Optional

from app.core.exceptions import BadRequestException

# Magic bytes whitelist cho các định dạng cho phép
_IMAGE_MAGIC = (
    b"\x89PNG\r\n\x1a\n",  # PNG
    b"\xff\xd8\xff",       # JPEG
    b"BM",                 # BMP
    b"II*\x00",            # TIFF (little-endian)
    b"MM\x00*",            # TIFF (big-endian)
)


def validate_magic_bytes(file_ext: str, head: bytes) -> None:
    """Xác thực loại tệp dựa trên magic bytes thực tế, không chỉ dựa vào đuôi file hay Content-Type."""
    ext = (file_ext or "").lower()
    if not head:
        raise BadRequestException("Tệp tải lên rỗng hoặc không hợp lệ.")

    if ext == ".pdf":
        if not head.lstrip().startswith(b"%PDF-"):
            raise BadRequestException("Nội dung tệp không khớp định dạng PDF hợp lệ.")
        return

    if ext in {".docx", ".epub"}:
        if not head.startswith(b"PK\x03\x04"):
            raise BadRequestException(f"Nội dung tệp không khớp định dạng {ext.upper()} hợp lệ.")
        return

    if ext == ".webp":
        if not (len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP"):
            raise BadRequestException("Nội dung tệp không khớp định dạng ảnh WEBP hợp lệ.")
        return

    if ext in {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}:
        if not any(head.startswith(sig) for sig in _IMAGE_MAGIC):
            raise BadRequestException("Nội dung tệp không khớp định dạng ảnh hợp lệ.")
        return

    if ext in {
        ".txt", ".md", ".markdown",
        ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".cpp", ".c", ".h",
        ".cs", ".go", ".rs", ".sql", ".json", ".csv", ".html", ".css", ".yaml", ".yml",
    }:
        if b"\x00" in head:
            raise BadRequestException("Tệp văn bản/mã nguồn chứa dữ liệu nhị phân không hợp lệ.")
        return

    raise BadRequestException(f"Định dạng {ext} không được hỗ trợ.")


def validate_zip_bomb(
    file_path: str,
    *,
    max_entries: int = 1000,
    max_uncompressed_mb: int = 100,
    max_ratio: float = 100.0,
) -> None:
    """Chống zip bomb cho tệp DOCX / EPUB (đều là file nén ZIP)."""
    max_uncompressed_bytes = max(1, max_uncompressed_mb) * 1024 * 1024
    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            infos = zf.infolist()
            if len(infos) > max_entries:
                raise BadRequestException(
                    f"Tệp nén chứa quá nhiều mục ({len(infos)} > {max_entries}), từ chối để bảo vệ máy chủ."
                )
            total_uncompressed = 0
            total_compressed = 0
            for info in infos:
                # Chặn đường dẫn độc hại bên trong zip
                if ".." in info.filename or info.filename.startswith(("/", "\\")):
                    raise BadRequestException("Tệp nén chứa đường dẫn không an toàn.")
                total_uncompressed += max(0, info.file_size)
                total_compressed += max(0, info.compress_size)
                if total_uncompressed > max_uncompressed_bytes:
                    raise BadRequestException(
                        f"Dung lượng giải nén vượt ngưỡng an toàn ({max_uncompressed_mb} MB)."
                    )
            if total_compressed > 0 and (total_uncompressed / total_compressed) > max_ratio:
                raise BadRequestException("Tỉ lệ nén bất thường (nghi ngờ zip bomb), đã từ chối tệp.")
    except BadRequestException:
        raise
    except zipfile.BadZipFile as exc:
        raise BadRequestException("Tệp DOCX/EPUB bị hỏng hoặc không phải định dạng ZIP hợp lệ.") from exc


def validate_pdf_pages(file_path: str, *, max_pages: int = 200) -> int:
    """Kiểm tra số trang PDF không vượt quá giới hạn an toàn."""
    import fitz  # Lazy import (B1)

    try:
        with fitz.open(file_path) as doc:
            pages = len(doc)
    except Exception as exc:
        raise BadRequestException("Không thể đọc tệp PDF (tệp có thể bị hỏng hoặc mã hóa).") from exc

    if pages > max_pages:
        raise BadRequestException(f"Tệp PDF có {pages} trang, vượt giới hạn tối đa {max_pages} trang.")
    return pages


def validate_image_pixels(file_path: str, *, max_pixels: int = 25_000_000) -> None:
    """Chống decompression bomb cho ảnh tải lên bằng cách kiểm tra kích thước điểm ảnh trước khi giải nén."""
    from PIL import Image  # Lazy import (B1)

    prev_limit = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = max_pixels
    try:
        with Image.open(file_path) as img:
            w, h = img.size
            if w * h > max_pixels:
                raise BadRequestException(
                    f"Ảnh có độ phân giải quá lớn ({w}×{h}), vượt giới hạn an toàn."
                )
    except BadRequestException:
        raise
    except Image.DecompressionBombError as exc:
        raise BadRequestException("Ảnh vượt quá giới hạn giải nén an toàn (decompression bomb).") from exc
    except Exception as exc:
        raise BadRequestException("Không thể đọc tệp ảnh tải lên.") from exc
    finally:
        Image.MAX_IMAGE_PIXELS = prev_limit


def validate_uploaded_file_safety(
    file_path: str,
    file_ext: str,
    *,
    max_pages: int = 200,
    max_pixels: int = 25_000_000,
    max_zip_entries: int = 1000,
    max_zip_uncompressed_mb: int = 100,
) -> Optional[int]:
    """Chạy đầy đủ kiểm tra magic bytes + cấu trúc an toàn cho tệp vừa ghi xuống đĩa."""
    if not os.path.isfile(file_path):
        raise BadRequestException("Không tìm thấy tệp vừa tải lên.")

    with open(file_path, "rb") as f:
        head = f.read(4096)
    validate_magic_bytes(file_ext, head)

    ext = (file_ext or "").lower()
    if ext in {".docx", ".epub"}:
        validate_zip_bomb(
            file_path,
            max_entries=max_zip_entries,
            max_uncompressed_mb=max_zip_uncompressed_mb,
        )
    elif ext == ".pdf":
        return validate_pdf_pages(file_path, max_pages=max_pages)
    elif ext in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}:
        validate_image_pixels(file_path, max_pixels=max_pixels)
    return None
