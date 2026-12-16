import json
import logging
from typing import Any, Iterator

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse
import httpx

from src.api.schemas import ChatRequest, HealthResponse
from src.db.session import check_database_health
from src.services.chat_service import ChatService, SessionNotFoundOrExpiredError
from src.settings import Settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["chat"])


def format_sse(event: str, data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


def _check_vector_store_health(vector_store: Any) -> bool:
    if vector_store is None:
        return False
    try:
        collection = getattr(vector_store, "_collection", None)
        if collection is not None:
            collection.count()
        return True
    except Exception:
        return False


def _check_ollama_health(ollama_base_url: str) -> bool:
    try:
        response = httpx.get(
            f"{ollama_base_url.rstrip('/')}/api/tags",
            timeout=2.0,
        )
        return response.status_code == 200
    except Exception:
        return False


@router.get("/health", response_model=HealthResponse)
def health(request: Request) -> JSONResponse:
    breakpoint()
    settings: Settings = request.app.state.settings
    session_factory = getattr(request.app.state, "session_factory", None)
    agent = getattr(request.app.state, "agent", None)

    db_ok = getattr(request.app.state, "db_health_override", None)
    if db_ok is None:
        db_ok = (
            check_database_health(session_factory)
            if session_factory is not None
            else False
        )

    vector_ok = getattr(request.app.state, "vector_health_override", None)
    if vector_ok is None:
        vector_ok = _check_vector_store_health(
            getattr(agent, "vector_store", None)
        )

    ollama_ok = getattr(request.app.state, "ollama_health_override", None)
    if ollama_ok is None:
        ollama_ok = _check_ollama_health(settings.ollama_base_url)

    is_core_ready = bool(db_ok and vector_ok)
    status_value = "ok" if (is_core_ready and ollama_ok) else "degraded"
    body = HealthResponse(
        status=status_value,
        database=bool(db_ok),
        vector_store=bool(vector_ok),
        ollama=bool(ollama_ok),
    )
    return JSONResponse(
        status_code=200 if is_core_ready else 503,
        content=body.model_dump(),
    )


@router.post("/chat")
def chat(payload: ChatRequest, request: Request):
    chat_service: ChatService = request.app.state.chat_service

    try:
        prepared = chat_service.prepare_turn(
            message=payload.message,
            session_id=payload.session_id,
        )
    except SessionNotFoundOrExpiredError as exc:
        return JSONResponse(
            status_code=404,
            content={"detail": str(exc), "code": "session_expired"},
        )
    except Exception as exc:
        logger.exception("Failed to prepare chat turn: %s", exc)
        return JSONResponse(
            status_code=503,
            content={
                "detail": "Database is temporarily unavailable.",
                "code": "database_error",
            },
        )

    def event_stream() -> Iterator[str]:
        for event_name, event_data in chat_service.stream_turn(prepared):
            yield format_sse(event=event_name, data=event_data)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
