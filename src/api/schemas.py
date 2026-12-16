from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    session_id: UUID | None = None
    message: str = Field(..., min_length=1, max_length=4000)

    @field_validator("message")
    @classmethod
    def validate_non_blank_message(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Message cannot be empty or whitespace only.")
        return stripped


class SourceExcerptSchema(BaseModel):
    content: str
    score: float
    source: str | None = None
    start_index: int | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: bool
    vector_store: bool
    ollama: bool
