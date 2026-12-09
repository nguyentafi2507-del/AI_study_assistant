"""API quản lý danh sách model LLM (A3 — `GET /api/v1/llm/models`)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.ai.model_capabilities import list_models_for_api
from app.core.dependencies import get_current_active_user
from app.models.user import User

router = APIRouter()


@router.get("/models", summary="Danh sách model AI khả dụng (hỗ trợ danh sách động có TTL cache)")
async def get_llm_models(
    refresh: bool = Query(default=False, description="Bỏ qua cache TTL và truy vấn lại nhà cung cấp"),
    current_user: User = Depends(get_current_active_user),
):
    _ = current_user
    return list_models_for_api(force_refresh=refresh)
