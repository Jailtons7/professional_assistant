from contextlib import asynccontextmanager
import logging
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.agent import create_agent
from src.api.routes import router
from src.db.repository import SessionRepository
from src.db.session import create_db_engine, create_session_factory
from src.services.chat_service import ChatService
from src.settings import Settings, get_settings

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    chat_service: ChatService | None = None,
    agent: Any = None,
    session_factory: Any = None,
) -> FastAPI:
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = cfg
        engine = None

        if chat_service is not None:
            app.state.chat_service = chat_service
            app.state.agent = agent or chat_service.agent
            app.state.session_factory = session_factory or chat_service.repository.session_factory
        else:
            engine = create_db_engine(cfg)
            sf = session_factory or create_session_factory(engine)
            repo = SessionRepository(sf)
            deleted = repo.delete_expired_sessions()
            if deleted:
                logger.info("Cleaned %s expired chat session(s) on startup.", deleted)

            resolved_agent = agent or create_agent(cfg)
            app.state.engine = engine
            app.state.session_factory = sf
            app.state.agent = resolved_agent
            app.state.chat_service = ChatService(
                agent=resolved_agent,
                repository=repo,
                session_ttl_hours=cfg.session_ttl_hours,
                max_history_messages=cfg.max_history_messages,
            )

        try:
            yield
        finally:
            if engine is not None:
                engine.dispose()

    app = FastAPI(
        title="Jailton Silva Professional Assistant API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


app = create_app()
