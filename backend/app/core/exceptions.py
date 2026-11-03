from typing import Any
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
import logging

logger = logging.getLogger(__name__)
class AppException(Exception):
    """Base exception class cho toàn bộ ứng dụng."""
    def __init__(self, status_code: int, message: str, details: Any = None):
        self.status_code = status_code
        self.message = message
        self.details = details
        super().__init__(message)

class NotFoundException(AppException):
    """Ném ra khi không tìm thấy thực thể trong DB (404)."""
    def __init__(self, resource: str = "Resource", details: Any = None):
        super().__init__(status.HTTP_404_NOT_FOUND, f"{resource} không tồn tại hoặc đã bị xóa.", details)

class UnauthorizedException(AppException):
    """Ném ra khi xác thực thất bại hoặc token không hợp lệ (401)."""
    def __init__(self, message: str = "Không thể xác thực thông tin đăng nhập.", details: Any = None):
        super().__init__(status.HTTP_401_UNAUTHORIZED, message, details)

class ForbiddenException(AppException):
    """Ném ra khi user cố tình truy cập tài nguyên không thuộc về mình (403)."""
    def __init__(self, message: str = "Bạn không có quyền thực hiện hành động này.", details: Any = None):
        super().__init__(status.HTTP_403_FORBIDDEN, message, details)

class ValidationException(AppException):
    """Ném ra khi data không vượt qua validation logic (422)."""
    def __init__(self, message: str = "Dữ liệu gửi lên không hợp lệ.", details: Any = None):
        super().__init__(status.HTTP_422_UNPROCESSABLE_ENTITY, message, details)

class DocumentProcessingException(AppException):
    """Ném ra khi xử lý file PDF thất bại (500)."""
    def __init__(self, message: str = "Có lỗi xảy ra khi xử lý tài liệu PDF.", details: Any = None):
        super().__init__(status.HTTP_500_INTERNAL_SERVER_ERROR, message, details)

class BadRequestException(AppException):
    """Ném ra cho các lỗi HTTP 400 chung."""
    def __init__(self, message: str, details: Any = None):
        super().__init__(status.HTTP_400_BAD_REQUEST, message, details)

def register_exception_handlers(app: FastAPI) -> None:
    """Đăng ký custom exception handlers với FastAPI app."""
    
    @app.exception_handler(AppException)
    async def app_exception_handler(request: Request, exc: AppException):
        content = {
            "success": False,
            "message": exc.message,
        }
        if exc.details is not None:
            content["details"] = exc.details

        logger.warning(
            "%s %s -> %s",
            request.method,
            request.url.path,
            exc.message
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=content
        )

