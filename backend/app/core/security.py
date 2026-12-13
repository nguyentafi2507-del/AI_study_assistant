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

import logging

_sec_logger = logging.getLogger(__name__)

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


REQUIRED_PRODUCTION_SECURITY_FLAGS = (
    "SECURITY_HEADERS_ENABLED",
    "AUTH_RATE_LIMIT_ENABLED",
    "UPLOAD_MAGIC_BYTES_CHECK",
)
REQUIRED_PRODUCTION_POSITIVE_LIMITS = (
    "MAX_UPLOAD_SIZE_MB",
    "MAX_UPLOAD_PAGES",
    "MAX_FILES_PER_USER",
)


def validate_production_security_flags(cfg: Optional[Settings] = None) -> list:
    """S0: Ở production, các lớp phòng thủ bắt buộc không được âm thầm TẮT.

    - Thiếu cờ bắt buộc → `RuntimeError` (từ chối khởi động), trừ khi `ALLOW_INSECURE_PRODUCTION=true`
      (khi đó chỉ log CRITICAL mỗi lần khởi động).
    - `TRUST_PROXY_HEADERS` chỉ cảnh báo, không ép bật (bật sai cho phép giả mạo IP).
    Trả về danh sách cảnh báo để test/log.
    """
    s = cfg or settings
    if (s.APP_ENV or "").lower() != "production":
        return []
    missing = [f for f in REQUIRED_PRODUCTION_SECURITY_FLAGS if not getattr(s, f, False)]
    missing += [f"{f}>0" for f in REQUIRED_PRODUCTION_POSITIVE_LIMITS if int(getattr(s, f, 0) or 0) <= 0]
    warnings: list = []
    if missing:
        msg = (
            "Production đang TẮT lớp bảo mật bắt buộc: " + ", ".join(missing)
            + ". Hãy đặt MOON_PROFILE=render_free (hoặc recommended) hoặc bật các cờ này trong biến môi trường."
        )
        if getattr(s, "ALLOW_INSECURE_PRODUCTION", False):
            _sec_logger.critical("%s [ALLOW_INSECURE_PRODUCTION=true nên vẫn khởi động - KHÔNG khuyến nghị]", msg)
            warnings.append(msg)
        else:
            raise RuntimeError(msg + " (Ghi đè có chủ đích: ALLOW_INSECURE_PRODUCTION=true)")
    if not getattr(s, "TRUST_PROXY_HEADERS", False):
        w = ("TRUST_PROXY_HEADERS đang TẮT: nếu chạy sau reverse proxy (Render/Vercel), rate limit sẽ thấy IP của proxy. "
             "Chỉ bật khi chắc chắn có proxy tin cậy phía trước.")
        _sec_logger.warning(w)
        warnings.append(w)
    return warnings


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

    # ───────── S6: biến thể async dùng Redis (khóa có TTL), rơi về RAM khi Redis lỗi ─────────
    _REDIS_COOLDOWN_SECONDS = 30.0

    def _redis(self):
        """Trả về client Redis async hoặc None (tắt/ lỗi gần đây/ APP_ENV=test)."""
        if not getattr(settings, "AUTH_RATE_LIMIT_REDIS", True) or (settings.APP_ENV or "") == "test":
            return None
        if time.monotonic() < getattr(self, "_redis_down_until", 0.0):
            return None
        client = getattr(self, "_redis_client", None)
        if client is None:
            try:
                import redis.asyncio as aioredis

                client = aioredis.from_url(
                    settings.REDIS_URL, decode_responses=True, socket_connect_timeout=1.0, socket_timeout=1.0
                )
                self._redis_client = client
            except Exception:
                self._redis_down_until = time.monotonic() + self._REDIS_COOLDOWN_SECONDS
                return None
        return client

    def _mark_redis_down(self) -> None:
        self._redis_down_until = time.monotonic() + self._REDIS_COOLDOWN_SECONDS

    def _keys_for(self, ip: str, account: Optional[str]) -> list:
        keys = [self._key("ip", ip)]
        if account:
            keys.append(self._key("acct", account))
        return keys

    async def acheck(self, ip: str, account: Optional[str] = None) -> Tuple[bool, int]:
        if not settings.AUTH_RATE_LIMIT_ENABLED:
            return True, 0
        client = self._redis()
        if client is not None:
            try:
                for k in self._keys_for(ip, account):
                    ttl = await client.ttl(f"moon:auth:lock:{k}")
                    if ttl and ttl > 0:
                        return False, int(ttl)
                    cnt = await client.get(f"moon:auth:att:{k}")
                    if cnt and int(cnt) >= settings.AUTH_MAX_ATTEMPTS_PER_WINDOW:
                        await client.set(f"moon:auth:lock:{k}", "1", ex=int(settings.AUTH_LOCKOUT_SECONDS))
                        return False, int(settings.AUTH_LOCKOUT_SECONDS)
                return True, 0
            except Exception:
                self._mark_redis_down()
        return self.check(ip, account)

    async def arecord_failure(self, ip: str, account: Optional[str] = None) -> None:
        if not settings.AUTH_RATE_LIMIT_ENABLED:
            return
        client = self._redis()
        if client is not None:
            try:
                for k in self._keys_for(ip, account):
                    ak = f"moon:auth:att:{k}"
                    n = await client.incr(ak)
                    if n == 1:
                        await client.expire(ak, int(self._window))
                    if n >= settings.AUTH_MAX_ATTEMPTS_PER_WINDOW:
                        await client.set(f"moon:auth:lock:{k}", "1", ex=int(settings.AUTH_LOCKOUT_SECONDS))
                return
            except Exception:
                self._mark_redis_down()
        self.record_failure(ip, account)

    async def arecord_success(self, ip: str, account: Optional[str] = None) -> None:
        client = self._redis()
        if client is not None:
            try:
                for k in self._keys_for(ip, account):
                    await client.delete(f"moon:auth:att:{k}", f"moon:auth:lock:{k}")
            except Exception:
                self._mark_redis_down()
        self.record_success(ip, account)


auth_rate_limiter = AuthRateLimiter()
