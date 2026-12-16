# app/core/document_extractor.py
# Trích xuất văn bản từ nhiều định dạng tài liệu:
#   .pdf            PyMuPDF; trang không có chữ (ảnh scan) thì OCR; bảng kẻ ô được chuyển thành bảng Markdown
#   .png .jpg ...   OCR
#   .docx           python-docx (đoạn văn, tiêu đề, bảng)
#   .txt .md        đọc thẳng, tự đoán mã hóa
#   .epub           đọc các chương theo thứ tự trong sách
#
# OCR cần Tesseract cài trên máy chủ (và gói ngôn ngữ `vie`); không có thì chỉ ảnh/PDF scan bị lỗi, các định dạng khác vẫn chạy.
# Biến môi trường tùy chọn: OCR_LANGUAGES (mặc định "vie+eng"), OCR_DPI (mặc định 200).

import logging
import os
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import List, Optional
from urllib.parse import unquote

def _fitz():
    import fitz  # PyMuPDF (lazy import để giảm RSS lúc khởi động)
    return fitz

from app.core.exceptions import DocumentProcessingException

logger = logging.getLogger("app.document_extractor")

PDF_EXTS = {".pdf"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
DOCX_EXTS = {".docx"}
CODE_EXTS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".cpp", ".c", ".h",
    ".cs", ".go", ".rs", ".sql", ".json", ".csv", ".html", ".css", ".yaml", ".yml",
}
TEXT_EXTS = {".txt", ".md", ".markdown"} | CODE_EXTS
EPUB_EXTS = {".epub"}
ALLOWED_EXTENSIONS = PDF_EXTS | IMAGE_EXTS | DOCX_EXTS | TEXT_EXTS | EPUB_EXTS

OCR_LANGS = os.getenv("OCR_LANGUAGES", "vie+eng")
OCR_DPI = int(os.getenv("OCR_DPI", "200"))
MIN_TEXT_CHARS = 20  # trang có ít chữ hơn mức này (và có ảnh) được coi là trang scan


@dataclass
class Segment:
    """Một đoạn văn bản liền mạch. `page` là số trang (từ 1) với PDF/ảnh, None với định dạng không chia trang."""

    text: str
    page: Optional[int] = None


@dataclass
class ExtractResult:
    segments: List[Segment] = field(default_factory=list)
    page_count: int = 0  # 0 = định dạng không chia trang (DOCX, TXT, EPUB...)
    used_ocr: bool = False


class OcrUnavailable(Exception):
    pass


# ───────────────────────── OCR ─────────────────────────
def _ocr_languages() -> List[str]:
    seen: List[str] = []
    for lang in (OCR_LANGS, "eng"):
        if lang and lang not in seen:
            seen.append(lang)
    return seen


def _ocr_page(page, raw_image_bytes: Optional[bytes] = None, mime_type: str = "image/png") -> str:
    # Ưu tiên Vision LLM OCR (Gemini / Groq / Ollama Vision) để đọc chính xác công thức toán học & ký hiệu LaTeX
    try:
        from app.core.vision_ocr import extract_text_with_vision_ocr

        img_bytes = raw_image_bytes
        img_mime = mime_type
        if not img_bytes:
            pix = page.get_pixmap(dpi=max(OCR_DPI, 260))
            img_bytes = pix.tobytes("png")
            img_mime = "image/png"
        vision_text = extract_text_with_vision_ocr(img_bytes, mime_type=img_mime)
        if vision_text:
            return vision_text
    except Exception as exc:
        logger.warning("Vision OCR gặp lỗi (%s), chuyển sang Tesseract OCR dự phòng.", type(exc).__name__)

    try:
        tessdata = _fitz().get_tessdata()
    except Exception as e:
        raise OcrUnavailable(str(e))
    if not tessdata:
        raise OcrUnavailable("Không tìm thấy dữ liệu Tesseract")

    last: Optional[Exception] = None
    for lang in _ocr_languages():
        try:
            tp = page.get_textpage_ocr(language=lang, dpi=OCR_DPI, full=True, tessdata=tessdata)
            if lang != OCR_LANGS:
                logger.warning("OCR dùng ngôn ngữ dự phòng '%s' (chưa cài '%s').", lang, OCR_LANGS)
            return page.get_text(textpage=tp)
        except Exception as e:  # gói ngôn ngữ chưa cài, v.v.
            last = e
    raise OcrUnavailable(str(last))


# ───────────────────────── PDF / ảnh ─────────────────────────
def _rows_to_markdown(rows: List[List[str]]) -> str:
    rows = [[(c or "").replace("|", "/").replace("\n", " ").strip() for c in r] for r in rows if r]
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "| " + " | ".join(["---"] * width) + " |"]
    lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(lines)


def _overlap_ratio(block: "fitz.Rect", other: "fitz.Rect") -> float:
    area = block.get_area()
    if area <= 0:
        return 0.0
    inter = block & other
    return 0.0 if inter.is_empty else inter.get_area() / area


