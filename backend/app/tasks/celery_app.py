from celery import Celery
from app.config import settings

celery_app = Celery(
    "ai_study_tasks",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.tasks.document_tasks", "app.tasks.lecture_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Asia/Ho_Chi_Minh",
    enable_utc=True,
    # F4: Độ bền Celery — acks_late, prefetch=1, time limit mềm/cứng, tách hàng đợi theo loại việc
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_soft_time_limit=300,
    task_time_limit=360,
    task_routes={
        "app.tasks.document_tasks.*": {"queue": "ingest"},
        "app.tasks.lecture_tasks.*": {"queue": "lecture"},
    },
)

# Đăng ký tự động tìm các task trong thư mục tasks
celery_app.autodiscover_tasks(["app.tasks"])

