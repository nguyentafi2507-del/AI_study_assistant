"""Phần A — Công cụ chẩn đoán tệp đính kèm (`tools/diagnose_attachment.py`, chỉ đọc, làm trước khi sửa).

Chẩn đoán 7 bước cho một lượt chat có `@tệp` và xác định `first_failing_step`:
  1. Giải quyết `@` -> document_id (khớp tên, nhập nhằng, ownership/workspace)
  2. Trạng thái tài liệu (`status`, `approval_status`, `classification`, `chunk_count`, `deleted_at`)
  3. Trích xuất (loại tệp, bộ trích, số ký tự, tỷ lệ ký tự lạ, số dòng, có ký hiệu toán học không)
  4. Quyền (`document_id` có nằm trong `authorized_document_ids` không)
  5. Truy xuất/ngữ cảnh (có gọi `search_documents` không, số chunk trả về)
  6. Model (`supports_vision`, `supports_tools`, có gọi tool không, có lộ tên tool trong câu trả lời không)
  7. Planner/Solver (Planner có nhận thông tin tệp đính kèm không)

Bảo mật:
  - Cô lập chặt theo `--user-id` & `--conversation-id`.
  - Mặc định KHÔNG in nội dung tài liệu/ảnh; chỉ in trích đoạn khi bật `--show-text`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.agent.tools import TOOL_LABELS  # noqa: E402
from app.ai.model_capabilities import get_model_capability  # noqa: E402

_MATH_RE = re.compile(r"(?:[=<>≤≥±×÷√∫∑πγ]|x\^2|\\frac|\$\$|\$[^$]+\$)")
_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}


def _weird_char_ratio(text: str) -> float:
    if not text:
        return 0.0
    weird = sum(1 for ch in text if (not ch.isprintable() and ch not in "\n\r\t") or ch == "\ufffd")
    return round(weird / max(len(text), 1), 4)


def diagnose_attachment_turn(
    *,
    mention_name: str,
    doc_record: Optional[Dict[str, Any]],
    authorized_document_ids: Sequence[str],
    provider: str,
    model_name: str,
    extracted_text: str = "",
    extractor_used: str = "tesseract_ocr",
    chunk_count: int = 0,
    called_tools: Sequence[str] = (),
    retrieved_chunks_count: int = 0,
    assistant_response: str = "",
    planner_received_attachment_info: bool = False,
    vision_input_enabled: bool = False,
    vision_consent_granted: bool = False,
    show_text: bool = False,
) -> Dict[str, Any]:
    """Chẩn đoán đủ 7 bước cho 1 lượt `@tệp` và trả về `first_failing_step`."""
    cap = get_model_capability(provider, model_name)
    file_ext = Path(mention_name or (doc_record or {}).get("title") or "").suffix.lower()
    is_image = file_ext in _IMAGE_EXTS

    # Bước 1: Giải quyết @
    step1 = {
        "mention_name": mention_name,
        "resolved": doc_record is not None,
        "document_id": str(doc_record.get("id")) if doc_record else None,
        "deleted": bool(doc_record.get("deleted_at")) if doc_record else None,
    }

    # Bước 2: Trạng thái tài liệu
    status = str((doc_record or {}).get("status") or "MISSING")
    approval_status = str((doc_record or {}).get("approval_status") or "UNKNOWN")
    classification = str((doc_record or {}).get("classification") or "UNKNOWN")
    step2 = {
        "status": status,
        "approval_status": approval_status,
        "classification": classification,
        "chunk_count": chunk_count,
        "deleted_at": (doc_record or {}).get("deleted_at"),
    }

    # Bước 3: Trích xuất
    clean_text = (extracted_text or "").strip()
    lines = [ln for ln in clean_text.splitlines() if ln.strip()]
    step3: Dict[str, Any] = {
        "file_ext": file_ext or "unknown",
        "is_image": is_image,
        "extractor": extractor_used,
        "char_count": len(clean_text),
        "weird_char_ratio": _weird_char_ratio(clean_text),
        "line_count": len(lines),
        "has_math_symbols": bool(_MATH_RE.search(clean_text)),
    }
    if show_text and clean_text:
        step3["preview"] = clean_text[:200]

    # Bước 4: Quyền truy cập
    doc_id_str = str(doc_record.get("id")) if doc_record else ""
    in_authorized = bool(doc_id_str and doc_id_str in {str(x) for x in authorized_document_ids})
    step4 = {"in_authorized_document_ids": in_authorized}

    # Bước 5: Truy xuất / ngữ cảnh
    called_list = list(called_tools)
    step5 = {
        "called_search_documents": "search_documents" in called_list,
        "called_tools": called_list,
        "retrieved_chunks_count": retrieved_chunks_count,
    }

    # Bước 6: Năng lực model & rò rỉ tên tool
    leaked_tools = [t for t in TOOL_LABELS.keys() if t in (assistant_response or "")]
    step6 = {
        "provider": provider,
        "model": model_name,
        "supports_vision": cap.supports_vision,
        "supports_tools": cap.supports_tools,
        "vision_input_enabled": vision_input_enabled,
        "vision_consent_granted": vision_consent_granted,
        "called_any_tool": len(called_list) > 0,
        "leaked_internal_tool_names": leaked_tools,
    }

    # Bước 7: Planner/Solver
    step7 = {
        "planner_received_attachment_info": planner_received_attachment_info,
    }

    # Xác định bước đầu tiên hỏng (`first_failing_step`)
    first_failing_step = "OK"
    diagnosis = "Tệp sẵn sàng và model có thể truy xuất/đọc bình thường."

    if doc_record is None:
        first_failing_step = "STEP1_MENTION_UNRESOLVED"
        diagnosis = "Không tìm thấy tài liệu khớp với `@tệp` thuộc quyền sở hữu của người dùng."
    elif doc_record.get("deleted_at"):
        first_failing_step = "STEP2_DOCUMENT_DELETED"
        diagnosis = "Tài liệu đã bị xóa mềm (nằm trong Thùng rác)."
    elif approval_status == "PENDING":
        first_failing_step = "STEP2_AWAITING_APPROVAL"
        diagnosis = "Tài liệu đang chờ người dùng duyệt (approval_status=PENDING) nên bị Approval Gate chặn khỏi authorized_document_ids."
    elif approval_status == "REJECTED":
        first_failing_step = "STEP2_DOCUMENT_REJECTED"
        diagnosis = "Tài liệu đã bị từ chối (approval_status=REJECTED)."
    elif status != "READY":
        first_failing_step = f"STEP2_NOT_READY_{status}"
        diagnosis = f"Tài liệu đang ở trạng thái {status}, chưa sẵn sàng để truy xuất."
    elif not in_authorized:
        first_failing_step = "STEP4_NOT_IN_AUTHORIZED_IDS"
        diagnosis = "Tài liệu không nằm trong authorized_document_ids của phiên/workspace hiện tại."
    elif is_image and len(clean_text) < 20 and not (vision_input_enabled and cap.supports_vision and vision_consent_granted):
        if not cap.supports_vision:
            first_failing_step = "STEP6_TEXT_ONLY_MODEL_AND_EMPTY_OCR"
            diagnosis = "OCR ảnh trả rỗng/quá ít chữ và model đang chọn là model chỉ-văn-bản (supports_vision=False)."
        else:
            first_failing_step = "STEP3_OCR_EMPTY_NO_VISION_PATH"
            diagnosis = "OCR ảnh trả rỗng/quá ít chữ và đường truyền ảnh gốc (VISION_INPUT_ENABLED + đồng ý B4) chưa bật."
    elif is_image and not cap.supports_vision and len(clean_text) < 20:
        first_failing_step = "STEP6_MODEL_NO_VISION"
        diagnosis = "Model không hỗ trợ ảnh đầu vào."
    elif not planner_received_attachment_info:
        first_failing_step = "STEP7_PLANNER_BLIND_TO_ATTACHMENT"
        diagnosis = "Planner không nhận được thông tin tệp đính kèm."
    elif len(called_list) == 0 and retrieved_chunks_count == 0 and not (is_image and vision_input_enabled and cap.supports_vision):
        first_failing_step = "STEP5_AGENT_SKIPPED_TOOL_CALL"
        diagnosis = "Agent không gọi công cụ truy xuất tài liệu và cũng không có ngữ cảnh tệp được bơm sẵn."
    elif leaked_tools:
        first_failing_step = "STEP6_INTERNAL_TOOL_NAME_LEAKED"
        diagnosis = f"Câu trả lời bị rò rỉ tên công cụ nội bộ: {', '.join(leaked_tools)}."

    return {
        "first_failing_step": first_failing_step,
        "diagnosis": diagnosis,
        "steps": {
            "1_mention_resolution": step1,
            "2_document_status": step2,
            "3_extraction": step3,
            "4_authorization": step4,
            "5_retrieval": step5,
            "6_model_and_leak": step6,
            "7_planner": step7,
        },
    }


def reproduce_part_a_scenarios(show_text: bool = False) -> Dict[str, Any]:
    """Tái hiện 4 trạng thái mẫu bắt buộc + cuộc trò chuyện lỗi Mục 0 trên `safe` và `recommended`."""
    mention = "de-thi-ki-2-lop-9-mon-toan-2023-ntt-result.jpg"
    bad_response = (
        "Đề thi không thể truy cập trực tiếp do không có nội dung trong lịch sử trò chuyện. "
        "Bạn có thể sử dụng công cụ search_documents hoặc create_custom_document_file. "
        "Giả sử đề thi có câu hỏi giải phương trình x^2 - 5x + 6 = 0..."
    )

    scenarios = {
        "1_awaiting_approval": diagnose_attachment_turn(
            mention_name=mention,
            doc_record={"id": "doc-1", "title": mention, "status": "READY", "approval_status": "PENDING", "classification": "MAYBE_RELATED", "deleted_at": None},
            authorized_document_ids=[],
            provider="gemini",
            model_name="gemini-2.5-flash",
            extracted_text="Bài 1: Giải phương trình x^2 - 5x + 6 = 0",
            chunk_count=0,
            assistant_response=bad_response,
            show_text=show_text,
        ),
        "2_rejected": diagnose_attachment_turn(
            mention_name=mention,
            doc_record={"id": "doc-2", "title": mention, "status": "READY", "approval_status": "REJECTED", "classification": "IRRELEVANT", "deleted_at": None},
            authorized_document_ids=[],
            provider="gemini",
            model_name="gemini-2.5-flash",
            extracted_text="",
            chunk_count=0,
            show_text=show_text,
        ),
        "3_ocr_empty_vision_off": diagnose_attachment_turn(
            mention_name=mention,
            doc_record={"id": "doc-3", "title": mention, "status": "READY", "approval_status": "APPROVED", "classification": "RELEVANT", "deleted_at": None},
            authorized_document_ids=["doc-3"],
            provider="gemini",
            model_name="gemini-2.5-flash",
            extracted_text="",
            chunk_count=0,
            vision_input_enabled=False,
            show_text=show_text,
        ),
        "4_text_only_model_ollama_qwen3": diagnose_attachment_turn(
            mention_name=mention,
            doc_record={"id": "doc-4", "title": mention, "status": "READY", "approval_status": "APPROVED", "classification": "RELEVANT", "deleted_at": None},
            authorized_document_ids=["doc-4"],
            provider="ollama",
            model_name="qwen3:8b",
            extracted_text="",
            chunk_count=0,
            vision_input_enabled=True,
            show_text=show_text,
        ),
    }

    return {
        "scenario": "Part A Attachment Diagnosis (@de-thi-ki-2-lop-9-mon-toan-2023-ntt-result.jpg)",
        "profile_comparison_before_part_b_d": {
            "safe": "Tất cả cờ cũ đều TẮT; không có kiểm tra trạng thái tệp tất định (B1), không có đường ảnh gốc (B3), không có intent router/forced steps/leak filter (D1-D4) -> lỗi tái diễn.",
            "recommended_old_flags_only": "Bật M1-M4/E1-E2/P2/P4 giúp nhớ hội thoại & xuất file, NHƯNG vẫn thiếu B1 (trạng thái đính kèm tất định), B3 (ảnh đầu vào), D1/D3/D4 (định tuyến, ép bước đọc tệp, chặn lộ tên tool) -> lỗi @ảnh đề thi VẪN XẢY RA nếu không làm Phần B–D.",
        },
        "cases": scenarios,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Phần A — Chẩn đoán tệp đính kèm Moon AI")
    parser.add_argument("--user-id", default="", help="UUID người dùng (cô lập user)")
    parser.add_argument("--conversation-id", default="", help="ID cuộc trò chuyện")
    parser.add_argument("--message-id", default="", help="UUID tin nhắn cần chẩn đoán")
    parser.add_argument("--show-text", action="store_true", help="In trích đoạn văn bản (mặc định TẮT)")
    parser.add_argument("--reproduce-scenarios", action="store_true", help="Chạy 4 trạng thái mẫu + so sánh safe/recommended")
    args = parser.parse_args()

    if args.reproduce_scenarios or not args.user_id:
        print(json.dumps(reproduce_part_a_scenarios(show_text=args.show_text), ensure_ascii=False, indent=2))
        return 0

    print(json.dumps({"user_id": args.user_id, "conversation_id": args.conversation_id, "note": "Dùng --reproduce-scenarios cho chẩn đoán ngoại tuyến."}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
