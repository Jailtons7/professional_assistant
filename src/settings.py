from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    context_folder: Path = Field(default=Path("context"))
    agent_model: str = Field(default="llama3.1")
    embedding_model: str = Field(default="qwen3-embedding:4b")
    ollama_base_url: str = Field(default="http://localhost:11434")
    agent_temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    followup_temperature: float = Field(default=0.1, ge=0.0, le=2.0)

    db_dir: str = Field(default="db")
    collection_name: str = Field(default="knowledge_base")
    retrieval_top_k: int = Field(default=3, ge=1, le=20)
    retrieval_score_threshold: float = Field(default=0.35, ge=0.0, le=1.0)

    database_url: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5432/professional_assistant"
    )
    session_ttl_hours: int = Field(default=24, ge=1)
    max_history_messages: int = Field(default=12, ge=0)

    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8080",
            "http://127.0.0.1:8080",
        ]
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


_defaults = get_settings()
CONTEXT_FOLDER = _defaults.context_folder
AGENT_MODEL = _defaults.agent_model
DB_DIR = _defaults.db_dir
EMBEDDING_MODEL = _defaults.embedding_model
COLLECTION_NAME = _defaults.collection_name
