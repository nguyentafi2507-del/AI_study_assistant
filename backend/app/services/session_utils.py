# app/services/session_utils.py
# Helper dùng chung cho các service gắn theo đoạn chat (conversation).

import json
import re
import uuid
from typing import Any, List

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document, DocumentApprovalStatus, DocumentStatus
from app.models.study_content import Quiz, FlashcardSet, Summary


async def get_ready_document(
    db: AsyncSession, document_id: uuid.UUID, user_id: uuid.UUID, conversation_id: str
) -> Document:
    """Tài liệu phải: đúng người dùng, thuộc đoạn chat hoặc Workspace của đoạn chat, đã APPROVED và READY."""
    from app.services import workspace_service

    ws_id = await workspace_service.validate_conversation_workspace(
        db, user_id, workspace_id=None, conversation_id=conversation_id
    )
    allowed_ids = await workspace_service.resolve_authorized_document_ids(
        db=db,
        user_id=user_id,
        workspace_id=ws_id,
        conversation_id=conversation_id,
        document_scope="workspace",
        only_ready=False,
    )
    if document_id not in set(allowed_ids):
        raise HTTPException(status_code=404, detail="Tài liệu không thuộc không gian / đoạn chat này hoặc chưa được duyệt.")
    doc = (
        await db.execute(
            select(Document).where(
                Document.id == document_id,
                Document.user_id == user_id,
                Document.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=404, detail="Tài liệu không thuộc đoạn chat này.")
    if doc.approval_status != DocumentApprovalStatus.APPROVED.value or doc.status != DocumentStatus.READY.value:
        raise HTTPException(
            status_code=400,
            detail="Tài liệu chưa được duyệt hoặc chưa sẵn sàng, hãy duyệt và chờ đến khi hiện 'Sẵn sàng'.",
        )
    return doc


async def get_ready_documents(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    document_ids: List[uuid.UUID] | None = None,
    workspace_id: uuid.UUID | None = None,
    document_scope: str = "workspace",
) -> List[Document]:
    from app.services import workspace_service

    ws_id = await workspace_service.validate_conversation_workspace(
        db, user_id, workspace_id=workspace_id, conversation_id=conversation_id
    )
    effective_scope = (
        "all_allowed"
        if document_scope == "all_allowed"
        else ("selected" if document_ids else "workspace")
    )
    allowed_ids = await workspace_service.resolve_authorized_document_ids(
        db=db,
        user_id=user_id,
        workspace_id=ws_id,
        conversation_id=conversation_id,
        selected_document_ids=document_ids,
        document_scope=effective_scope,  # type: ignore[arg-type]
        only_ready=True,
    )
    if document_ids:
        wanted = set(document_ids)
        allowed_ids = [doc_id for doc_id in allowed_ids if doc_id in wanted]
    if not allowed_ids:
        raise HTTPException(status_code=400, detail="Không gian / đoạn chat này chưa có tài liệu đã duyệt và sẵn sàng.")
    stmt = select(Document).where(
        Document.user_id == user_id,
        Document.id.in_(allowed_ids),
        Document.deleted_at.is_(None),
        Document.approval_status == DocumentApprovalStatus.APPROVED.value,
        Document.status == DocumentStatus.READY.value,
    )
    docs = list((await db.execute(stmt)).scalars().all())
    if not docs:
        raise HTTPException(status_code=400, detail="Đoạn chat này chưa có tài liệu sẵn sàng.")
    return docs


def source_title(docs: List[Document]) -> str:
    """Tên nguồn để đặt tiêu đề: 1 tài liệu → tên file, nhiều tài liệu → '<n> tài liệu'."""
    return docs[0].title if len(docs) == 1 else f"{len(docs)} tài liệu"


async def delete_study_content_for_conversation(db: AsyncSession, user_id: uuid.UUID, conversation_id: str) -> None:
    """Gọi khi xóa đoạn chat. Nội dung tạo từ cả đoạn chat có document_id = NULL nên
    không tự cascade theo tài liệu, phải xóa tay theo conversation_id."""
    for model in (Quiz, FlashcardSet, Summary):
        rows = (
            await db.execute(
                select(model).where(model.user_id == user_id, model.conversation_id == conversation_id)
            )
        ).scalars().all()
        for row in rows:
            await db.delete(row)  # ORM delete để cascade xuống câu hỏi / thẻ
    await db.flush()


_LATEX_COLLISION_RE = re.compile(
    r'(?<!\\)((?:\\\\)*)\\(frac|forall|theta|text|times|to|tau|tanh|beta|begin|boxed|bar|bf|binom|nabla|neq|ne|nu|norm|not|rho|right|rangle|rightarrow)(?![a-zA-Z])'
)
_LATEX_WITH_ARG_RE = re.compile(
    r'(?<!\\)((?:\\\\)*)\\(frac|theta|text|beta|begin|boxed|nabla|rho|tau|binom)(?=[\{_\^\(])'
)
_MATH_SPAN_RE = re.compile(r"(\$\$[^$]+\$\$|\$[^$\n]+\$)")
_INVALID_JSON_ESCAPE_RE = re.compile(
    r'(?<!\\)((?:\\\\)*)\\(?!["\\/bfnrt]|u[0-9a-fA-F]{4})'
)


def _repair_latex_backslashes_in_json(snippet: str) -> str:
    """Sửa lỗi backslash LaTeX đơn (\\sigma, \\frac, \\theta, \\nabla...) trong JSON do LLM sinh.

    - CHỈ áp dụng sửa lệnh LaTeX trùng escape JSON (\\f, \\t, \\b, \\n, \\r)
      KHI nằm bên trong `$...$` / `$$...$$` HOẶC theo sau trực tiếp bởi `{`, `_`, `^`, `(`.
    - Tuyệt đối giữ nguyên `\\n`, `\\t` thật trong văn xuôi (`"\\nto be continued"`, `"\\ntext"`, `"\\tbeta"`).
    """
    repaired = _MATH_SPAN_RE.sub(
        lambda m: _LATEX_COLLISION_RE.sub(r"\1\\\\\2", m.group(0)),
        snippet,
    )
    repaired = _LATEX_WITH_ARG_RE.sub(r"\1\\\\\2", repaired)
    repaired = _INVALID_JSON_ESCAPE_RE.sub(r"\1\\\\", repaired)
    return repaired


_CTRL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_TRAILING_COMMA_RE = re.compile(r",\s*([}\]])")


def _salvage_json_objects(snippet: str) -> List[Any]:
    """Cứu các object JSON `{...}` hợp lệ khi LLM làm hỏng 1 phần tử trong mảng JSON (vd: thiếu dấu `:` ở 1 câu hỏi)."""
    rescued: List[Any] = []
    n = len(snippet)
    i = 0
    while i < n:
        if snippet[i] != "{":
            i += 1
            continue
        depth = 0
        in_str = False
        escaped = False
        j = i
        while j < n:
            ch = snippet[j]
            if in_str:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        raw_obj = snippet[i : j + 1]
                        for cand in (
                            _TRAILING_COMMA_RE.sub(r"\1", _repair_latex_backslashes_in_json(raw_obj)),
                            _TRAILING_COMMA_RE.sub(r"\1", raw_obj),
                        ):
                            try:
                                parsed = json.loads(cand, strict=False)
                                if isinstance(parsed, dict):
                                    rescued.append(parsed)
                                break
                            except json.JSONDecodeError:
                                continue
                        i = j
                        break
            j += 1
        i += 1
    return rescued


def parse_llm_json(raw: str) -> Any:
    """Lấy JSON từ câu trả lời LLM (bỏ <think>, bỏ ```json fence, an toàn với LaTeX, ký tự điều khiển & tự cứu object hợp lệ)."""
    from app.ai.stream_utils import strip_orphan_think_tags

    cleaned = strip_orphan_think_tags(raw or "")
    text = re.sub(r"```(?:json)?", "", cleaned).strip()
    starts = [i for i in (text.find("["), text.find("{")) if i != -1]
    if not starts:
        raise ValueError("Không tìm thấy JSON trong câu trả lời của AI")
    start = min(starts)
    end = max(text.rfind("]"), text.rfind("}"))
    if end <= start:
        # Nếu mảng JSON bị cắt ngang chưa có `]`, vẫn thử cứu các object đã hoàn chỉnh
        snippet = _CTRL_CHAR_RE.sub(" ", text[start:])
        if snippet.startswith("["):
            salvaged = _salvage_json_objects(snippet)
            if salvaged:
                return salvaged
        raise ValueError("JSON của AI bị cắt giữa chừng")
    snippet = _CTRL_CHAR_RE.sub(" ", text[start : end + 1])
    repaired = _repair_latex_backslashes_in_json(snippet)
    candidates = [
        repaired,
        _TRAILING_COMMA_RE.sub(r"\1", repaired),
        snippet,
        _TRAILING_COMMA_RE.sub(r"\1", snippet),
    ]
    last_err: Exception | None = None
    for cand in candidates:
        try:
            # strict=False cho phép ký tự xuống dòng/tab thật nằm trong chuỗi JSON (explanation nhiều dòng)
            return json.loads(cand, strict=False)
        except json.JSONDecodeError as exc:
            last_err = exc
    # Nếu toàn bộ mảng JSON lỗi do 1 object bị hỏng cú pháp (vd: Expecting ':' delimiter), cứu toàn bộ các object hợp lệ còn lại
    if snippet.lstrip().startswith("["):
        salvaged = _salvage_json_objects(snippet)
        if salvaged:
            return salvaged
    raise last_err or ValueError("Không thể phân tích JSON từ câu trả lời của AI")