# app/api/v1/study.py
#   POST /study/chat                 (trả lời một lần, kèm nguồn)
#   POST /study/chat/stream          (SSE: nguồn → từng đoạn chữ → done)
#   POST /study/quiz                 GET /study/quizzes?conversation_id=      GET /study/quiz/{id}?conversation_id=
#   POST /study/flashcards           GET /study/flashcard-sets?conversation_id=   GET /study/flashcard-sets/{id}?conversation_id=
#   POST /study/flashcards/review
#   POST /study/summary              GET /study/summaries?conversation_id=
# Quiz / flashcard / summary đều gắn với một đoạn chat (conversation_id).

import json
import uuid
import asyncio
import logging
from typing import Any, Dict, List, Literal, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.agent import AgentContext, build_agent_context, run_study_agent, stream_study_agent
from app.ai.grounding_check import safe_check_grounding
from app.ai.prompt_stats import safe_inspect_prompt_stats
from app.config import settings
from app.core.database import get_db
from app.dependencies import get_current_active_user
from app.models.user import User
from app.models.document import Document, DocumentStatus
from app.schemas.study import (
    FlashcardGenerateRequest,
    FlashcardInput,
    FlashcardManualCreateRequest,
    FlashcardReviewRequest,
    FlashcardSchema,
    FlashcardSetSchema,
    FlashcardsFromMistakesRequest,
    FlashcardUpdateRequest,
    QuizGenerateRequest,
    QuizManualCreateRequest,
    QuizSchema,
    SummaryGenerateRequest,
    SummarySchema,
)
from app.services import flashcard_service, quiz_service, summary_service
from app.services.ai_service import AIService

logger = logging.getLogger("app.api.study")
router = APIRouter()

ConversationQuery = Query(..., min_length=1, max_length=64, description="ID đoạn chat")

CHAT_PROMPT = """Bạn là trợ lý học tập. Hãy trả lời câu hỏi của người học bằng tiếng Việt,
chỉ dựa trên nội dung tài liệu bên dưới. Nếu tài liệu không chứa thông tin để trả lời,
hãy nói rõ là tài liệu không đề cập, đừng bịa.
{focus}
=== NỘI DUNG TÀI LIỆU ===
{context}
=== HẾT TÀI LIỆU ===

Câu hỏi: {question}

Trả lời:"""

MAX_SOURCES = 5
SNIPPET_LEN = 240


class HistoryMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=12000)
    conversation_id: str = Field(..., min_length=1, max_length=64)
    # Kiến trúc Workspace-centric: không gian học tập & phạm vi truy xuất tài liệu
    workspace_id: Optional[uuid.UUID] = None
    session_id: Optional[str] = Field(None, max_length=64)
    document_scope: Literal["selected", "workspace", "all_allowed"] = "workspace"
    allow_external: bool = False
    # Tài liệu được gắn thẻ bằng @ hoặc chọn cụ thể. Rỗng = dùng theo document_scope
    mentioned_document_ids: List[uuid.UUID] = []
    # Lịch sử các lượt chat gần đây để LangGraph Agent giữ ngữ cảnh hội thoại
    history: List[HistoryMessage] = []
    # True = dùng LangGraph AI Agent (gọi tools tự động); False = RAG truyền thống 1 bước
    use_agent: bool = True
    # Human-in-the-loop: True = dừng hỏi người dùng duyệt trước khi chạy tool tạo/ghi dữ liệu
    require_approval: bool = False
    # Đa ngôn ngữ: vi | en | ja | ko | zh (None = lấy theo UserMemory)
    language: Optional[str] = None
    # AI Tutor Mode: default | socratic | eli5 | exam_coach | strict_critic
    tutor_mode: str = "default"
    # Tùy chọn chọn model AI theo lượt (None = dùng mặc định trong .env)
    llm_provider: Optional[str] = Field(None, max_length=32)
    llm_model: Optional[str] = Field(None, max_length=128)
    # B2/B4/F2: Dùng tạm 1 lượt (tường minh), đồng ý gửi ảnh đám mây, khóa chống lặp idempotency
    use_once_document_ids: List[uuid.UUID] = []
    confirm_vision_consent: bool = False
    client_message_id: Optional[str] = Field(None, max_length=64)


class SourceOut(BaseModel):
    document_id: str
    title: str
    page: Optional[int] = None  # None với tài liệu xử lý trước khi có tính năng trích dẫn trang
    snippet: str
    score: float


class AgentArtifactOut(BaseModel):
    type: str  # quiz | flashcards | learning_path
    id: str
    title: str
    subtitle: Optional[str] = None
    url: str


class AgentToolStepOut(BaseModel):
    tool: str
    label: str
    status: str = "done"


