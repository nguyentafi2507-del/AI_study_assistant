import uuid
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.user import User, RefreshToken
from app.schemas.auth import RegisterRequest, LoginRequest, TokenResponse
from app.core.security import hash_password, verify_password, create_access_token, create_refresh_token
from app.core.exceptions import BadRequestException, UnauthorizedException, NotFoundException
from app.config import settings
import logging

logger = logging.getLogger(__name__)
class AuthService:
    """Service xử lý toàn bộ logic liên quan đến tài khoản và phiên đăng nhập."""
    
    @staticmethod
    async def register_user(db: AsyncSession, data: RegisterRequest) -> User:
        """Đăng ký một người dùng mới."""
        # Kiểm tra email trùng
        stmt = select(User).where(User.email == data.email)
        result = await db.execute(stmt)
        if result.scalar_one_or_none():
            raise BadRequestException("Email đã được sử dụng bởi tài khoản khác.")

        # Tạo user mới
        hashed = hash_password(data.password)
        new_user = User(
            email=data.email,
            hashed_password=hashed,
            full_name=data.full_name,
            is_active=True,
            is_verified=False # Cần verify qua email sau này
        )
        db.add(new_user)
        await db.flush() # Để lấy ID mới sinh
        return new_user

    @staticmethod
    async def authenticate_user(db: AsyncSession, data: LoginRequest) -> User:
        """Xác thực thông tin đăng nhập của người dùng."""
        logger.info(f"Login attempt: {data.email}")

        stmt = select(User).where(User.email == data.email)
        result = await db.execute(stmt)
        user = result.scalar_one_or_none()

        if user is None:
            logger.warning(f"User not found: {data.email}")
            raise UnauthorizedException("Email hoặc mật khẩu không chính xác.")

        logger.info(f"User found: {user.email}")

        ok = verify_password(data.password, user.hashed_password)

        logger.info(f"Password correct: {ok}")

        if not ok:
            raise UnauthorizedException("Email hoặc mật khẩu không chính xác.")

        if not user.is_active:
            logger.warning(f"Inactive user: {user.email}")
            raise UnauthorizedException("Tài khoản này đã bị khóa.")

        logger.info(f"Login success: {user.email}")

        return user

    @staticmethod
    async def create_tokens(db: AsyncSession, user_id: uuid.UUID) -> TokenResponse:
        """Tạo cặp JWT Access Token và Refresh Token mới."""
        # Access token chứa sub là user_id
        access_token = create_access_token(data={"sub": str(user_id)})
        
        # Refresh token dạng opaque string ngẫu nhiên
        raw_refresh_token = create_refresh_token()
        # Lưu hash của refresh token vào database
        expires_at = datetime.now(timezone.utc) + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
        
        db_refresh_token = RefreshToken(
            token_hash=raw_refresh_token, # Để đơn giản, ta lưu trực tiếp token ngẫu nhiên này làm key tra cứu
            user_id=user_id,
            expires_at=expires_at,
            is_revoked=False
        )
        db.add(db_refresh_token)
        await db.flush()

        return TokenResponse(
            access_token=access_token,
            refresh_token=raw_refresh_token,
            token_type="bearer"
        )

    @staticmethod
    async def refresh_access_token(db: AsyncSession, refresh_token_str: str) -> TokenResponse:
        """Làm mới Access Token bằng cách thu hồi Refresh Token cũ và tạo cặp mới."""
        stmt = select(RefreshToken).where(
            RefreshToken.token_hash == refresh_token_str,
            RefreshToken.is_revoked == False
        )
        result = await db.execute(stmt)
        db_token = result.scalar_one_or_none()

        if not db_token:
            raise UnauthorizedException("Refresh token không hợp lệ hoặc đã bị đăng xuất.")

        if db_token.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
            db_token.is_revoked = True
            await db.flush()
            raise UnauthorizedException("Refresh token đã hết hạn. Vui lòng đăng nhập lại.")

        # Thu hồi token cũ (Refresh Token Rotation)
        db_token.is_revoked = True
        await db.flush()

        # Tạo cặp token mới
        return await AuthService.create_tokens(db, db_token.user_id)

    @staticmethod
    async def revoke_refresh_token(db: AsyncSession, refresh_token_str: str) -> None:
        """Đăng xuất bằng cách vô hiệu hóa refresh token."""
        stmt = select(RefreshToken).where(RefreshToken.token_hash == refresh_token_str)
        result = await db.execute(stmt)
        db_token = result.scalar_one_or_none()

        if db_token:
            db_token.is_revoked = True
            await db.flush()

