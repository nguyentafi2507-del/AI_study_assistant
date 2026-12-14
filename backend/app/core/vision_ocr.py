"""Vision OCR chất lượng cao cho ảnh chụp & trang PDF scan đa dạng dữ liệu:
  - Toán học / Vật lý / Hóa học (phép tính dài, phân số nhiều tầng, tích phân, ma trận, hệ PT → LaTeX chuẩn)
  - Biểu đồ (cột, tròn, đường, đồ thị hàm số → tiêu đề, trục, đơn vị, bảng số liệu & xu hướng)
  - Bảng biểu (giữ nguyên hàng, cột, đơn vị → bảng Markdown)
  - Bản đồ / Sơ đồ / Hình vẽ hình học / Mạch điện / Quy trình (nhãn, quan hệ, giả thiết)
  - Mã nguồn / Ảnh chụp màn hình code / Văn bản đa ngôn ngữ (xã hội, lịch sử, chính trị, nghệ thuật)

Tiền xử lý ảnh nhẹ bằng Pillow (xoay đúng EXIF, ghép nền trắng cho ảnh trong suốt, phóng to ảnh nhỏ/mờ,
tăng nhẹ độ sắc nét và nén thông minh ảnh quá lớn) rồi gọi Vision LLM miễn phí theo thứ tự dự phòng,
chỉ rơi về Tesseract OCR khi không có provider Vision nào khả dụng:
  1. Google Gemini Vision (`gemini-2.5-flash` — miễn phí, đọc tiếng Việt + LaTeX + biểu đồ/bảng cực chuẩn)
  2. Groq Vision (`meta-llama/llama-4-scout-17b-16e-instruct` — miễn phí, siêu nhanh)
  3. Ollama Vision (local, khi đặt biến môi trường `OLLAMA_VISION_MODEL`, vd: `qwen2.5vl:7b`)
"""

from __future__ import annotations

import base64
import io
import logging
import os
import re
from typing import Optional, Tuple

import httpx

logger = logging.getLogger("app.vision_ocr")

VISION_OCR_TIMEOUT_SECONDS = float(os.getenv("VISION_OCR_TIMEOUT_SECONDS", "45"))
GROQ_VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct")
MAX_VISION_DIM = 2200
MIN_UPSCALE_DIM = 1200
MAX_VISION_BYTES = 4 * 1024 * 1024  # 4 MB sau nén để đảm bảo mọi API Vision đều nhận mượt

VISION_OCR_PROMPT = (
    "Hãy đọc và CHUYỂN ĐỔI CHÍNH XÁC 100% toàn bộ nội dung trong ảnh sang văn bản Markdown chuẩn.\n"
    "QUY TẮC BẮT BUỘC:\n"
    "1. **CHỈ CHÉP LẠI / MÔ TẢ ĐÚNG SỰ THẬT TRONG ẢNH**: TUYỆT ĐỐI KHÔNG tự giải bài, KHÔNG tính rút gọn, "
    "KHÔNG thêm lời giải, KHÔNG sửa đề hay bịa thông tin không có trong ảnh.\n"
    "2. **Toán học / Khoa học (ĐẶC BIỆT CẨN THẬN với phép tính dài & phân số)**:\n"
    "   - Kiểm tra thật kỹ từng tử số, mẫu số của phân số (kể cả phân số lồng nhau `\\frac{...}{...}`), "
    "dấu ngoặc `(...)`, `[...]`, dấu cộng/trừ/nhân/chia, số mũ, chỉ số dưới, căn thức `\\sqrt{...}`, "
    "tích phân, giới hạn, tổng, đạo hàm, hệ phương trình `\\begin{cases}...\\end{cases}`, ma trận.\n"
    "   - Mọi công thức viết bằng **LaTeX chuẩn** (`$...$` cho inline, `$$...$$` cho công thức riêng dòng).\n"
    "   - Giữ nguyên đánh số câu (`Câu 1:`, `Bài 2:`, `a)`, `b)`, đáp án `A.`, `B.`, `C.`, `D.`).\n"
    "3. **Bảng biểu (Tables)**: Chuyển chính xác thành bảng Markdown giữ nguyên đầy đủ hàng, cột, tiêu đề và đơn vị.\n"
    "4. **Biểu đồ & Đồ thị (Charts / Graphs)**: Ghi `[Biểu đồ: <tiêu đề/loại>]`, ghi rõ nhãn trục hoành/trục tung, "
    "đơn vị, chú giải (legend), trích các mốc số liệu đọc được dưới dạng bảng Markdown và nêu ngắn xu hướng chính.\n"
    "5. **Bản đồ / Sơ đồ / Hình vẽ hình học / Mạch điện / Quy trình**: Ghi `[Hình vẽ / Bản đồ / Sơ đồ: <tiêu đề>]`, "
    "liệt kê có cấu trúc toàn bộ tên địa danh/điểm/nhãn, chú giải, tỷ lệ, mũi tên quan hệ và giả thiết hình học "
    "(góc vuông, song song, độ dài, ký hiệu bằng nhau...).\n"
    "6. **Mã nguồn / Terminal**: Giữ nguyên thụt lề và bọc trong khối ```` ```<ngôn-ngữ> ... ``` ````.\n"
    "7. **Văn bản đa ngôn ngữ / Xã hội / Lịch sử / Chính trị / Nghệ thuật**: Giữ nguyên ngôn ngữ gốc, tên riêng, "
    "mốc thời gian, trích dẫn và chú thích ảnh.\n"
    "8. Chỉ xuất trực tiếp nội dung đã đọc được, không viết lời mở đầu hay kết thúc thừa."
)