class ChatResponse(BaseModel):
    response: str
    sources: List[SourceOut] = []
    artifacts: List[AgentArtifactOut] = []
    tool_steps: List[AgentToolStepOut] = []


# ───────────────────────── Chat RAG ─────────────────────────
def _context_chunks(items: List[Dict[str, Any]]) -> List[str]:
    """Gom các đoạn thành context, mỗi đoạn gắn tên tài liệu (và trang nếu có)."""
    ordered = sorted(items, key=lambda i: (i["title"], i["document_id"], i["chunk_index"]))
    out: List[str] = []
    for it in ordered:
        where = f"{it['title']}, trang {it['page']}" if it.get("page") else it["title"]
        out.append(f"[Tài liệu: {where}]\n{it['content']}")
    return out


def _build_sources(items: List[Dict[str, Any]]) -> List[SourceOut]:
    """Nguồn hiển thị cho người dùng: gộp theo (tài liệu, trang), giữ đoạn có điểm cao nhất."""
    best: Dict[Tuple[str, Optional[int]], Dict[str, Any]] = {}
    for it in items:
        key = (it["document_id"], it.get("page"))
        if key not in best or it["score"] > best[key]["score"]:
            best[key] = it
    top = sorted(best.values(), key=lambda i: i["score"], reverse=True)[:MAX_SOURCES]
    sources: List[SourceOut] = []
    for it in top:
        text = " ".join(it["content"].split())
        if len(text) > SNIPPET_LEN:
            text = text[:SNIPPET_LEN].rstrip() + "…"
        sources.append(
            SourceOut(
                document_id=it["document_id"],
                title=it["title"],
                page=it.get("page"),
                snippet=text,
                score=round(float(it["score"]), 4),
            )
        )
    return sources


async def _prepare_chat(
    data: ChatRequest, db: AsyncSession, user: User
) -> Tuple[AIService, List[str], str, List[SourceOut]]:
    """Chọn tài liệu hợp lệ (đã APPROVED & READY theo AgentContext), truy xuất đoạn liên quan."""
    ctx = await build_agent_context(
        db=db,
        user_id=user.id,
        conversation_id=data.conversation_id,
        workspace_id=data.workspace_id,
        session_id=data.session_id,
        selected_document_ids=data.mentioned_document_ids,
        document_scope=data.document_scope,
        allow_external=data.allow_external,
    )
    mentioned = bool(data.mentioned_document_ids)
    docs: List[Document] = []
    if ctx.authorized_document_ids:
        stmt = select(Document).where(
            Document.user_id == user.id,
            Document.id.in_(ctx.authorized_document_ids),
            Document.status == DocumentStatus.READY.value,
            Document.deleted_at.is_(None),
        )
        docs = list((await db.execute(stmt)).scalars().all())
    if not docs:
        raise HTTPException(
            status_code=400,
            detail=(
                "Tài liệu được gắn thẻ không thuộc đoạn chat này hoặc chưa sẵn sàng."
                if mentioned
                else "Phiên này chưa có tài liệu sẵn sàng. Hãy upload PDF và chờ đến khi hiện 'Sẵn sàng'."
            ),
        )

    focus = (
        "Người học muốn tập trung vào các tài liệu: " + ", ".join(d.title for d in docs) + ".\n"
        if mentioned
        else ""
    )
    from app.ai.retrieval import reorder_lost_in_the_middle
    from app.config import settings

    total_k = settings.RAG_CONTEXT_TOP_K if settings.RAG_CONTEXT_TOP_K != 8 else (8 if mentioned else 10)

    try:
        ai = AIService()
        items = await ai.retrieve_with_sources(docs, data.message, total_k=total_k)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Lỗi truy xuất tài liệu")
        raise HTTPException(status_code=502, detail=f"Lỗi khi truy xuất tài liệu: {str(e)[:200]}")

    if not items:
        raise HTTPException(status_code=404, detail="Không tìm thấy nội dung liên quan trong tài liệu.")

    # Giữ nguyên thứ tự xếp hạng gốc cho SourceOut; chỉ sắp xếp lại ngữ cảnh gửi LLM khi bật RAG_CONTEXT_REORDER
    prompt_items = reorder_lost_in_the_middle(items) if settings.RAG_CONTEXT_REORDER else items
    return ai, _context_chunks(prompt_items), focus, _build_sources(items)


