from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.middleware import get_client_ip
from app.core.security import auth_rate_limiter
from app.schemas.auth import RegisterRequest, LoginRequest, TokenResponse, RefreshRequest, UserResponse
from app.services.auth_service import AuthService
from app.dependencies import get_current_user
from app.models.user import User
from app.models.document import Document
from app.models.study_content import Flashcard, FlashcardSet, Quiz
from app.models.learning_path import LearningPath
from app.models.progress import QuizAttempt, StudySession
from app.models.workspace import Bookmark, UserMemory
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

@router.post("/register", response_model=UserResponse,
             status_code=status.HTTP_201_CREATED,
             summary="Đăng ký tài khoản")
async def register(
    request: Request,
    data: RegisterRequest,
    db: AsyncSession = Depends(get_db)
):
    ip = get_client_ip(request)
    allowed, retry_after = await auth_rate_limiter.acheck(ip, data.email)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Bạn thao tác quá nhanh. Vui lòng thử lại sau {retry_after} giây.",
            headers={"Retry-After": str(retry_after)},
        )

    # S9: mọi lần đăng ký (kể cả thành công) đều tính vào giới hạn theo IP → chống đăng ký hàng loạt/dò email
    try:
        user = await AuthService.register_user(db, data)
        await auth_rate_limiter.arecord_failure(ip, data.email)
        logger.info("Register successful | user_id=%s", user.id)
        return user
    except Exception:
        await auth_rate_limiter.arecord_failure(ip, data.email)
        raise

