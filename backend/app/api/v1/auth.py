from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.schemas.auth import RegisterRequest, LoginRequest, TokenResponse, RefreshRequest, UserResponse
from app.services.auth_service import AuthService
from app.dependencies import get_current_user
from app.models.user import User
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

@router.post("/register", response_model=UserResponse,
             status_code=status.HTTP_201_CREATED,
             summary="Đăng ký tài khoản")
async def register(
    data: RegisterRequest,
    db: AsyncSession = Depends(get_db)
):
    logger.info(
        "Register request received | email=%s",
        data.email
    )

    try:

        user = await AuthService.register_user(db, data)

        logger.info(
            "Register successful | user_id=%s",
            user.id
        )

        return user

    except Exception:

        logger.exception(
            "Register endpoint failed | email=%s",
            data.email
        )
        raise

@router.post("/login", response_model=TokenResponse, summary="Đăng nhập")
async def login(
    data: LoginRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Đăng nhập bằng email và mật khẩu.
    Trả về Access Token (JWT) và Refresh Token (Opaque string).
    """
    logger.info(
        "Login request | email=%s",
        data.email
    )
    user = await AuthService.authenticate_user(db, data)
    logger.info(
        "Authentication successful | user_id=%s",
        user.id
    )
    tokens = await AuthService.create_tokens(db, user.id)
    logger.info(
        "JWT generated | user_id=%s",
        user.id
    )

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