def _page_text(page) -> str:
    """Văn bản của một trang. Trang có bảng kẻ ô: phần chữ ngoài bảng + bảng dạng Markdown theo đúng vị trí."""
    from app.config import settings

    try:
        # Trên Render Free (0.1 vCPU) hoặc trang có đồ thị/hình vẽ dày đặc (> 120 vector paths),
        # page.find_tables() cực kỳ tốn CPU (5-10s/trang). Chỉ chạy khi không phải render_free và số nét vẽ vừa phải.
        use_table_finder = getattr(settings, "MOON_PROFILE", "safe") != "render_free"
        if use_table_finder:
            drawings = page.get_drawings()
            if drawings and 6 <= len(drawings) <= 120:
                finder = page.find_tables()
                tables = list(finder.tables) if finder else []
            else:
                tables = []
        else:
            tables = []
    except Exception:
        tables = []
    if not tables:
        if settings.EXTRACT_SYMBOL_FONT_FIX:
            from app.core.symbol_font_fix import extract_page_text_with_symbol_fix

            text_fixed, _ = extract_page_text_with_symbol_fix(page)
            return text_fixed
        return page.get_text()

    rects = [_fitz().Rect(t.bbox) for t in tables]
    items = []  # (vị trí dọc, nội dung)
    for b in page.get_text("blocks", sort=True):
        x0, y0, x1, y1, text, _, btype = b[:7]
        if btype != 0 or not text.strip():
            continue
        r = _fitz().Rect(x0, y0, x1, y1)
        if any(_overlap_ratio(r, tr) > 0.5 for tr in rects):
            continue  # chữ nằm trong bảng: sẽ được thay bằng bản Markdown
        items.append((y0, text.strip()))
    for t, tr in zip(tables, rects):
        try:
            md = t.to_markdown().replace("<br>", " ")  # ô nhiều dòng: PyMuPDF dùng <br>
        except Exception:
            md = ""
        if md.strip():
            items.append((tr.y0, md.strip()))
    items.sort(key=lambda x: x[0])
    return "\n\n".join(text for _, text in items)


def _extract_pdf_like(path: str, force_ocr: bool = False) -> ExtractResult:
    result = ExtractResult()
    ocr_missing = False
    raw_img_bytes: Optional[bytes] = None
    raw_img_mime = "image/png"
    if force_ocr:
        ext = os.path.splitext(path)[1].lower()
        if ext in IMAGE_EXTS:
            try:
                if os.path.getsize(path) <= 25 * 1024 * 1024:
                    with open(path, "rb") as f:
                        raw_img_bytes = f.read()
                    raw_img_mime = {
                        ".png": "image/png",
                        ".jpg": "image/jpeg",
                        ".jpeg": "image/jpeg",
                        ".webp": "image/webp",
                        ".bmp": "image/bmp",
                        ".tif": "image/tiff",
                        ".tiff": "image/tiff",
                    }.get(ext, "image/png")
            except Exception:
                raw_img_bytes = None
            # Thử Vision OCR trực tiếp ngay trên ảnh gốc (hỗ trợ cả .webp kể cả khi PyMuPDF không mở trực tiếp)
            if raw_img_bytes:
                try:
                    from app.core.vision_ocr import extract_text_with_vision_ocr

                    direct_text = extract_text_with_vision_ocr(raw_img_bytes, mime_type=raw_img_mime)
                    if direct_text and direct_text.strip():
                        return ExtractResult(segments=[Segment(text=direct_text.strip(), page=1)], page_count=1, used_ocr=True)
                except Exception as exc:
                    logger.warning("Direct Vision OCR thất bại (%s), chuyển sang PyMuPDF/Tesseract.", type(exc).__name__)
    try:
        doc = _fitz().open(path)
    except Exception as e:
        raise DocumentProcessingException(f"Không thể mở file: {str(e)}")

    with doc:
        result.page_count = len(doc)
        for i, page in enumerate(doc, start=1):
            text = "" if force_ocr else _page_text(page)
            if force_ocr or (len(text.strip()) < MIN_TEXT_CHARS and page.get_images()):
                try:
                    ocr_text = _ocr_page(
                        page,
                        raw_image_bytes=raw_img_bytes if (force_ocr and i == 1) else None,
                        mime_type=raw_img_mime,
                    )
                    if ocr_text.strip():
                        text = ocr_text
                        result.used_ocr = True
                except OcrUnavailable as e:
                    ocr_missing = True
                    logger.warning("Không OCR được trang %d: %s", i, e)
            if text.strip():
                result.segments.append(Segment(text=text, page=i))

    if not result.segments:
        if ocr_missing:
            raise DocumentProcessingException(
                "Tài liệu là ảnh scan nhưng máy chủ chưa có OCR. Hãy cài Tesseract (kèm gói ngôn ngữ 'vie') "
                "hoặc dùng bản PDF có chữ."
            )
        raise DocumentProcessingException("Không trích xuất được nội dung (tài liệu rỗng hoặc ảnh không có chữ).")
    return result


