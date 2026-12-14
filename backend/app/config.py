import json
import os
from pathlib import Path
from typing import Any, Dict, Literal, Optional
from pydantic import AnyHttpUrl, EmailStr, model_validator, validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PROFILES_CANDIDATES = (
    Path(__file__).resolve().parents[2] / "config" / "profiles.json",
    Path(__file__).resolve().parent / "profiles.json",
)
_PROFILES_PATH = _PROFILES_CANDIDATES[0]


def load_profile_definitions() -> Dict[str, Any]:
    for candidate in _PROFILES_CANDIDATES:
        if candidate.is_file():
            return json.loads(candidate.read_text(encoding="utf-8"))
    return {"profiles": {"safe": {"flags": {}}, "recommended": {"flags": {}}}}


class Settings(BaseSettings):
    # Profile cấu hình (0.5): safe (mặc định, mọi cờ TẮT) | recommended | render_free
    # Mọi biến đặt tường minh trong .env / environment luôn ghi đè hồ sơ.
    MOON_PROFILE: Literal["safe", "recommended", "render_free"] = "safe"
    # App Config
    APP_NAME: str = "AI Study Assistant"
    APP_ENV: str = "development"
    APP_DEBUG: bool = True
    APP_SECRET_KEY: str = "your-super-secret-key-change-this"
    
    # Database Config
    DATABASE_URL: str = "postgresql+asyncpg://user:password@localhost:5432/ai_study_db"
    
    # Redis Config
    REDIS_URL: str = "redis://localhost:6379/0"
    
    # AI Provider Config
    LLM_PROVIDER: str = "ollama"  # ollama | openai | gemini
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_LLM_MODEL: str = "llama3"
    OLLAMA_EMBEDDING_MODEL: str = "nomic-embed-text"

    # Embedding (độc lập với LLM_PROVIDER)
    EMBEDDING_PROVIDER: str = "ollama"  # ollama | openai | gemini
    EMBEDDING_DIM: int = 768            # PHẢI khớp model embedding đang dùng
    GEMINI_EMBEDDING_MODEL: str = "models/text-embedding-004"

    # API Keys for Fallback/Other providers (hỗ trợ tối đa 3 key/provider để xoay vòng)
    OPENAI_API_KEY: Optional[str] = None
    OPENAI_API_KEY_1: Optional[str] = None
    OPENAI_API_KEY_2: Optional[str] = None
    OPENAI_API_KEY_3: Optional[str] = None
    OPENAI_API_KEYS: Optional[str] = None
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"
    
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_API_KEY_1: Optional[str] = None
    GEMINI_API_KEY_2: Optional[str] = None
    GEMINI_API_KEY_3: Optional[str] = None
    GEMINI_API_KEYS: Optional[str] = None
    GEMINI_MODEL: str = "gemini-2.5-flash"

    GROQ_API_KEY: Optional[str] = None
    GROQ_API_KEY_1: Optional[str] = None
    GROQ_API_KEY_2: Optional[str] = None
    GROQ_API_KEY_3: Optional[str] = None
    GROQ_API_KEYS: Optional[str] = None
    GROQ_MODEL: str = "llama-3.3-70b-versatile"

    OPENROUTER_API_KEY: Optional[str] = None
    OPENROUTER_API_KEY_1: Optional[str] = None
    OPENROUTER_API_KEY_2: Optional[str] = None
    OPENROUTER_API_KEY_3: Optional[str] = None
    OPENROUTER_API_KEYS: Optional[str] = None
    OPENROUTER_MODEL: str = "deepseek/deepseek-chat-v3-0324:free"

    DEEPSEEK_API_KEY: Optional[str] = None
    DEEPSEEK_API_KEY_1: Optional[str] = None
    DEEPSEEK_API_KEY_2: Optional[str] = None
    DEEPSEEK_API_KEY_3: Optional[str] = None
    DEEPSEEK_API_KEYS: Optional[str] = None
    DEEPSEEK_MODEL: str = "deepseek-chat"
    
    # Vector Store Config (qdrant | postgres — dùng 'postgres' để lưu vector trực tiếp trong Neon/Supabase Free, không cần Qdrant Cloud)
    VECTOR_BACKEND: str = "qdrant"
    QDRANT_HOST: str = "localhost"
    QDRANT_PORT: int = 6333
    QDRANT_API_KEY: Optional[str] = None
    QDRANT_COLLECTION_NAME: str = "ai_study_assistant"
    
    # JWT Config
    JWT_SECRET_KEY: str = "your-jwt-secret"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    
    # File Upload Config
    MAX_UPLOAD_SIZE_MB: int = 50
    UPLOAD_DIR: str = "./uploads"
    
    # Email Config (optional)
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: Optional[int] = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None

    # Research Integration Feature Flags (tất cả mặc định TẮT để giữ nguyên hành vi hiện tại)
    RAG_CONTEXT_REORDER: bool = False
    RAG_CONTEXT_TOP_K: int = 8
    BKT_ENABLED: bool = False
    RERANKER_MODE: Literal["rule", "cross_encoder"] = "rule"
    # No-op: không triển khai chấm liên quan Self-RAG (từ chối bịa đã đạt 6/6 trên LLM thật; xem ROADMAP.md)
    SELF_RAG_RELEVANCE_GRADING: bool = False
    SELF_RAG_GROUNDING_CHECK: bool = False
    GRAPHRAG_LITE_ENABLED: bool = False
    # Real-Doc Quality / Prompt Observability Flags (mặc định TẮT / rỗng để giữ nguyên hành vi hiện tại)
    RAG_LOG_PROMPT_STATS: bool = False
    OLLAMA_NUM_CTX: Optional[int] = None
    RAG_WARN_PROMPT_TRUNCATION: bool = False

    # Models, Output Integrity & Lecture Mode Feature Flags (tất cả mặc định TẮT)
    DYNAMIC_MODEL_LIST_ENABLED: bool = False
    DYNAMIC_MODEL_LIST_TTL_SECONDS: int = 300
    LLM_AUTO_FALLBACK: bool = False
    LLM_FALLBACK_MODELS: str = ""  # ví dụ: "gemini:gemini-3.5-flash,groq:openai/gpt-oss-120b"
    AUTO_CONTINUE_ON_TRUNCATION: bool = False
    LECTURE_MODE_ENABLED: bool = False
    LECTURE_NATIVE_PDF_ENABLED: bool = False
    LECTURE_PAGES_PER_SECTION: int = 8
    LECTURE_MIN_PAGE_CHARS: int = 120
    LECTURE_MAX_SECTIONS: int = 20
    LECTURE_MAX_OUTPUT_TOKENS: int = 8192

    # Memory, Export, Extraction, Lecture Quality, Diagrams & Speed Flags (tất cả mặc định TẮT / tuần tự)
    HISTORY_TOKEN_BUDGET_ENABLED: bool = False
    HISTORY_TOKEN_BUDGET: int = 6000
    HISTORY_PREV_ASSISTANT_MAX_TOKENS: int = 3000
    HISTORY_SUMMARY_ENABLED: bool = False
    REPLY_TO_CONTEXT_ENABLED: bool = False
    REPLY_TO_CONTEXT_MAX_CHARS: int = 600
    EXPORT_BY_MESSAGE_ID_ENABLED: bool = False
    AUTO_EXPORT_ON_EXPLICIT_INTENT: bool = False
    EXTRACT_SYMBOL_FONT_FIX: bool = False
    LECTURE_GLOSSARY_ENABLED: bool = False
    LECTURE_DIAGRAMS_ENABLED: bool = False
    LECTURE_MAX_DIAGRAMS: int = 4
    LECTURE_PARALLELISM: int = 1
    LECTURE_CACHE_ENABLED: bool = False
    LECTURE_STEP_MODEL_ROUTING_ENABLED: bool = False
    LECTURE_LIGHT_MODEL: str = ""
    LECTURE_WRITER_MODEL: str = ""
    LECTURE_TOKEN_SAVING_ENABLED: bool = False

    # Attachment, Vision, Exam Solver, Answer Contract, Scope Guard & Load Resilience Flags (tất cả mặc định TẮT)
    ATTACHMENT_USE_ONCE_ENABLED: bool = False
    VISION_INPUT_ENABLED: bool = False
    VISION_OCR_ENABLED: bool = False
    EXAM_SOLVER_ENABLED: bool = False
    INTENT_ROUTER_ENABLED: bool = False
    FORCED_STEPS_ENABLED: bool = False
    ANSWER_LEAK_FILTER_ENABLED: bool = False
    SCOPE_GUARD_MODE: Literal["off", "study", "workspace"] = "off"
    LLM_RATE_LIMITER_ENABLED: bool = False
    LOAD_CONTROLS_ENABLED: bool = False
    LOAD_SHEDDING_ENABLED: bool = False

    # Chat Quality & Source Filtering Flags (F1–F6, tất cả mặc định TẮT ở safe)
    SOURCES_FILTER_ENABLED: bool = False
    SOURCES_MIN_SCORE: float = 0.65
    SOURCES_MIN_TOKEN_OVERLAP: int = 2
    DELETED_DOC_CHECK_ENABLED: bool = False
    STRICT_DOC_SEPARATION_ENABLED: bool = False
    CONCISE_AND_FORMAT_CONTRACT_ENABLED: bool = False
    FAST_SUMMARY_ROUTING_ENABLED: bool = False
    FORMAT_QUALITY_FILTER_ENABLED: bool = False

    # Chat Modes & Scope Hardening (B1–B10; tất cả TẮT ở safe để giữ nguyên hành vi cũ)
    WORKSPACE_DOC_STATUS_CHECK_ENABLED: bool = False
    RETRIEVAL_FIRST_ENABLED: bool = False
    STRICT_ALLOW_EXTERNAL_ENABLED: bool = False
    SIMPLIFIED_SCOPE_ENABLED: bool = False
    TUTOR_MODE_CONTRACTS_ENABLED: bool = False
    TUTOR_MODE_ENFORCE: bool = False
    STREAM_LEAK_FILTER_ENABLED: bool = False
    SKIP_PLANNER_SIMPLE_CHAT_ENABLED: bool = False

    # Load & resource resilience limits (F1-F5)
    MAX_CONCURRENT_STREAMS_GLOBAL: int = 40
    MAX_CONCURRENT_STREAMS_PER_USER: int = 3
    OLLAMA_MAX_CONCURRENT_PER_MODEL: int = 1
    EXTERNAL_CALL_TIMEOUT_SECONDS: float = 45.0
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 300
    DB_STATEMENT_TIMEOUT_MS: int = 0

    # Security & Render Free Flags (tất cả mặc định TẮT ở safe để giữ nguyên hành vi cũ)
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"
    TRUST_PROXY_HEADERS: bool = False
    SECURITY_HEADERS_ENABLED: bool = False
    CSP_REPORT_ONLY: bool = True
    ALLOW_INSECURE_PRODUCTION: bool = False
    MAX_JSON_BODY_KB: int = 0  # S4: 0 = tắt; render_free = 2048
    MAX_JSON_BODY_KB_BACKUP: int = 20480  # trần riêng cho backup/restore
    AUTH_RATE_LIMIT_ENABLED: bool = False
    AUTH_MAX_ATTEMPTS_PER_WINDOW: int = 10
    AUTH_LOCKOUT_SECONDS: int = 300
    AUTH_RATE_LIMIT_REDIS: bool = True
    RATE_LIMIT_PER_MINUTE: int = 300
    METRICS_TOKEN: Optional[str] = None

    # Upload security & quotas (A3)
    UPLOAD_MAGIC_BYTES_CHECK: bool = False
    MAX_UPLOAD_PAGES: int = 200
    MAX_FILES_PER_USER: int = 200
    MAX_TOTAL_UPLOAD_MB_PER_USER: int = 500
    MAX_IMAGE_PIXELS: int = 25_000_000
    MAX_ZIP_UNCOMPRESSED_MB: int = 100
    MAX_ZIP_ENTRIES: int = 1000

    # AI usage quota (A6 — 0 = không giới hạn)
    DAILY_CHAT_LIMIT_PER_USER: int = 0
    QUOTA_TZ_OFFSET_HOURS: int = 7

    # Render Free resilience (B1-B7)
    MEMORY_GUARD_ENABLED: bool = False
    MEMORY_LIMIT_MB: int = 512
    MEMORY_REJECT_PERCENT: int = 85
    TASKS_INLINE: bool = False
    TASKS_INLINE_MAX_CONCURRENT: int = 1
    TASKS_INLINE_MAX_QUEUE: int = 5
    TASKS_INLINE_TIMEOUT_SECONDS: int = 120
    DISABLE_CHROMIUM_PDF: bool = False
    DISABLE_LOCAL_MODELS: bool = False

    # Storage abstraction (B5: local mặc định | s3 cho dịch vụ tương thích S3)
    STORAGE_BACKEND: Literal["local", "s3"] = "local"
    S3_BUCKET: Optional[str] = None
    S3_ENDPOINT_URL: Optional[str] = None
    S3_REGION: str = "auto"
    S3_ACCESS_KEY_ID: Optional[str] = None
    S3_SECRET_ACCESS_KEY: Optional[str] = None
    S3_PREFIX: str = "moon/"

    # BKT Default Parameters (giá trị khởi đầu, chưa hiệu chỉnh theo dữ liệu thật)
    BKT_P_INIT: float = 0.2
    BKT_LEARN: float = 0.15
    BKT_SLIP: float = 0.1
    BKT_GUESS_MCQ: float = 0.25
    BKT_GUESS_TRUE_FALSE: float = 0.5
    BKT_GUESS_OPEN: float = 0.1
    BKT_EXERCISE_PASS_SCORE: float = 6.0
    BKT_FLASHCARD_HARD_POLICY: Literal["skip", "wrong"] = "skip"
    BKT_MIN_ATTEMPTS_FOR_RECOMMENDATION: int = 3
    BKT_LABEL_MIN_SIM: float = 0.45
    BKT_LABEL_MARGIN: float = 0.02

    @model_validator(mode="after")
    def _apply_moon_profile(self) -> "Settings":
        """Áp dụng hồ sơ `MOON_PROFILE` cho các cờ KHÔNG được đặt tường minh trong .env/env."""
        if self.MOON_PROFILE == "safe":
            return self
        profiles = load_profile_definitions().get("profiles") or {}
        spec = profiles.get(self.MOON_PROFILE) or {}
        flags = spec.get("flags") or {}
        for key, entry in flags.items():
            if key in self.model_fields_set:
                continue
            if hasattr(self, key):
                val = entry["value"] if isinstance(entry, dict) and "value" in entry else entry
                object.__setattr__(self, key, val)
        return self

    model_config = SettingsConfigDict(
        env_file=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), ".env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()