async def _build_agent_focus_note(
    db: AsyncSession, user: User, data: ChatRequest, authorized_ids: Optional[List[uuid.UUID]] = None
) -> str:
    """Nếu người dùng @mention tài liệu, cung cấp tên + ID tài liệu hợp lệ để Agent ưu tiên."""
    if not data.mentioned_document_ids:
        return ""
    allowed_ids = (
        [doc_id for doc_id in data.mentioned_document_ids if doc_id in set(authorized_ids)]
        if authorized_ids is not None
        else data.mentioned_document_ids
    )
    if not allowed_ids:
        return ""
    stmt = select(Document).where(
        Document.user_id == user.id,
        Document.id.in_(allowed_ids),
        Document.deleted_at.is_(None),
    )
    docs = list((await db.execute(stmt)).scalars().all())
    if not docs:
        return ""
    listed = ", ".join(f"{d.title} (id: {d.id})" for d in docs)
    return f"[Người học đang chọn tập trung vào tài liệu: {listed}]"


class VisionConsentRequest(BaseModel):
    provider: str = Field(..., min_length=2, max_length=32)
    scope: Literal["once", "workspace"] = "once"
    workspace_id: Optional[uuid.UUID] = None


class ScopeFeedbackRequest(BaseModel):
    workspace_id: Optional[uuid.UUID] = None
    conversation_id: Optional[str] = Field(None, max_length=64)
    scope_mode: str = Field("study", max_length=16)
    reason_code: Optional[str] = Field(None, max_length=120)


