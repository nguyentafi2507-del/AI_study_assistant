from fastapi import APIRouter
from app.api.v1.auth import router as auth_router
from app.api.v1.documents import router as documents_router
from app.api.v1.study import router as study_router
from app.api.v1.learning_path import router as learning_path_router
from app.api.v1.progress import router as progress_router
from app.api.v1.export import router as export_router

api_router = APIRouter(prefix="/api/v1")

# Gắn các router tương ứng cho API v1
api_router.include_router(auth_router, prefix="/auth", tags=["Authentication"])
api_router.include_router(documents_router, prefix="/documents", tags=["Documents"])
api_router.include_router(study_router, prefix="/study", tags=["Study"])
api_router.include_router(learning_path_router, prefix="/learning-path", tags=["Learning Path"])
api_router.include_router(progress_router, prefix="/progress", tags=["Progress"])
api_router.include_router(export_router, prefix="/export", tags=["Export"])