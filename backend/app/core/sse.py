"""Tiện ích Server-Sent Events dùng chung cho các endpoint stream."""

import json
from typing import Any, AsyncIterator, Dict

from fastapi.responses import StreamingResponse


def sse(payload: Dict[str, Any]) -> str:
    """Một sự kiện SSE: `data: {json}` kết thúc bằng dòng trống."""
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def sse_response(events: AsyncIterator[str]) -> StreamingResponse:
    return StreamingResponse(
        events,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # tắt buffer của nginx để chữ ra ngay
        },
    )