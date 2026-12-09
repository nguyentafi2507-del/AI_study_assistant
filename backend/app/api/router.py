from fastapi import APIRouter
from app.api.v1.auth import router as auth_router
from app.api.v1.documents import router as documents_router
from app.api.v1.study import router as study_router
from app.api.v1.learning_path import router as learning_path_router
from app.api.v1.progress import router as progress_router
from app.api.v1.export import router as export_router
from app.api.v1.workspace import router as workspace_router
from app.api.v1.workspaces import router as workspaces_router
from app.api.v1.adaptive import router as adaptive_router
from app.api.v1.llm import router as llm_router
from app.api.v1.lecture import router as lecture_router

api_router = APIRouter(prefix="/api/v1")

# Gắn các router tương ứng cho API v1
api_router.include_router(auth_router, prefix="/auth", tags=["Authentication"])
api_router.include_router(documents_router, prefix="/documents", tags=["Documents"])
api_router.include_router(study_router, prefix="/study", tags=["Study"])
api_router.include_router(learning_path_router, prefix="/learning-path", tags=["Learning Path"])
api_router.include_router(progress_router, prefix="/progress", tags=["Progress"])
api_router.include_router(export_router, prefix="/export", tags=["Export"])
api_router.include_router(workspace_router, prefix="/workspace", tags=["Workspace"])
api_router.include_router(workspaces_router, prefix="/workspaces", tags=["Study Workspaces"])
api_router.include_router(adaptive_router, prefix="/adaptive", tags=["Adaptive Learning"])
api_router.include_router(llm_router, prefix="/llm", tags=["LLM Models"])
api_router.include_router(lecture_router, prefix="/lecture", tags=["Lecture Mode"])