_THINK_BLOCK_RE = re.compile(r"<think>[\s\S]*?</think>", re.IGNORECASE)


def _clean_ocr_output(text: str) -> str:
    cleaned = _THINK_BLOCK_RE.sub("", text or "").strip()
    m = re.match(r"^```(?:markdown|md|latex|text)?\s*\n([\s\S]*?)\n```\s*$", cleaned)
    if m:
        cleaned = m.group(1).strip()
    return cleaned


def _vision_ocr_enabled() -> bool:
    raw = os.getenv("VISION_OCR_ENABLED", "true").strip().lower()
    if raw in ("0", "false", "no", "off"):
        return False
    if os.getenv("PYTEST_CURRENT_TEST") and os.getenv("VISION_OCR_IN_TESTS", "0") != "1":
        return False
    return True


def _preprocess_image_for_ocr(image_bytes: bytes, mime_type: str = "image/png") -> Tuple[bytes, str]:
    """Tiền xử lý ảnh trước khi gửi Vision LLM:
    - Xoay đúng chiều theo EXIF (ảnh chụp điện thoại).
    - Ghép nền trắng cho ảnh có kênh alpha (tránh chữ đen trên nền trong suốt bị mất).
    - Phóng to nhẹ ảnh độ phân giải thấp (< 1200px) & tăng nhẹ độ tương phản/sắc nét để đọc rõ phân số/số mũ.
    - Thu gọn/nén thông minh ảnh quá lớn (> 2200px hoặc > 4 MB) để không bị bỏ qua Vision OCR.
    """
    try:
        from PIL import Image, ImageEnhance, ImageOps

        with Image.open(io.BytesIO(image_bytes)) as raw_img:
            img = ImageOps.exif_transpose(raw_img)
            # Xử lý ảnh trong suốt (RGBA/LA/P có alpha) -> ghép lên nền trắng
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                rgba = img.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[-1])
                img = bg
            elif img.mode != "RGB":
                img = img.convert("RGB")

            w, h = img.size
            longest = max(w, h)
            modified = False

            if 0 < longest < MIN_UPSCALE_DIM:
                scale = min(2.0, 1600.0 / float(longest))
                img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
                img = ImageEnhance.Contrast(img).enhance(1.12)
                img = ImageEnhance.Sharpness(img).enhance(1.35)
                modified = True
            elif longest > MAX_VISION_DIM:
                scale = MAX_VISION_DIM / float(longest)
                img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
                modified = True
            else:
                # Tăng nhẹ độ nét cho ảnh chụp chữ/công thức
                img = ImageEnhance.Sharpness(img).enhance(1.15)
                modified = True

            if not modified and len(image_bytes) <= MAX_VISION_BYTES and mime_type in ("image/png", "image/jpeg"):
                return image_bytes, mime_type

            buf = io.BytesIO()
            img.save(buf, format="PNG", optimize=True)
            out_bytes = buf.getvalue()
            out_mime = "image/png"

            if len(out_bytes) > MAX_VISION_BYTES:
                buf_jpg = io.BytesIO()
                img.save(buf_jpg, format="JPEG", quality=92, optimize=True)
                out_bytes = buf_jpg.getvalue()
                out_mime = "image/jpeg"

            return out_bytes, out_mime
    except Exception as exc:
        logger.debug("Bỏ qua tiền xử lý Pillow (%s), dùng ảnh gốc", type(exc).__name__)
        return image_bytes, mime_type


