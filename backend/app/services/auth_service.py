import uuid
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.user import User, RefreshToken
from app.schemas.auth import RegisterRequest, LoginRequest, TokenResponse
from app.core.security import hash_password, verify_password, create_access_token, create_refresh_token
from app.core.exceptions import BadRequestException, UnauthorizedException, NotFoundException
from app.config import settings
import hashlib
import hmac
import logging
from sqlalchemy import update

logger = logging.getLogger(__name__)
REUSE_GRACE_SECONDS = 10


def hash_refresh_token(raw: str) -> str:
    return hashlib.sha256((raw or "").encode("utf-8")).hexdigest()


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
        logger.info("Login attempt")

        stmt = select(User).where(User.email == data.email)
        result = await db.execute(stmt)
        user = result.scalar_one_or_none()

        if user is None:
            logger.warning("Login failed: unknown account")
            raise UnauthorizedException("Email hoặc mật khẩu không chính xác.")

        logger.info("Login: user found")

        ok = verify_password(data.password, user.hashed_password)

        logger.info("Login: password check done")

        if not ok:
            raise UnauthorizedException("Email hoặc mật khẩu không chính xác.")

        if not user.is_active:
            logger.warning("Login failed: inactive user %s", user.id)
            raise UnauthorizedException("Tài khoản này đã bị khóa.")

        logger.info("Login success | user_id=%s", user.id)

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
            token_hash=hash_refresh_token(raw_refresh_token),  # S1: chỉ lưu SHA-256(token), không lưu token thô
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
    async def _find_refresh_token(db: AsyncSession, raw: str):
        """S1: tra theo SHA-256; nếu không thấy thì thử token THÔ cũ (tương thích tạm thời, phương án a).

        Token thô cũ khớp → bị thu hồi ngay bởi luồng refresh (cấp cặp mới đã băm) hoặc logout.
        Trả về `(db_token | None, is_legacy)`.
        """
        raw = (raw or "").strip()
        if not raw or len(raw) > 512:
            return None, False
        hashed = hash_refresh_token(raw)
        row = (await db.execute(select(RefreshToken).where(RefreshToken.token_hash == hashed))).scalar_one_or_none()
        if row is not None and hmac.compare_digest(row.token_hash, hashed):
            return row, False
        # Đường dẫn tạm thời cho dữ liệu cũ (token thô, không phải hex 64 ký tự)
        if len(raw) != 64:
            legacy = (await db.execute(select(RefreshToken).where(RefreshToken.token_hash == raw))).scalar_one_or_none()
            if legacy is not None and hmac.compare_digest(legacy.token_hash, raw):
                return legacy, True
        return None, False

    @staticmethod
    async def _handle_reuse(db: AsyncSession, db_token: RefreshToken) -> None:
        """S1: token đã xoay bị dùng lại → thu hồi mọi phiên còn hiệu lực của user.

        Chừa khoảng 10 giây (hai tab/refresh song song hợp lệ) dựa trên created_at của token kế nhiệm,
        không cần thêm cột mới.
        """
        recent = datetime.now(timezone.utc) - timedelta(seconds=REUSE_GRACE_SECONDS)
        newest = (
            await db.execute(
                select(RefreshToken.created_at)
                .where(RefreshToken.user_id == db_token.user_id, RefreshToken.is_revoked == False)  # noqa: E712
                .order_by(RefreshToken.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if newest is not None:
            if newest.tzinfo is None:
                newest = newest.replace(tzinfo=timezone.utc)
            if newest >= recent:
                return
        await db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == db_token.user_id, RefreshToken.is_revoked == False)  # noqa: E712
            .values(is_revoked=True)
        )
        await db.flush()
        logger.warning("Refresh token reuse detected; revoked active sessions for user %s", db_token.user_id)

    @staticmethod
    async def refresh_access_token(db: AsyncSession, refresh_token_str: str) -> TokenResponse:
        """Làm mới Access Token bằng cách thu hồi Refresh Token cũ và tạo cặp mới."""
        db_token, _legacy = await AuthService._find_refresh_token(db, refresh_token_str)

        if not db_token:
            raise UnauthorizedException("Refresh token không hợp lệ hoặc đã bị đăng xuất.")

        if db_token.is_revoked:
            await AuthService._handle_reuse(db, db_token)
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
        db_token, _legacy = await AuthService._find_refresh_token(db, refresh_token_str)

        if db_token:
            db_token.is_revoked = True
            await db.flush()

