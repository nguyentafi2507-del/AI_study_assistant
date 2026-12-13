# app/services/summary_service.py
# Tóm tắt tài liệu, gắn theo đoạn chat.
# Tóm tắt một tài liệu (document_id) hoặc tất cả tài liệu sẵn sàng của đoạn chat (document_id = None).
# Các kiểu (style): brief | detailed | bullet_points | executive | mindmap
#   mindmap: nội dung lưu là mã Mermaid mindmap (bắt đầu bằng dòng "mindmap"), frontend vẽ bằng mermaid.js.

import uuid
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.study_content import Summary
from app.services.ai_service import AIService
from app.services.mindmap_utils import to_mermaid_mindmap
from app.services.session_utils import get_ready_documents

STYLE_GUIDE = {
    "brief": "Tóm tắt ngắn gọn trong 1-2 đoạn.",
    "detailed": "Tóm tắt chi tiết, chia thành các mục có tiêu đề rõ ràng.",
    "bullet_points": "Tóm tắt thành danh sách gạch đầu dòng các ý chính.",
    "executive": (
        "Viết bản TÓM TẮT ĐIỀU HÀNH (Executive Summary) bằng Markdown, tối đa khoảng 200 từ, gồm các mục: "
        "**Bối cảnh / Mục đích**, **Phát hiện chính** (3-5 ý), **Kết luận**, **Việc nên làm tiếp** "
        "(chỉ nêu nếu tài liệu có căn cứ, nếu không thì bỏ mục này)."
    ),
}

SUMMARY_PROMPT = """Bạn là trợ lý học tập. Hãy tóm tắt tài liệu bên dưới bằng tiếng Việt, chỉ dựa trên nội dung tài liệu, không bịa.
{style_guide}

=== NỘI DUNG TÀI LIỆU ===
{context}
=== HẾT TÀI LIỆU ===

Bản tóm tắt:"""

# Cho LLM viết dàn ý thụt lề đơn giản; mindmap_utils dựng thành cú pháp Mermaid hợp lệ.
MINDMAP_PROMPT = """Bạn là trợ lý học tập. Hãy lập SƠ ĐỒ TƯ DUY rõ ràng, mạch lạc, dễ hiểu bằng tiếng Việt, chỉ dựa trên nội dung tài liệu bên dưới, không bịa.

Định dạng trả về (chỉ dàn ý thụt lề, không markdown, không giải thích, không đánh số, không gạch đầu dòng):
- Dòng đầu tiên: TÊN CHỦ ĐỀ / BÀI BÁO CỤ THỂ của tài liệu (TUYỆT ĐỐI KHÔNG viết chung chung kiểu "Sơ đồ tư duy" hay "Tóm tắt").
- Các dòng sau: thụt lề 2 dấu cách cho mỗi cấp con. Tối đa 2 cấp con (Gốc → Nhánh chính → Ý con) để sơ đồ thoáng và dễ đọc.
- Chia thành 4 đến 6 nhánh chính có mạch logic rõ ràng (ví dụ: Vấn đề & Mục tiêu → Ý tưởng cốt lõi → Quy trình thực hiện → Thực nghiệm & Kết quả → Ưu điểm & Hạn chế).
- Mỗi nhánh có 2 đến 4 ý con cụ thể, có nghĩa trọn vẹn (tối đa 8 từ, không dùng dấu ngoặc).

Ví dụ:
Self-Refine Cải thiện đầu ra LLM
  Mục tiêu & Ý tưởng cốt lõi
    Tự phản hồi rồi tự sửa đầu ra
    Không cần huấn luyện lại mô hình
  Quy trình 3 bước lặp lại
    Sinh câu trả lời ban đầu
    Tự tạo phản hồi chỉ ra lỗi
    Tinh chỉnh theo phản hồi tới khi đạt
  Thực nghiệm & Kết quả
    Cải thiện tốt trên 7 tác vụ
    Vượt trội so với sinh một lần
  Hạn chế & Lưu ý
    Phụ thuộc năng lực tự đánh giá
    Tốn thêm chi phí gọi mô hình

=== NỘI DUNG TÀI LIỆU ===
{context}
=== HẾT TÀI LIỆU ===

Dàn ý:"""


async def generate_summary(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    document_id: Optional[uuid.UUID],
    style: str,
    workspace_id: Optional[uuid.UUID] = None,
    document_scope: str = "workspace",
) -> Summary:
    docs = await get_ready_documents(
        db,
        user_id,
        conversation_id,
        [document_id] if document_id else None,
        workspace_id=workspace_id,
        document_scope=document_scope,
    )

    ai = AIService()
    is_mindmap = style == "mindmap"
    # Nhiều tài liệu: gắn tên tài liệu để bản tóm tắt phân biệt được nguồn
    chunks = await ai.retrieve_across_documents(
        docs,
        "cấu trúc, các chủ đề chính và mối quan hệ giữa các khái niệm"
        if is_mindmap
        else "nội dung chính và kết luận của tài liệu",
        total_k=16 if is_mindmap else 14,
        label=len(docs) > 1,
    )
    if not chunks:
        raise HTTPException(status_code=404, detail="Không tìm thấy nội dung trong tài liệu.")

    from app.ai.stream_utils import strip_orphan_think_tags

    if is_mindmap:
        raw = strip_orphan_think_tags(await ai.generate_with_context(MINDMAP_PROMPT, chunks))
        try:
            content = to_mermaid_mindmap(raw)
        except ValueError as e:
            raise HTTPException(status_code=502, detail=f"AI không tạo được sơ đồ hợp lệ, hãy thử lại. ({e})")
    else:
        content = strip_orphan_think_tags(
            await ai.generate_with_context(SUMMARY_PROMPT, chunks, style_guide=STYLE_GUIDE[style])
        ).strip()
        if not content:
            raise HTTPException(status_code=502, detail="AI không viết được bản tóm tắt, hãy thử lại.")

    from app.services import workspace_service

    ws_id = await workspace_service.validate_conversation_workspace(
        db, user_id, workspace_id=workspace_id, conversation_id=conversation_id
    )
    summary = Summary(
        user_id=user_id,
        conversation_id=conversation_id,
        workspace_id=ws_id,
        document_id=docs[0].id if document_id else None,
        style=style,
        content=content,
    )
    db.add(summary)
    await db.commit()
    await db.refresh(summary)
    return summary


async def list_summaries(db: AsyncSession, user_id: uuid.UUID, conversation_id: str) -> List[Summary]:
    result = await db.execute(
        select(Summary)
        .where(Summary.user_id == user_id, Summary.conversation_id == conversation_id)
        .order_by(Summary.created_at.desc())
    )
    return list(result.scalars().all())


async def get_summary(
    db: AsyncSession, summary_id: uuid.UUID, user_id: uuid.UUID, conversation_id: str
) -> Summary:
    summary = (
        await db.execute(
            select(Summary).where(
                Summary.id == summary_id,
                Summary.user_id == user_id,
                Summary.conversation_id == conversation_id,
            )
        )
    ).scalar_one_or_none()
    if summary is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản tóm tắt trong đoạn chat này.")
    return summary