def _call_gemini_vision(image_b64: str, mime_type: str) -> Optional[str]:
    from app.ai.key_pool import get_provider_keys
    from app.config import settings

    keys = [k for k in get_provider_keys("gemini") if k.startswith("AIza")]
    if not keys:
        return None

    model = (settings.GEMINI_MODEL or "gemini-2.5-flash").strip()
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": VISION_OCR_PROMPT},
                    {"inline_data": {"mime_type": mime_type, "data": image_b64}},
                ]
            }
        ],
        "generationConfig": {"temperature": 0.0, "maxOutputTokens": 6144},
    }

    with httpx.Client(timeout=VISION_OCR_TIMEOUT_SECONDS) as client:
        for key in keys:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                resp = client.post(url, params={"key": key}, json=payload)
                if resp.status_code != 200:
                    logger.warning("Gemini Vision OCR HTTP %d", resp.status_code)
                    continue
                data = resp.json()
                candidates = data.get("candidates") or []
                if not candidates:
                    continue
                parts = ((candidates[0].get("content") or {}).get("parts")) or []
                text = "".join(str(p.get("text", "")) for p in parts if isinstance(p, dict))
                cleaned = _clean_ocr_output(text)
                if cleaned:
                    logger.info("Vision OCR thành công qua Gemini (%s, %d ký tự)", model, len(cleaned))
                    return cleaned
            except Exception as exc:
                logger.warning("Gemini Vision OCR lỗi (%s), thử key/provider tiếp theo", type(exc).__name__)
    return None


def _call_groq_vision(image_b64: str, mime_type: str) -> Optional[str]:
    from app.ai.key_pool import get_provider_keys

    keys = [k.strip() for k in get_provider_keys("groq") if k.strip().startswith("gsk_")]
    if not keys:
        return None

    data_url = f"data:{mime_type};base64,{image_b64}"
    payload = {
        "model": GROQ_VISION_MODEL,
        "temperature": 0.0,
        "max_tokens": 4096,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": VISION_OCR_PROMPT},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ],
    }

    with httpx.Client(timeout=VISION_OCR_TIMEOUT_SECONDS) as client:
        for key in keys:
            try:
                resp = client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    json=payload,
                )
                if resp.status_code != 200:
                    logger.warning("Groq Vision OCR HTTP %d", resp.status_code)
                    continue
                data = resp.json()
                choices = data.get("choices") or []
                if not choices:
                    continue
                content = (choices[0].get("message") or {}).get("content") or ""
                cleaned = _clean_ocr_output(str(content))
                if cleaned:
                    logger.info("Vision OCR thành công qua Groq (%s, %d ký tự)", GROQ_VISION_MODEL, len(cleaned))
                    return cleaned
            except Exception as exc:
                logger.warning("Groq Vision OCR lỗi (%s), thử key/provider tiếp theo", type(exc).__name__)
    return None


def _call_ollama_vision(image_b64: str) -> Optional[str]:
    from app.config import settings

    vision_model = os.getenv("OLLAMA_VISION_MODEL", "").strip()
    if not vision_model:
        return None
    base = (settings.OLLAMA_BASE_URL or "http://localhost:11434").rstrip("/")
    payload = {
        "model": vision_model,
        "prompt": VISION_OCR_PROMPT,
        "images": [image_b64],
        "stream": False,
        "options": {"temperature": 0.0},
    }
    try:
        with httpx.Client(timeout=VISION_OCR_TIMEOUT_SECONDS) as client:
            resp = client.post(f"{base}/api/generate", json=payload)
            if resp.status_code != 200:
                logger.warning("Ollama Vision OCR HTTP %d", resp.status_code)
                return None
            cleaned = _clean_ocr_output(str(resp.json().get("response") or ""))
            if cleaned:
                logger.info("Vision OCR thành công qua Ollama (%s, %d ký tự)", vision_model, len(cleaned))
                return cleaned
    except Exception as exc:
        logger.warning("Ollama Vision OCR lỗi (%s)", type(exc).__name__)
    return None


def extract_text_with_vision_ocr(image_bytes: bytes, mime_type: str = "image/png") -> Optional[str]:
    """Đọc ảnh tài liệu (đề toán, biểu đồ, bảng, bản đồ, code...) bằng Vision LLM.

    Trả về `None` nếu tắt Vision OCR hoặc không có provider Vision nào khả dụng (để fallback Tesseract).
    """
    if not image_bytes or not _vision_ocr_enabled():
        return None

    proc_bytes, proc_mime = _preprocess_image_for_ocr(image_bytes, mime_type)
    if len(proc_bytes) > 6 * 1024 * 1024:
        return None

    image_b64 = base64.b64encode(proc_bytes).decode("ascii")
    for fn in (
        lambda: _call_gemini_vision(image_b64, proc_mime),
        lambda: _call_groq_vision(image_b64, proc_mime),
        lambda: _call_ollama_vision(image_b64),
    ):
        text = fn()
        if text and len(text.strip()) >= 3:
            return text.strip()
    return None
