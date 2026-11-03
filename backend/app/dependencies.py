import uuid
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.security import decode_access_token
from app.core.exceptions import UnauthorizedException
from app.models.user import User

# Định nghĩa oauth2 scheme trỏ tới route login
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

async def get_current_user(
    db: AsyncSession = Depends(get_db),
    token: str = Depends(oauth2_scheme)
) -> User:
    """
    Dependency lấy thông tin user hiện tại bằng cách giải mã JWT token.
    Ném lỗi 401 Unauthorized nếu token hết hạn hoặc không hợp lệ.
    """
    try:
        payload = decode_access_token(token)
        user_id_str: str = payload.get("sub")
        if not user_id_str:
            raise UnauthorizedException("Token thiếu trường định danh (sub).")
        
        user_id = uuid.UUID(user_id_str)
    except (JWTError, ValueError):
        raise UnauthorizedException("Mã xác thực không hợp lệ hoặc đã hết hạn.")

    stmt = select(User).where(User.id == user_id)
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if not user:
        raise UnauthorizedException("Người dùng liên kết với token này không tồn tại.")
        
    if not user.is_active:
        raise UnauthorizedException("Tài khoản người dùng đã bị vô hiệu hóa.")

    return user

async def get_current_active_user(
    current_user: User = Depends(get_current_user)
) -> User:
    """Đảm bảo user đang hoạt động và đã xác thực."""
    return current_user

