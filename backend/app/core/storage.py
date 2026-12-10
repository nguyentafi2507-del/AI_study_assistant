"""B5: Lớp trừu tượng lưu trữ tệp (driver `local` mặc định giữ hành vi cũ; `s3` cho dịch vụ tương thích S3)."""

from __future__ import annotations

import os
from typing import Optional

from app.config import settings


class StorageBackend:
    """Giao diện lưu trữ tệp thống nhất để chuyển đổi giữa đĩa cục bộ và S3/R2 không đổi logic nghiệp vụ."""

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        raise NotImplementedError

    def get_bytes(self, key: str) -> bytes:
        raise NotImplementedError

    def exists(self, key: str) -> bool:
        raise NotImplementedError

    def delete(self, key: str) -> None:
        raise NotImplementedError


class LocalStorage(StorageBackend):
    def __init__(self, base_dir: str) -> None:
        self.base_dir = os.path.abspath(base_dir)
        os.makedirs(self.base_dir, exist_ok=True)

    def _resolve(self, key: str) -> str:
        clean_key = key.lstrip("/\\")
        target = os.path.abspath(os.path.join(self.base_dir, clean_key))
        # Chống path traversal tuyệt đối
        if not (target == self.base_dir or target.startswith(self.base_dir + os.sep)):
            raise ValueError("Đường dẫn lưu trữ không hợp lệ (path traversal bị chặn).")
        return target

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        path = self._resolve(key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def get_bytes(self, key: str) -> bytes:
        path = self._resolve(key)
        if not os.path.isfile(path):
            raise FileNotFoundError(f"Không tìm thấy tệp: {key}")
        with open(path, "rb") as f:
            return f.read()

    def exists(self, key: str) -> bool:
        try:
            return os.path.isfile(self._resolve(key))
        except ValueError:
            return False

    def delete(self, key: str) -> None:
        try:
            path = self._resolve(key)
            if os.path.isfile(path):
                os.remove(path)
        except (OSError, ValueError):
            pass


class S3Storage(StorageBackend):
    """Driver tương thích AWS S3 / Cloudflare R2 / Backblaze B2 (lazy import boto3)."""

    def __init__(self) -> None:
        if not settings.S3_BUCKET:
            raise RuntimeError("STORAGE_BACKEND=s3 yêu cầu cấu hình biến môi trường S3_BUCKET.")
        import boto3  # Lazy import (B1)

        self.bucket = settings.S3_BUCKET
        self.prefix = (settings.S3_PREFIX or "").lstrip("/")
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL or None,
            region_name=settings.S3_REGION or "auto",
            aws_access_key_id=settings.S3_ACCESS_KEY_ID or None,
            aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY or None,
        )

    def _key(self, key: str) -> str:
        clean = key.lstrip("/")
        if ".." in clean.split("/"):
            raise ValueError("Khóa lưu trữ S3 không hợp lệ.")
        return f"{self.prefix}{clean}"

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        full_key = self._key(key)
        self.client.put_object(Bucket=self.bucket, Key=full_key, Body=data, ContentType=content_type)
        return f"s3://{self.bucket}/{full_key}"

    def get_bytes(self, key: str) -> bytes:
        full_key = self._key(key)
        try:
            resp = self.client.get_object(Bucket=self.bucket, Key=full_key)
            return resp["Body"].read()
        except Exception as exc:
            raise FileNotFoundError(f"Không tìm thấy tệp trên S3: {key}") from exc

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=self._key(key))
            return True
        except Exception:
            return False

    def delete(self, key: str) -> None:
        try:
            self.client.delete_object(Bucket=self.bucket, Key=self._key(key))
        except Exception:
            pass


_STORAGE_SINGLETON: Optional[StorageBackend] = None


def get_storage() -> StorageBackend:
    global _STORAGE_SINGLETON
    if _STORAGE_SINGLETON is None:
        if settings.STORAGE_BACKEND == "s3":
            _STORAGE_SINGLETON = S3Storage()
        else:
            _STORAGE_SINGLETON = LocalStorage(settings.UPLOAD_DIR)
    return _STORAGE_SINGLETON


def reset_storage_for_tests() -> None:
    global _STORAGE_SINGLETON
    _STORAGE_SINGLETON = None
