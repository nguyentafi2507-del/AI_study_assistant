"""Tiện ích cho streaming."""

_OPEN = "<think>"
_CLOSE = "</think>"


def _partial_len(buf: str, tag: str) -> int:
    """Độ dài lớn nhất của phần đuôi `buf` trùng với phần đầu của `tag` (thẻ có thể bị cắt giữa 2 chunk)."""
    for n in range(min(len(tag) - 1, len(buf)), 0, -1):
        if buf.endswith(tag[:n]):
            return n
    return 0


class ThinkStripper:
    """Lọc khối <think>...</think> (qwen3, deepseek-r1...) khỏi dòng chữ stream,
    kể cả khi thẻ bị chia đôi giữa các chunk."""

    def __init__(self) -> None:
        self.buf = ""
        self.in_think = False
        self._started = False

    def feed(self, text: str) -> str:
        self.buf += text
        out: list[str] = []
        while True:
            if self.in_think:
                i = self.buf.find(_CLOSE)
                if i == -1:
                    keep = _partial_len(self.buf, _CLOSE)
                    self.buf = self.buf[len(self.buf) - keep :] if keep else ""
                    break
                self.buf = self.buf[i + len(_CLOSE) :]
                self.in_think = False
            else:
                i = self.buf.find(_OPEN)
                if i == -1:
                    keep = _partial_len(self.buf, _OPEN)
                    emit = self.buf[: len(self.buf) - keep] if keep else self.buf
                    self.buf = self.buf[len(emit) :]
                    out.append(emit)
                    break
                out.append(self.buf[:i])
                self.buf = self.buf[i + len(_OPEN) :]
                self.in_think = True
        result = "".join(out)
        if not self._started:
            result = result.lstrip()
            if result:
                self._started = True
        return result

    def flush(self) -> str:
        """Gọi khi stream kết thúc: trả phần còn giữ lại (nếu không nằm trong khối think)."""
        tail = "" if self.in_think else self.buf
        self.buf = ""
        return tail