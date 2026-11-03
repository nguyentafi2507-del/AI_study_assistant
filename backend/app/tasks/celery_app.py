from celery import Celery
from app.config import settings

celery_app = Celery(
    "ai_study_tasks",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.tasks.document_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Asia/Ho_Chi_Minh",
    enable_utc=True,
)

# Đăng ký tự động tìm các task trong thư mục tasks
celery_app.autodiscover_tasks(["app.tasks"])