@router.post("/login", response_model=TokenResponse, summary="Đăng nhập")
async def login(
    request: Request,
    data: LoginRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Đăng nhập bằng email và mật khẩu.
    Trả về Access Token (JWT) và Refresh Token (Opaque string).
    """
    ip = get_client_ip(request)
    allowed, retry_after = await auth_rate_limiter.acheck(ip, data.email)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Tài khoản hoặc IP tạm khóa do thử đăng nhập nhiều lần. Vui lòng thử lại sau {retry_after} giây.",
            headers={"Retry-After": str(retry_after)},
        )

    try:
        user = await AuthService.authenticate_user(db, data)
    except Exception:
        await auth_rate_limiter.arecord_failure(ip, data.email)
        raise

    await auth_rate_limiter.arecord_success(ip, data.email)
    tokens = await AuthService.create_tokens(db, user.id)
    logger.info("Login & JWT generated | user_id=%s", user.id)
    return tokens

@router.post("/refresh", response_model=TokenResponse, summary="Làm mới token")
async def refresh(
    data: RefreshRequest,
    db: AsyncSession = Depends(get_db)
):
    logger.info("Refresh token request")
    """
    Làm mới access token bằng refresh token còn hiệu lực.
    Thu hồi refresh token cũ và trả về cặp token mới (rotation).
    """
    tokens = await AuthService.refresh_access_token(db, data.refresh_token)
    logger.info("Refresh token success")
    return tokens

@router.post("/logout", status_code=status.HTTP_200_OK, summary="Đăng xuất")
async def logout(
    data: RefreshRequest,
    db: AsyncSession = Depends(get_db)
):
    logger.info("Logout request")
    """
    Vô hiệu hóa refresh token được truyền lên, kết thúc phiên làm việc.
    """
    await AuthService.revoke_refresh_token(db, data.refresh_token)
    logger.info("Logout successful")
    return {"success": True, "message": "Đăng xuất thành công."}

@router.get("/me", response_model=UserResponse, summary="Lấy thông tin tài khoản hiện tại")
async def get_me(
    current_user: User = Depends(get_current_user)
):
    logger.info(
        "Get profile | user_id=%s",
        current_user.id
    )
    """
    Lấy thông tin cá nhân của tài khoản đang truy cập dựa trên JWT Bearer token.
    """
    return current_user


class UpdateProfileRequest(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=120)


@router.put("/me", response_model=UserResponse, summary="Cập nhật tên hiển thị tài khoản")
async def update_me(
    data: UpdateProfileRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    user = (await db.execute(select(User).where(User.id == current_user.id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản.")
    user.full_name = data.full_name.strip()
    await db.commit()
    await db.refresh(user)
    return user


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


@router.post("/change-password", status_code=status.HTTP_200_OK, summary="Đổi mật khẩu tài khoản hiện tại")
async def change_password(
    data: ChangePasswordRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from sqlalchemy import update
    from app.core.security import hash_password, verify_password
    from app.models.user import RefreshToken

    user = (await db.execute(select(User).where(User.id == current_user.id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản.")
    if not verify_password(data.current_password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Mật khẩu hiện tại không chính xác.")
    if data.current_password == data.new_password:
        raise HTTPException(status_code=400, detail="Mật khẩu mới phải khác mật khẩu hiện tại.")

    user.hashed_password = hash_password(data.new_password)
    # Thu hồi toàn bộ refresh token cũ để bảo mật sau khi đổi mật khẩu
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.is_revoked == False)  # noqa: E712
        .values(is_revoked=True)
    )
    await db.commit()
    logger.info("Password changed | user_id=%s", user.id)
    return {"success": True, "message": "Đổi mật khẩu thành công."}


@router.get("/me/summary", summary="Thông tin chi tiết & thống kê tổng quan của tài khoản")
async def get_me_summary(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    uid = current_user.id

    docs_count = (
        await db.execute(
            select(func.count(Document.id)).where(Document.user_id == uid, Document.deleted_at.is_(None))
        )
    ).scalar() or 0
    quizzes_count = (
        await db.execute(
            select(func.count(Quiz.id)).where(Quiz.user_id == uid, Quiz.deleted_at.is_(None))
        )
    ).scalar() or 0
    attempts_rows = (
        await db.execute(select(QuizAttempt.score, QuizAttempt.total_questions).where(QuizAttempt.user_id == uid))
    ).all()
    avg_quiz = (
        round(sum((s / max(t, 1)) * 100 for s, t in attempts_rows) / len(attempts_rows), 1)
        if attempts_rows
        else None
    )
    cards_count = (
        await db.execute(
            select(func.count(Flashcard.id))
            .join(FlashcardSet, Flashcard.set_id == FlashcardSet.id)
            .where(FlashcardSet.user_id == uid, FlashcardSet.deleted_at.is_(None))
        )
    ).scalar() or 0
    paths_count = (
        await db.execute(
            select(func.count(LearningPath.id)).where(
                LearningPath.user_id == uid, LearningPath.deleted_at.is_(None)
            )
        )
    ).scalar() or 0
    bookmarks_count = (
        await db.execute(select(func.count(Bookmark.id)).where(Bookmark.user_id == uid))
    ).scalar() or 0
    total_secs = (
        await db.execute(
            select(func.coalesce(func.sum(StudySession.duration_seconds), 0)).where(StudySession.user_id == uid)
        )
    ).scalar() or 0
    mem = (await db.execute(select(UserMemory).where(UserMemory.user_id == uid))).scalar_one_or_none()

    return {
        "user": {
            "id": str(current_user.id),
            "email": current_user.email,
            "full_name": current_user.full_name,
            "is_verified": current_user.is_verified,
            "created_at": current_user.created_at.isoformat() if current_user.created_at else None,
        },
        "stats": {
            "documents": docs_count,
            "quizzes": quizzes_count,
            "quiz_attempts": len(attempts_rows),
            "avg_quiz_score": avg_quiz,
            "flashcards": cards_count,
            "learning_paths": paths_count,
            "bookmarks": bookmarks_count,
            "total_study_minutes": round(total_secs / 60),
        },
        "memory": {
            "learning_goal": mem.learning_goal if mem else "",
            "level": mem.level if mem else "intermediate",
            "preferred_language": mem.preferred_language if mem else "vi",
        },
    }

