import contextvars
import logging
import re
import sys

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

_REDACT_PATTERNS = [
    (re.compile(r"(Bearer\s+)[A-Za-z0-9\-_\.=]+", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(eyJ[A-Za-z0-9\-_]+\.eyJ[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+)"), "[JWT_REDACTED]"),
    (re.compile(r"((?:api[_-]?key|token|password|secret|authorization)\s*[=:]\s*)([^\s,;\"']+)", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"\b(sk-[A-Za-z0-9\-_]{12,}|AIza[A-Za-z0-9\-_]{20,}|gsk_[A-Za-z0-9\-_]{16,})\b"), "[KEY_REDACTED]"),
]


def redact_sensitive_text(text: str) -> str:
    """A7: Che token, mật khẩu và API key trước khi ghi ra log."""
    if not text:
        return text
    out = text
    for pat, repl in _REDACT_PATTERNS:
        out = pat.sub(repl, out)
    return out


class SensitiveDataFilter(logging.Filter):
    """Gắn request_id và che dữ liệu nhạy cảm cho mọi bản ghi log."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get("-")
        if isinstance(record.msg, str):
            record.msg = redact_sensitive_text(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_sensitive_text(a) if isinstance(a, str) else a for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_sensitive_text(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


LOG_FORMAT = "%(asctime)s | %(levelname)-8s | req=%(request_id)s | %(name)s | %(message)s"


def setup_logging():
    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(SensitiveDataFilter())
    logging.basicConfig(
        level=logging.INFO,
        format=LOG_FORMAT,
        handlers=[handler],
        force=True,
    )