@router.post("/vision-consent", summary="Ghi nhận đồng ý gửi ảnh lên nhà cung cấp đám mây (B4)")
async def create_vision_consent(
    req: VisionConsentRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from app.services.attachment_service import grant_vision_consent

    row = await grant_vision_consent(
        db,
        user_id=current_user.id,
        provider=req.provider,
        scope=req.scope,
        workspace_id=req.workspace_id,
    )
    return {"id": str(row.id), "provider": row.provider, "scope": row.scope}


@router.delete("/vision-consent", summary="Thu hồi đồng ý gửi ảnh đám mây (B4)")
async def delete_vision_consent(
    provider: Optional[str] = None,
    workspace_id: Optional[uuid.UUID] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from app.services.attachment_service import revoke_vision_consent

    revoked = await revoke_vision_consent(
        db, user_id=current_user.id, provider=provider, workspace_id=workspace_id
    )
    return {"revoked_count": revoked}


@router.post("/scope-feedback", summary="Báo 'Câu này thuộc chủ đề' khi Scope Guard từ chối nhầm (E.6)")
async def submit_scope_feedback(
    req: ScopeFeedbackRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from app.services.scope_guard import record_scope_feedback

    row = await record_scope_feedback(
        db,
        user_id=current_user.id,
        scope_mode=req.scope_mode,
        reason_code=req.reason_code,
        workspace_id=req.workspace_id,
        conversation_id=req.conversation_id,
    )
    return {"id": str(row.id), "status": "recorded"}


@router.get("/models", summary="Danh sách các model AI hỗ trợ & trạng thái cấu hình API key")
async def get_available_models(
    current_user: User = Depends(get_current_active_user),
):
    from app.ai.model_capabilities import list_models_for_api

    _ = current_user
    return list_models_for_api()


@router.post("/chat", response_model=ChatResponse, summary="Chat với AI Study Agent (LangGraph) hoặc RAG")
async def chat(
    data: ChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    if data.use_agent:
        ctx = await build_agent_context(
            db=db,
            user_id=current_user.id,
            conversation_id=data.conversation_id,
            workspace_id=data.workspace_id,
            session_id=data.session_id,
            selected_document_ids=data.mentioned_document_ids,
            document_scope=data.document_scope,
            allow_external=data.allow_external,
        )
        focus_note = await _build_agent_focus_note(db, current_user, data, ctx.authorized_document_ids)
        history = [m.model_dump() for m in data.history]
        from app.ai.key_pool import (
            AllKeysRateLimitedError,
            acquire_api_key,
            default_model_for_provider,
            extract_retry_after_seconds,
            get_provider_keys,
            is_rate_limit_error,
            mark_key_rate_limited,
        )
        from app.config import settings

        from app.ai.model_capabilities import (
            ModelUnavailableError,
            build_model_unavailable_error,
            is_model_unavailable_error,
            resolve_fallback_model,
        )

        provider_name = (data.llm_provider or settings.LLM_PROVIDER or "ollama").lower().strip()
        model_name = (data.llm_model or "").strip() or default_model_for_provider(provider_name)
        max_attempts = max(1, len(get_provider_keys(provider_name))) if provider_name != "ollama" else 1
        fallback_used = False
        fallback_notice = ""

        attempt = 0
        while attempt < max_attempts:
            used_key = None
            try:
                if provider_name != "ollama":
                    used_key = acquire_api_key(provider_name, model=model_name)
                out = await run_study_agent(
                    ctx,
                    data.message,
                    history=history,
                    focus_note=focus_note,
                    provider_name=provider_name,
                    model_name=model_name,
                    api_key=used_key,
                    require_approval=data.require_approval,
                    language=data.language,
                    tutor_mode=data.tutor_mode,
                )
                return ChatResponse(
                    response=f"{fallback_notice}{out['response']}",
                    sources=_build_sources(out["raw_sources"]),
                    artifacts=[AgentArtifactOut(**a) for a in out["artifacts"]],
                    tool_steps=[AgentToolStepOut(**t) for t in out["tool_steps"]],
                )
            except AllKeysRateLimitedError as rl_exc:
                raise HTTPException(status_code=429, detail=rl_exc.message)
            except Exception as e:
                if is_model_unavailable_error(e):
                    unavail = e if isinstance(e, ModelUnavailableError) else build_model_unavailable_error(provider_name, model_name, e)
                    logger.warning("Model unavailable (%s:%s): %s", provider_name, model_name, unavail.technical_detail)
                    if not fallback_used:
                        fb = resolve_fallback_model(provider_name, model_name)
                        if fb:
                            old_model = model_name
                            model_name = fb
                            fallback_used = True
                            fallback_notice = f"ℹ️ *Mô hình `{old_model}` không khả dụng, đã tự động chuyển sang `{fb}`.*\n\n"
                            continue
                    raise HTTPException(status_code=400, detail=unavail.user_message)
                if provider_name != "ollama" and used_key and is_rate_limit_error(e):
                    wait_s = extract_retry_after_seconds(e)
                    mark_key_rate_limited(provider_name, used_key, cooldown_seconds=wait_s, model=model_name)
                    if attempt + 1 < max_attempts:
                        logger.warning("Key #%d của %s:%s chạm limit, tự chuyển sang key kế tiếp.", attempt + 1, provider_name, model_name)
                        attempt += 1
                        continue
                    try:
                        acquire_api_key(provider_name, model=model_name)
                    except AllKeysRateLimitedError as rl_exc:
                        raise HTTPException(status_code=429, detail=rl_exc.message)
                logger.exception("Lỗi chạy LangGraph Study Agent")
                raise HTTPException(status_code=502, detail=f"Lỗi khi gọi AI Agent: {str(e)[:200]}")

    ai, chunks, focus, sources = await _prepare_chat(data, db, current_user)
    try:
        answer = await ai.generate_with_context(CHAT_PROMPT, chunks, question=data.message, focus=focus)
        return ChatResponse(response=answer, sources=sources)
    except Exception as e:
        logger.exception("Lỗi chat RAG")
        raise HTTPException(status_code=502, detail=f"Lỗi khi gọi AI: {str(e)[:200]}")


def _sse(payload: Dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _refund_quota(current_user: User) -> None:
    from app.core.daily_quota import daily_chat_quota

    daily_chat_quota.refund(current_user.id)


async def _agent_event_stream(data: ChatRequest, db: AsyncSession, current_user: User):
    try:
        ctx = await build_agent_context(
            db=db,
            user_id=current_user.id,
            conversation_id=data.conversation_id,
            workspace_id=data.workspace_id,
            session_id=data.session_id,
            selected_document_ids=data.mentioned_document_ids,
            document_scope=data.document_scope,
            allow_external=data.allow_external,
        )
    except HTTPException as exc:
        _refund_quota(current_user)
        yield _sse({"type": "error", "detail": str(exc.detail)})
        return
    focus_note = await _build_agent_focus_note(db, current_user, data, ctx.authorized_document_ids)
    history = [m.model_dump() for m in data.history]

    from app.ai.key_pool import (
        AllKeysRateLimitedError,
        acquire_api_key,
        default_model_for_provider,
        extract_retry_after_seconds,
        get_provider_keys,
        is_rate_limit_error,
        mark_key_rate_limited,
    )
    from app.config import settings

    from app.services.attachment_service import (
        build_attachment_context_block,
        build_deterministic_unusable_attachment_reply,
        inspect_mentioned_attachments,
    )
    from app.services.scope_guard import evaluate_scope_guard

    if (settings.SCOPE_GUARD_MODE or "off").lower().strip() != "off":
        scope_dec = await evaluate_scope_guard(
            data.message,
            mode=settings.SCOPE_GUARD_MODE,
            has_attachments=bool(data.mentioned_document_ids),
            has_history=bool(data.history),
        )
        if not scope_dec.in_scope and scope_dec.refusal_message:
            _refund_quota(current_user)  # Scope Guard chặn trước LLM → không tốn hạn mức
            yield _sse({"type": "token", "text": scope_dec.refusal_message})
            yield _sse({"type": "done"})
            return

    provider_name = (data.llm_provider or settings.LLM_PROVIDER or "ollama").lower().strip()
    model_name = (data.llm_model or "").strip() or default_model_for_provider(provider_name)
    attachment_ctx_block = ""
    if data.mentioned_document_ids:
        att_statuses = await inspect_mentioned_attachments(
            db,
            user_id=current_user.id,
            mentioned_document_ids=data.mentioned_document_ids,
            authorized_document_ids=ctx.authorized_document_ids,
            provider=provider_name,
            model_name=model_name,
            workspace_id=ctx.workspace_id,
            use_once_document_ids=data.use_once_document_ids,
            explicit_vision_consent=data.confirm_vision_consent,
        )
        unusable_reply = build_deterministic_unusable_attachment_reply(att_statuses)
        if unusable_reply:
            _refund_quota(current_user)
            yield _sse({"type": "token", "text": unusable_reply})
            yield _sse({"type": "done"})
            return
        attachment_ctx_block = build_attachment_context_block(att_statuses)

    max_attempts = max(1, len(get_provider_keys(provider_name))) if provider_name != "ollama" else 1

    for attempt in range(max_attempts):
        used_key = None
        streamed_any = False
        collected_tokens: List[str] = []
        try:
            if provider_name != "ollama":
                used_key = acquire_api_key(provider_name, model=model_name)
            async for evt in stream_study_agent(
                ctx,
                data.message,
                history=history,
                focus_note=focus_note,
                provider_name=provider_name,
                model_name=model_name,
                api_key=used_key,
                require_approval=data.require_approval,
                language=data.language,
                tutor_mode=data.tutor_mode,
                attachment_context_block=attachment_ctx_block,
            ):
                kind = evt.get("type")
                if kind == "token":
                    streamed_any = True
                    if settings.SELF_RAG_GROUNDING_CHECK:
                        collected_tokens.append(str(evt.get("text") or ""))
                if kind == "sources_raw":
                    raw_items = evt["items"]
                    if settings.SOURCES_FILTER_ENABLED:
                        from app.ai.grounding_check import filter_relevant_sources

                        raw_items = filter_relevant_sources(
                            raw_items,
                            data.message,
                            "".join(collected_tokens),
                            min_score=settings.SOURCES_MIN_SCORE,
                            min_token_overlap=settings.SOURCES_MIN_TOKEN_OVERLAP,
                        )
                    sources = _build_sources(raw_items)
                    if sources or not settings.SOURCES_FILTER_ENABLED:
                        yield _sse({"type": "sources", "sources": [s.model_dump() for s in sources]})
                else:
                    yield _sse(evt)
            if (settings.RAG_LOG_PROMPT_STATS or settings.RAG_WARN_PROMPT_TRUNCATION) and ctx.collected_sources:
                combined_ctx = "\n\n".join(str(it.get("content") or "") for it in ctx.collected_sources)
                pstats = safe_inspect_prompt_stats(
                    prompt_text=f"{data.message}\n{combined_ctx}",
                    chunk_count=len(ctx.collected_sources),
                    provider_name=provider_name,
                )
                if pstats and pstats.get("truncated") and settings.RAG_WARN_PROMPT_TRUNCATION:
                    yield _sse(
                        {
                            "type": "prompt_truncation_warning",
                            "prompt_tokens": pstats["prompt_tokens"],
                            "effective_num_ctx": pstats["effective_num_ctx"],
                            "message": "Ngữ cảnh tài liệu vượt quá giới hạn num_ctx hiện tại và có thể bị cắt bớt.",
                        }
                    )
            if settings.SELF_RAG_GROUNDING_CHECK and not data.allow_external and ctx.collected_sources:
                chunk_texts = [str(it.get("content") or "") for it in ctx.collected_sources if it.get("content")]
                note = safe_check_grounding(
                    query=data.message,
                    answer="".join(collected_tokens),
                    chunks=chunk_texts,
                    allow_external=data.allow_external,
                )
                if note and note.get("has_unsupported_claims"):
                    yield _sse(
                        {
                            "type": "grounding_note",
                            "message": note["message"],
                            "unsupported_claims": note["unsupported_claims"],
                            "support_score": note["support_score"],
                        }
                    )
            yield _sse({"type": "done"})
            return
        except asyncio.CancelledError:
            raise
        except AllKeysRateLimitedError as rl_exc:
            yield _sse({"type": "error", "detail": rl_exc.message, "retry_after_seconds": rl_exc.wait_seconds})
            return
        except Exception as e:
            from app.ai.model_capabilities import (
                ModelUnavailableError,
                build_model_unavailable_error,
                is_model_unavailable_error,
            )

            if is_model_unavailable_error(e):
                unavail = e if isinstance(e, ModelUnavailableError) else build_model_unavailable_error(provider_name, model_name, e)
                logger.warning("Stream: Model unavailable (%s:%s): %s", provider_name, model_name, unavail.technical_detail)
                yield _sse({"type": "error", "detail": unavail.user_message, "code": "MODEL_UNAVAILABLE"})
                return
            if provider_name != "ollama" and used_key and not streamed_any and is_rate_limit_error(e):
                wait_s = extract_retry_after_seconds(e)
                mark_key_rate_limited(provider_name, used_key, cooldown_seconds=wait_s, model=model_name)
                if attempt + 1 < max_attempts:
                    logger.warning("Stream: Key #%d của %s:%s chạm limit, tự chuyển key kế tiếp.", attempt + 1, provider_name, model_name)
                    continue
                try:
                    acquire_api_key(provider_name, model=model_name)
                except AllKeysRateLimitedError as rl_exc:
                    yield _sse({"type": "error", "detail": rl_exc.message, "retry_after_seconds": rl_exc.wait_seconds})
                    return
            logger.exception("Lỗi stream LangGraph Study Agent")
            yield _sse({"type": "error", "detail": f"Lỗi khi gọi AI Agent: {str(e)[:200]}"})
            return


@router.post("/chat/stream", summary="Chat dạng stream (LangGraph AI Agent / RAG SSE)")
@router.post("/agent/stream", summary="LangGraph AI Study Agent dạng stream (SSE)")
async def chat_stream(
    data: ChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Các sự kiện SSE (`data: {json}`):
      {"type": "tool_start", "tool": "...", "label": "..."}  Agent bắt đầu gọi công cụ
      {"type": "tool_end",   "tool": "...", "label": "..."}  Agent gọi công cụ xong
      {"type": "sources",    "sources": [...]}               Nguồn trích dẫn PDF
      {"type": "artifacts",  "artifacts": [...]}             Quiz / Flashcard / Roadmap vừa tạo
      {"type": "token",      "text": "..."}                  Từng đoạn chữ câu trả lời
      {"type": "done"}                                       Kết thúc bình thường
      {"type": "error",      "detail": "..."}                Lỗi giữa chừng"""
    headers = {
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",  # tắt buffer của nginx để chữ ra ngay
    }

    from app.core.daily_quota import QUOTA_EXCEEDED_MESSAGE, daily_chat_quota

    async def _reserve_quota() -> None:
        """S2: kiểm-và-tăng hạn mức chat/ngày; vượt → 429 + Retry-After."""
        if daily_chat_quota.limit() <= 0:
            return
        db_used = await daily_chat_quota.db_count(db, current_user.id)
        ok, retry = daily_chat_quota.reserve(current_user.id, db_used)
        if not ok:
            raise HTTPException(
                status_code=429,
                detail=QUOTA_EXCEEDED_MESSAGE.format(limit=daily_chat_quota.limit()),
                headers={"Retry-After": str(retry)},
            )

    if data.use_agent:
        if settings.LOAD_CONTROLS_ENABLED:
            from app.core.load_resilience import LoadControlRejectedError, idempotency_guard, stream_guard

            if not idempotency_guard.check_and_register(str(current_user.id), data.client_message_id):
                raise HTTPException(
                    status_code=409,
                    detail="Tin nhắn này đã được tiếp nhận và đang xử lý (tránh gửi lặp).",
                )
            try:
                stream_guard.acquire(str(current_user.id))
            except LoadControlRejectedError as rej:
                raise HTTPException(
                    status_code=rej.status_code,
                    detail=rej.message,
                    headers={"Retry-After": str(rej.retry_after)},
                )
            try:
                await _reserve_quota()
            except HTTPException:
                stream_guard.release(str(current_user.id))
                raise

            async def _guarded_stream():
                try:
                    async for chunk in _agent_event_stream(data, db, current_user):
                        yield chunk
                finally:
                    stream_guard.release(str(current_user.id))

            return StreamingResponse(_guarded_stream(), media_type="text/event-stream", headers=headers)

        await _reserve_quota()
        return StreamingResponse(
            _agent_event_stream(data, db, current_user),
            media_type="text/event-stream",
            headers=headers,
        )

    await _reserve_quota()
    ai, chunks, focus, sources = await _prepare_chat(data, db, current_user)

    async def rag_event_stream():
        yield _sse({"type": "sources", "sources": [s.model_dump() for s in sources]})
        if settings.RAG_LOG_PROMPT_STATS or settings.RAG_WARN_PROMPT_TRUNCATION:
            pstats = safe_inspect_prompt_stats(
                prompt_text=CHAT_PROMPT.format(
                    focus=focus,
                    context="\n\n---\n\n".join(chunks),
                    question=data.message,
                ),
                chunk_count=len(chunks),
            )
            if pstats and pstats.get("truncated") and settings.RAG_WARN_PROMPT_TRUNCATION:
                yield _sse(
                    {
                        "type": "prompt_truncation_warning",
                        "prompt_tokens": pstats["prompt_tokens"],
                        "effective_num_ctx": pstats["effective_num_ctx"],
                        "message": "Ngữ cảnh tài liệu vượt quá giới hạn num_ctx hiện tại và có thể bị cắt bớt.",
                    }
                )
        collected_tokens: List[str] = []
        try:
            async for piece in ai.stream_with_context(CHAT_PROMPT, chunks, question=data.message, focus=focus):
                if settings.SELF_RAG_GROUNDING_CHECK:
                    collected_tokens.append(piece)
                yield _sse({"type": "token", "text": piece})
            if settings.SELF_RAG_GROUNDING_CHECK and not data.allow_external and chunks:
                note = safe_check_grounding(
                    query=data.message,
                    answer="".join(collected_tokens),
                    chunks=chunks,
                    allow_external=data.allow_external,
                )
                if note and note.get("has_unsupported_claims"):
                    yield _sse(
                        {
                            "type": "grounding_note",
                            "message": note["message"],
                            "unsupported_claims": note["unsupported_claims"],
                            "support_score": note["support_score"],
                        }
                    )
            yield _sse({"type": "done"})
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.exception("Lỗi stream chat RAG")
            yield _sse({"type": "error", "detail": f"Lỗi khi gọi AI: {str(e)[:200]}"})

    return StreamingResponse(rag_event_stream(), media_type="text/event-stream", headers=headers)


# ───────────────────────── Quiz ─────────────────────────
@router.post("/quiz", response_model=QuizSchema, summary="Tạo quiz từ tài liệu của đoạn chat")
async def create_quiz(
    data: QuizGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    try:
        return await quiz_service.generate_quiz(
            db,
            current_user.id,
            data.conversation_id,
            data.document_id,
            data.num_questions,
            data.difficulty,
            workspace_id=data.workspace_id,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Lỗi tạo quiz")
        raise HTTPException(status_code=502, detail=f"Lỗi khi gọi AI: {str(e)[:200]}")


@router.get("/quizzes", response_model=List[QuizSchema], summary="Danh sách quiz của đoạn chat hoặc không gian học tập")
async def list_quizzes(
    conversation_id: str = ConversationQuery,
    workspace_id: Optional[uuid.UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await quiz_service.list_quizzes(db, current_user.id, conversation_id, workspace_id=workspace_id)


@router.get("/quiz/{quiz_id}", response_model=QuizSchema, summary="Chi tiết quiz")
async def get_quiz(
    quiz_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await quiz_service.get_quiz(db, quiz_id, current_user.id, conversation_id)


# ───────────────────────── Flashcard ─────────────────────────
@router.post("/flashcards", response_model=FlashcardSetSchema, summary="Tạo bộ flashcard từ tài liệu của đoạn chat")
async def create_flashcards(
    data: FlashcardGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    try:
        return await flashcard_service.generate_flashcards(
            db,
            current_user.id,
            data.conversation_id,
            data.document_id,
            data.num_cards or 10,
            workspace_id=data.workspace_id,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Lỗi tạo flashcard")
        raise HTTPException(status_code=502, detail=f"Lỗi khi gọi AI: {str(e)[:200]}")


@router.get("/flashcard-sets", response_model=List[FlashcardSetSchema], summary="Danh sách bộ thẻ của đoạn chat hoặc không gian học tập")
async def list_flashcard_sets(
    conversation_id: str = ConversationQuery,
    workspace_id: Optional[uuid.UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await flashcard_service.list_flashcard_sets(db, current_user.id, conversation_id, workspace_id=workspace_id)


@router.get("/flashcard-sets/{set_id}", response_model=FlashcardSetSchema, summary="Chi tiết bộ thẻ")
async def get_flashcard_set(
    set_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await flashcard_service.get_flashcard_set(db, set_id, current_user.id, conversation_id)


@router.post("/quiz/manual", response_model=QuizSchema, summary="Tự tạo bài Quiz thủ công")
async def create_manual_quiz(
    data: QuizManualCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from sqlalchemy.orm import selectinload
    from app.models.study_content import Quiz, QuizQuestion
    from app.services import workspace_service

    ws_id = await workspace_service.validate_conversation_workspace(
        db, current_user.id, workspace_id=data.workspace_id, conversation_id=data.conversation_id
    )
    questions = []
    for q in data.questions:
        opts = q.options
        if q.question_type == "TRUE_FALSE" and not opts:
            opts = ["Đúng", "Sai"]
        questions.append(
            QuizQuestion(
                question_text=q.question_text.strip(),
                question_type=q.question_type,
                options=opts,
                correct_answer=q.correct_answer.strip(),
                explanation=q.explanation.strip() if q.explanation else None,
            )
        )
    quiz = Quiz(
        user_id=current_user.id,
        workspace_id=ws_id,
        conversation_id=data.conversation_id,
        document_id=None,
        title=data.title.strip()[:255],
        difficulty=data.difficulty,
        questions=questions,
    )
    db.add(quiz)
    await db.commit()
    loaded = (
        await db.execute(select(Quiz).where(Quiz.id == quiz.id).options(selectinload(Quiz.questions)))
    ).scalar_one()
    return loaded


@router.post("/flashcards/manual", response_model=FlashcardSetSchema, summary="Tự tạo bộ Flashcards thủ công")
async def create_manual_flashcards(
    data: FlashcardManualCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await flashcard_service.create_manual_flashcard_set(
        db,
        current_user.id,
        data.conversation_id,
        data.title,
        [c.model_dump() for c in data.cards],
        workspace_id=data.workspace_id,
    )


@router.post(
    "/flashcards/from-mistakes",
    response_model=FlashcardSetSchema,
    summary="Tạo bộ Flashcards trực tiếp từ các câu trả lời sai trong Quiz",
)
async def create_flashcards_from_mistakes(
    data: FlashcardsFromMistakesRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    cards = [
        {
            "front": m.question_text,
            "back": f"Đáp án đúng: {m.correct_answer}" + (f"\n\nGiải thích: {m.explanation}" if m.explanation else ""),
            "mnemonic_hint": "Ôn tập từ câu sai trong Quiz",
        }
        for m in data.mistakes
    ]
    return await flashcard_service.create_manual_flashcard_set(
        db,
        current_user.id,
        data.conversation_id,
        f"Ôn câu sai — {data.quiz_title}",
        cards,
    )


@router.post(
    "/flashcard-sets/{set_id}/cards",
    response_model=FlashcardSchema,
    summary="Thêm 1 thẻ mới vào bộ Flashcards",
)
async def add_card_to_flashcard_set(
    set_id: uuid.UUID,
    data: FlashcardInput,
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await flashcard_service.add_card_to_set(
        db, current_user.id, conversation_id, set_id, data.front, data.back, data.mnemonic_hint
    )


@router.put("/flashcards/{card_id}", response_model=FlashcardSchema, summary="Chỉnh sửa nội dung 1 thẻ Flashcard")
async def edit_flashcard(
    card_id: uuid.UUID,
    data: FlashcardUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await flashcard_service.update_flashcard(
        db, current_user.id, data.conversation_id, card_id, data.front, data.back, data.mnemonic_hint
    )


@router.delete("/flashcards/{card_id}", summary="Xóa 1 thẻ Flashcard")
async def remove_single_flashcard(
    card_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    await flashcard_service.delete_flashcard(db, current_user.id, conversation_id, card_id)
    return {"success": True}


@router.post("/flashcards/review", response_model=FlashcardSchema, summary="Ghi nhận kết quả ôn một thẻ (Leitner 4 mức)")
async def review_flashcard(
    data: FlashcardReviewRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await flashcard_service.review_flashcard(
        db, current_user.id, data.conversation_id, data.card_id, know=data.know, rating=data.rating
    )


# ───────────────────────── Summary ─────────────────────────
@router.post("/summary", response_model=SummarySchema, summary="Tóm tắt tài liệu của đoạn chat")
async def create_summary(
    data: SummaryGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    try:
        return await summary_service.generate_summary(
            db, current_user.id, data.conversation_id, data.document_id, data.style
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Lỗi tóm tắt")
        raise HTTPException(status_code=502, detail=f"Lỗi khi gọi AI: {str(e)[:200]}")


@router.get("/summaries", response_model=List[SummarySchema], summary="Danh sách bản tóm tắt của đoạn chat")
async def list_summaries(
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await summary_service.list_summaries(db, current_user.id, conversation_id)


@router.delete("/quiz/{quiz_id}", summary="Xóa quiz")
async def remove_quiz(
    quiz_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    await quiz_service.delete_quiz(db, quiz_id, current_user.id, conversation_id)
    return {"success": True}


@router.delete("/flashcard-sets/{set_id}", summary="Xóa bộ flashcard")
async def remove_flashcard_set(
    set_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    await flashcard_service.delete_flashcard_set(db, set_id, current_user.id, conversation_id)
    return {"success": True}