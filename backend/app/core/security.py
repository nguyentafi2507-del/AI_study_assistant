import hashlib
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Deque, Dict, Optional, Tuple

import bcrypt
from jose import jwt, JWTError

from app.config import Settings, settings

_WEAK_SECRET_MARKERS = (
    "change-this",
    "your-super-secret",
    "your-jwt-secret",
    "secret-key",
    "changeme",
    "default",
)


def validate_production_secrets(cfg: Optional[Settings] = None) -> None:
    """A1: Ở môi trường production, bắt buộc APP_SECRET_KEY & JWT_SECRET_KEY ≥ 32 ký tự và không dùng giá trị mặc định."""
    s = cfg or settings
    if (s.APP_ENV or "").lower() != "production":
        return
    for name in ("APP_SECRET_KEY", "JWT_SECRET_KEY"):
        val = (getattr(s, name, "") or "").strip()
        low = val.lower()
        if len(val) < 32 or any(marker in low for marker in _WEAK_SECRET_MARKERS):
            raise RuntimeError(
                f"Cấu hình bảo mật không an toàn ở production: {name} phải dài tối thiểu 32 ký tự ngẫu nhiên "
                "và không được dùng giá trị mặc định/ví dụ."
            )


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
    """Tạo JWT Access Token kèm iat và exp."""
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({"iat": now, "exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return encoded_jwt


def create_refresh_token() -> str:
    """Tạo một opaque refresh token ngẫu nhiên và an toàn."""
    return secrets.token_urlsafe(32)


def decode_access_token(token: str) -> dict:
    """
    Giải mã và kiểm tra JWT Access Token với thuật toán cố định (chặn alg=none/đổi thuật toán).
    Ném lỗi JWTError nếu token hết hạn hoặc không hợp lệ.
    """
    payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    return payload


class AuthRateLimiter:
    """A1: Giới hạn thử đăng nhập/đăng ký theo IP và theo tài khoản, khóa tạm khi sai nhiều lần."""

    def __init__(self, window_seconds: int = 300) -> None:
        self._window = window_seconds
        self._attempts: Dict[str, Deque[float]] = defaultdict(deque)
        self._locked_until: Dict[str, float] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _key(prefix: str, value: str) -> str:
        digest = hashlib.sha256((value or "").strip().lower().encode("utf-8")).hexdigest()[:16]
        return f"{prefix}:{digest}"

    def check(self, ip: str, account: Optional[str] = None) -> Tuple[bool, int]:
        """Trả về `(allowed, retry_after_seconds)`."""
        if not settings.AUTH_RATE_LIMIT_ENABLED:
            return True, 0
        now = time.monotonic()
        keys = [self._key("ip", ip)]
        if account:
            keys.append(self._key("acct", account))
        with self._lock:
            for k in keys:
                until = self._locked_until.get(k, 0.0)
                if until > now:
                    return False, max(1, int(until - now))
                q = self._attempts[k]
                while q and (now - q[0]) > self._window:
                    q.popleft()
                if len(q) >= settings.AUTH_MAX_ATTEMPTS_PER_WINDOW:
                    self._locked_until[k] = now + settings.AUTH_LOCKOUT_SECONDS
                    return False, int(settings.AUTH_LOCKOUT_SECONDS)
        return True, 0

    def record_failure(self, ip: str, account: Optional[str] = None) -> None:
        if not settings.AUTH_RATE_LIMIT_ENABLED:
            return
        now = time.monotonic()
        keys = [self._key("ip", ip)]
        if account:
            keys.append(self._key("acct", account))
        with self._lock:
            for k in keys:
                q = self._attempts[k]
                while q and (now - q[0]) > self._window:
                    q.popleft()
                q.append(now)
                if len(q) >= settings.AUTH_MAX_ATTEMPTS_PER_WINDOW:
                    self._locked_until[k] = now + settings.AUTH_LOCKOUT_SECONDS

    def record_success(self, ip: str, account: Optional[str] = None) -> None:
        keys = [self._key("ip", ip)]
        if account:
            keys.append(self._key("acct", account))
        with self._lock:
            for k in keys:
                self._attempts.pop(k, None)
                self._locked_until.pop(k, None)

    def reset(self) -> None:
        with self._lock:
            self._attempts.clear()
            self._locked_until.clear()


auth_rate_limiter = AuthRateLimiter()
