import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
from jose import jwt, JWTError
from app.config import settings


def _to_bytes(password: str) -> bytes:
    # bcrypt chỉ xử lý tối đa 72 byte, cắt thủ công để không bị ValueError
    return password.encode("utf-8")[:72]


def hash_password(password: str) -> str:
    """Mã hóa mật khẩu bằng bcrypt."""
    return bcrypt.hashpw(_to_bytes(password), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Kiểm tra mật khẩu thô có khớp với mật khẩu đã mã hóa không."""
    try:
        return bcrypt.checkpw(_to_bytes(plain_password), hashed_password.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Tạo JWT Access Token."""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return encoded_jwt


def create_refresh_token() -> str:
    """Tạo một opaque refresh token ngẫu nhiên và an toàn."""
    return secrets.token_urlsafe(32)


def decode_access_token(token: str) -> dict:
    """
    Giải mã và kiểm tra JWT Access Token.
    Ném lỗi JWTError nếu token hết hạn hoặc không hợp lệ.
    """
    payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    return payload