"""P2: Bộ nhớ đệm cho trích xuất trang, dàn ý và kết quả từng phần bài giảng.

Nguyên tắc bảo mật & vô hiệu hóa:
  - Mọi khóa cache bắt buộc chứa `user_id` — TUYỆT ĐỐI không dùng chung giữa hai người dùng.
  - Khóa trang & dàn ý: `(user_id, document_id, content_sha256, extractor_version)`.
  - Khóa phần bài giảng: `(user_id, section_source_sha256, depth, model_name, prompt_version)`.
  - Hỗ trợ `invalidate_document(user_id, document_id)` khi tài liệu đổi/gỡ/đổi bộ trích.
  - Bảo vệ sau cờ `LECTURE_CACHE_ENABLED` (mặc định TẮT).
"""

from __future__ import annotations

import hashlib
import threading
from typing import Any, Dict, Optional, Tuple

EXTRACTOR_VERSION = "v2_symbol_fix"
PROMPT_VERSION = "l2_v1"


def sha256_text(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8", errors="ignore")).hexdigest()[:24]


def sha256_file(file_path: str) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:24]


class LectureMemoryCache:
    """In-process user-isolated cache cho P2 (an toàn thread, hỗ trợ vô hiệu hóa theo document_id & user_id)."""

    def __init__(self, max_entries: int = 256) -> None:
        self._lock = threading.Lock()
        self._max_entries = max_entries
        self._pages: Dict[Tuple[str, str, str, str], Any] = {}
        self._outlines: Dict[Tuple[str, str, str, str], Any] = {}
        self._sections: Dict[Tuple[str, str, str, str, str], Dict[str, Any]] = {}
        self.hits = 0
        self.misses = 0

    def _evict_if_needed(self, store: Dict[Any, Any]) -> None:
        while len(store) >= self._max_entries:
            oldest = next(iter(store))
            del store[oldest]

    def get_pages(self, user_id: str, doc_id: str, content_hash: str, extractor_ver: str = EXTRACTOR_VERSION) -> Optional[Any]:
        key = (str(user_id), str(doc_id), content_hash, extractor_ver)
        with self._lock:
            val = self._pages.get(key)
            if val is not None:
                self.hits += 1
            else:
                self.misses += 1
            return val

    def set_pages(self, user_id: str, doc_id: str, content_hash: str, pages: Any, extractor_ver: str = EXTRACTOR_VERSION) -> None:
        key = (str(user_id), str(doc_id), content_hash, extractor_ver)
        with self._lock:
            self._evict_if_needed(self._pages)
            self._pages[key] = pages

    def get_outline(self, user_id: str, doc_id: str, content_hash: str, extractor_ver: str = EXTRACTOR_VERSION) -> Optional[Any]:
        key = (str(user_id), str(doc_id), content_hash, extractor_ver)
        with self._lock:
            val = self._outlines.get(key)
            if val is not None:
                self.hits += 1
            else:
                self.misses += 1
            return val

    def set_outline(self, user_id: str, doc_id: str, content_hash: str, outline: Any, extractor_ver: str = EXTRACTOR_VERSION) -> None:
        key = (str(user_id), str(doc_id), content_hash, extractor_ver)
        with self._lock:
            self._evict_if_needed(self._outlines)
            self._outlines[key] = outline

    def get_section(
        self,
        user_id: str,
        section_source_hash: str,
        depth: str,
        model_name: str,
        prompt_ver: str = PROMPT_VERSION,
    ) -> Optional[Dict[str, Any]]:
        key = (str(user_id), section_source_hash, depth, model_name, prompt_ver)
        with self._lock:
            val = self._sections.get(key)
            if val is not None:
                self.hits += 1
                return dict(val)
            self.misses += 1
            return None

    def set_section(
        self,
        user_id: str,
        section_source_hash: str,
        depth: str,
        model_name: str,
        section_result: Dict[str, Any],
        prompt_ver: str = PROMPT_VERSION,
    ) -> None:
        key = (str(user_id), section_source_hash, depth, model_name, prompt_ver)
        with self._lock:
            self._evict_if_needed(self._sections)
            self._sections[key] = dict(section_result)

    def invalidate_document(self, user_id: str, doc_id: str) -> int:
        """Vô hiệu hóa toàn bộ cache trang & dàn ý của `(user_id, doc_id)`."""
        uid = str(user_id)
        did = str(doc_id)
        removed = 0
        with self._lock:
            for store in (self._pages, self._outlines):
                keys = [k for k in store if k[0] == uid and k[1] == did]
                for k in keys:
                    del store[k]
                    removed += 1
        return removed

    def clear_all(self) -> None:
        with self._lock:
            self._pages.clear()
            self._outlines.clear()
            self._sections.clear()
            self.hits = 0
            self.misses = 0


lecture_cache = LectureMemoryCache()
