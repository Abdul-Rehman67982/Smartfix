"""
SmartFix AI — Configuration
Loads settings from environment variables / .env file.
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    """Read model, upload, and vector-search settings from the environment."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── App ──────────────────────────────────────────────────────────────────
    app_name: str = "SmartFix AI"
    debug: bool = False

    # ── Groq ─────────────────────────────────────────────────────────────────
    groq_api_key: str  # set via .env — never hardcode

    # Vision-capable model (multimodal)
    groq_vision_model: str = "qwen/qwen3.8-27b"

    # Text-only model (faster / cheaper for non-vision tasks)
    groq_text_model: str = "qwen/qwen3.8-27b"

    # Speech-to-text model
    groq_stt_model: str = "whisper-large-v3-turbo"
    max_audio_size_mb: float = 25.0

    # ── Service manual RAG ───────────────────────────────────────────────────
    database_url: str
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    vector_collection: str = "service_manuals"
    chunk_size: int = 1000
    chunk_overlap: int = 200
    rag_k: int = 4
    rag_fetch_k: int = 12
    rag_max_retries: int = 2
    rag_relevance_threshold: float = 0.18

    # ── Image limits ─────────────────────────────────────────────────────────
    max_image_size_mb: float = 10.0
    supported_image_types: list[str] = ["jpg", "jpeg", "png", "webp", "gif"]


# Single shared instance imported everywhere
settings = Settings()  # type: ignore[call-arg]
