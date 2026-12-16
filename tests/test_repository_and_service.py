from datetime import datetime, timedelta, timezone
import uuid

from langchain_core.documents import Document
from langchain_core.language_models.fake_chat_models import FakeListChatModel
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.agent import ProfessionalAgent
from src.db.models import Base
from src.db.repository import SessionRepository
from src.services.chat_service import (
    ChatService,
    SessionNotFoundOrExpiredError,
    build_langchain_history,
)


def make_sqlite_repo() -> SessionRepository:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    sf = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    return SessionRepository(sf)


class SimpleVectorStore:
    def similarity_search_with_relevance_scores(self, query, k):
        return [
            (
                Document(
                    page_content="Jailton has 7+ years of back-end experience with Python and PostgreSQL.",
                    metadata={"source": "context/resume-english.txt", "start_index": 0},
                ),
                0.85,
            )
        ]


def test_repository_session_expiry_cleanup_and_ordered_messages():
    repo = make_sqlite_repo()
    t0 = datetime(2026, 11, 29, 10, 0, tzinfo=timezone.utc)

    active = repo.create_session(ttl_hours=24, now=t0)
    expired = repo.create_session(ttl_hours=1, now=t0 - timedelta(hours=2))

    assert repo.get_active_session(active.id, now=t0) is not None
    assert repo.get_active_session(expired.id, now=t0) is None

    deleted = repo.delete_expired_sessions(now=t0)
    assert deleted == 1

    repo.append_turn_and_refresh(
        session_id=active.id,
        user_text="Who is Jailton?",
        assistant_text="A Back-End Software Developer.",
        sources=[{"content": "snippet", "score": 0.85, "source": "resume", "start_index": 0}],
        suggested_question="Ask about his Python skills?",
        ttl_hours=24,
        now=t0 + timedelta(hours=2),
    )
    repo.append_turn_and_refresh(
        session_id=active.id,
        user_text="What DBs does he know?",
        assistant_text="PostgreSQL and Redis.",
        sources=[],
        suggested_question=None,
        ttl_hours=24,
        now=t0 + timedelta(hours=3),
    )

    refreshed = repo.get_active_session(active.id, now=t0 + timedelta(hours=3))
    assert refreshed is not None
    assert refreshed.expires_at.replace(tzinfo=timezone.utc) == t0 + timedelta(hours=27)

    all_msgs = repo.get_messages(active.id)
    assert [m.role for m in all_msgs] == ["user", "assistant", "user", "assistant"]
    assert [m.sequence_index for m in all_msgs] == [0, 1, 2, 3]

    recent_two = repo.get_messages(active.id, limit=2)
    assert [m.content for m in recent_two] == [
        "What DBs does he know?",
        "PostgreSQL and Redis.",
    ]

    lc_history = build_langchain_history(all_msgs)
    assert len(lc_history) == 4
    assert lc_history[0].type == "human"
    assert lc_history[1].type == "ai"


def test_chat_service_rejects_missing_or_expired_session():
    repo = make_sqlite_repo()
    agent = ProfessionalAgent(
        vector_store=SimpleVectorStore(),
        llm=FakeListChatModel(responses=["Answer"]),
        followup_llm=FakeListChatModel(responses=['{"suggested_question": null}']),
    )
    service = ChatService(agent=agent, repository=repo, max_history_messages=4)

    with pytest.raises(SessionNotFoundOrExpiredError):
        service.prepare_turn(message="Hello", session_id=uuid.uuid4())