# ───────────────────────── DOCX ─────────────────────────
def _extract_docx(path: str) -> ExtractResult:
    try:
        import docx
        from docx.table import Table
        from docx.text.paragraph import Paragraph
    except ImportError:
        raise DocumentProcessingException("Máy chủ thiếu thư viện python-docx để đọc file Word.")

    try:
        document = docx.Document(path)
    except Exception as e:
        raise DocumentProcessingException(f"Không thể mở file Word: {str(e)}")

    parts: List[str] = []
    for child in document.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            para = Paragraph(child, document)
            text = para.text.strip()
            if not text:
                continue
            try:
                style = para.style.name if para.style is not None else ""
            except Exception:
                style = ""
            m = re.match(r"Heading (\d)", style or "")
            parts.append(("#" * min(int(m.group(1)), 4) + " " + text) if m else text)
        elif tag == "tbl":
            table = Table(child, document)
            rows = [[" ".join(c.text.split()) for c in row.cells] for row in table.rows]
            md = _rows_to_markdown(rows)
            if md:
                parts.append(md)

    text = "\n\n".join(parts)
    if not text.strip():
        raise DocumentProcessingException("File Word không có nội dung văn bản.")
    return ExtractResult(segments=[Segment(text=text)], page_count=0)


# ───────────────────────── TXT / MD ─────────────────────────
def _read_text(path: str) -> str:
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace")
    for enc in ("utf-8-sig", "cp1258"):  # cp1258 = bảng mã tiếng Việt của Windows
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def _extract_text(path: str) -> ExtractResult:
    text = _read_text(path)
    if not text.strip():
        raise DocumentProcessingException("File văn bản rỗng.")
    ext = os.path.splitext(path)[1].lower()
    if ext in CODE_EXTS and ext not in (".csv",):
        lang = ext.lstrip(".")
        text = f"```{lang}\n{text}\n```"
    return ExtractResult(segments=[Segment(text=text)], page_count=0)


# ───────────────────────── EPUB ─────────────────────────
_BLOCK_TAGS = {"p", "div", "br", "li", "tr", "section", "article", "blockquote", "pre", "table",
               "h1", "h2", "h3", "h4", "h5", "h6"}
_SKIP_TAGS = {"script", "style", "head"}


class _HtmlToText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: List[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP_TAGS:
            self._skip += 1
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in _SKIP_TAGS:
            self._skip = max(0, self._skip - 1)
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)

    def text(self) -> str:
        raw = "".join(self.parts)
        lines = [" ".join(line.split()) for line in raw.splitlines()]
        return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _extract_epub(path: str) -> ExtractResult:
    try:
        with zipfile.ZipFile(path) as z:
            container = ET.fromstring(z.read("META-INF/container.xml"))
            rootfile = container.find(".//{*}rootfile").get("full-path")
            opf = ET.fromstring(z.read(rootfile))
            base = posixpath.dirname(rootfile)

            manifest = {
                it.get("id"): (it.get("href"), it.get("media-type") or "")
                for it in opf.findall(".//{*}manifest/{*}item")
            }
            spine = [ref.get("idref") for ref in opf.findall(".//{*}spine/{*}itemref")]

            segments: List[Segment] = []
            for idref in spine:
                href, media = manifest.get(idref, (None, ""))
                if not href or "html" not in media:
                    continue
                name = posixpath.normpath(posixpath.join(base, unquote(href)))
                try:
                    html = z.read(name).decode("utf-8", errors="replace")
                except KeyError:
                    continue
                parser = _HtmlToText()
                parser.feed(html)
                text = parser.text()
                if text:
                    segments.append(Segment(text=text))
    except (zipfile.BadZipFile, KeyError, ET.ParseError, AttributeError) as e:
        raise DocumentProcessingException(f"Không đọc được file EPUB: {str(e)}")

    if not segments:
        raise DocumentProcessingException("File EPUB không có nội dung văn bản.")
    return ExtractResult(segments=segments, page_count=0)


# ───────────────────────── Điểm vào ─────────────────────────
def extract_document(file_path: str) -> ExtractResult:
    ext = os.path.splitext(file_path)[1].lower()
    if ext in PDF_EXTS:
        return _extract_pdf_like(file_path)
    if ext in IMAGE_EXTS:
        return _extract_pdf_like(file_path, force_ocr=True)
    if ext in DOCX_EXTS:
        return _extract_docx(file_path)
    if ext in TEXT_EXTS:
        return _extract_text(file_path)
    if ext in EPUB_EXTS:
        return _extract_epub(file_path)
    raise DocumentProcessingException(f"Định dạng '{ext}' chưa được hỗ trợ.")