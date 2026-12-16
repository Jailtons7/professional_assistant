from datetime import datetime, timedelta, timezone
import json
import uuid

from fastapi.testclient import TestClient
from langchain_core.documents import Document
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.agent import ProfessionalAgent
from src.api.app import create_app
from src.db.models import Base
from src.db.repository import SessionRepository
from src.services.chat_service import ChatService
from src.settings import Settings


class FakeVectorStore:
    def __init__(self, docs=None):
        self.docs = docs if docs is not None else [
            (
                Document(
                    page_content="Jailton Silva is a Back-End Software Developer with 7+ years of experience.",
                    metadata={"source": "context/resume-english.txt", "start_index": 0},
                ),
                0.91,
            )
        ]

    def similarity_search_with_relevance_scores(self, query, k):
        return self.docs[:k]


class BrokenStreamModel(FakeListChatModel):
    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        raise RuntimeError("Model stream crashed")


def parse_sse_events(raw_body: str) -> list[tuple[str, dict]]:
    events = []
    for block in raw_body.strip().split("\n\n"):
        if not block.strip():
            continue
        event_name = None
        data_line = None
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_line = line.split(":", 1)[1].strip()
        if event_name and data_line is not None:
            events.append((event_name, json.loads(data_line)))
    return events


def build_test_app(llm=None, followup_llm=None, docs=None):
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    sf = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    repo = SessionRepository(sf)
    agent = ProfessionalAgent(
        vector_store=FakeVectorStore(docs=docs),
        llm=llm or FakeListChatModel(responses=["Jailton is a backend engineer.", "He uses Python and FastAPI."]),
        followup_llm=followup_llm
        or FakeListChatModel(
            responses=[
                '{"suggested_question": "Would you like to know about his Python frameworks?"}',
                '{"suggested_question": null}',
            ]
        ),
    )
    service = ChatService(agent=agent, repository=repo, session_ttl_hours=24, max_history_messages=12)
    app = create_app(settings=Settings(), chat_service=service, agent=agent, session_factory=sf)
    return app, repo


def test_health_endpoint_reports_ok_and_degraded():
    app, _ = build_test_app()
    with TestClient(app) as client:
        app.state.ollama_health_override = True
        ok_resp = client.get("/api/health")
        assert ok_resp.status_code == 200
        assert ok_resp.json() == {
            "status": "ok",
            "database": True,
            "vector_store": True,
            "ollama": True,
        }

        app.state.ollama_health_override = False
        degraded_resp = client.get("/api/health")
        assert degraded_resp.status_code == 200
        assert degraded_resp.json()["status"] == "degraded"

        app.state.db_health_override = False
        down_resp = client.get("/api/health")
        assert down_resp.status_code == 503


def test_chat_creates_session_streams_sse_and_reuses_history():
    app, repo = build_test_app()
    with TestClient(app) as client:
        first_resp = client.post("/api/chat", json={"message": "Who is Jailton Silva?"})
        assert first_resp.status_code == 200
        assert first_resp.headers["content-type"].startswith("text/event-stream")

        events = parse_sse_events(first_resp.text)
        assert events[0][0] == "start"
        session_id = events[0][1]["session_id"]
        delta_events = [e for e in events if e[0] == "delta"]
        assert len(delta_events) >= 1
        assert "".join(e[1]["text"] for e in delta_events) == "Jailton is a backend engineer."
        assert events[-1][0] == "complete"
        assert events[-1][1]["session_id"] == session_id
        assert events[-1][1]["suggested_question"] == "Would you like to know about his Python frameworks?"
        assert len(events[-1][1]["sources"]) == 1

        second_resp = client.post(
            "/api/chat",
            json={"session_id": session_id, "message": "What frameworks does he use?"},
        )
        assert second_resp.status_code == 200
        second_events = parse_sse_events(second_resp.text)
        assert second_events[0][1]["session_id"] == session_id
        assert second_events[-1][0] == "complete"
        assert second_events[-1][1]["suggested_question"] is None

        stored = repo.get_messages(uuid.UUID(session_id))
        assert len(stored) == 4


def test_chat_rejects_malformed_input_and_expired_sessions():
    app, repo = build_test_app()
    expired = repo.create_session(
        ttl_hours=1,
        now=datetime.now(timezone.utc) - timedelta(hours=5),
    )

    with TestClient(app) as client:
        blank_resp = client.post("/api/chat", json={"message": "   "})
        assert blank_resp.status_code == 422

        bad_uuid = client.post(
            "/api/chat",
            json={"session_id": "not-a-uuid", "message": "Hello"},
        )
        assert bad_uuid.status_code == 422

        expired_resp = client.post(
            "/api/chat",
            json={"session_id": str(expired.id), "message": "Hello"},
        )
        assert expired_resp.status_code == 404
        assert expired_resp.json()["code"] == "session_expired"


def test_chat_emits_error_event_on_model_failure_without_persisting_turn():
    app, repo = build_test_app(llm=BrokenStreamModel(responses=["unused"]))
    with TestClient(app) as client:
        resp = client.post("/api/chat", json={"message": "Who is Jailton?"})
        assert resp.status_code == 200
        events = parse_sse_events(resp.text)
        assert events[0][0] == "start"
        assert events[-1][0] == "error"
        assert events[-1][1]["code"] == "chat_stream_error"

        session_id = uuid.UUID(events[0][1]["session_id"])
        assert repo.get_messages(session_id) == []


def test_chat_returns_503_when_database_fails_on_prepare():
    app, _ = build_test_app()

    def broken_prepare(*args, **kwargs):
        raise RuntimeError("DB connection refused")

    with TestClient(app) as client:
        app.state.chat_service.prepare_turn = broken_prepare
        resp = client.post("/api/chat", json={"message": "Who is Jailton?"})
        assert resp.status_code == 503
        assert resp.json()["code"] == "database_error"


def test_chat_emits_error_when_database_fails_on_persist():
    app, repo = build_test_app()

    def broken_append(*args, **kwargs):
        raise RuntimeError("DB write failed")

    repo.append_turn_and_refresh = broken_append
    with TestClient(app) as client:
        resp = client.post("/api/chat", json={"message": "Who is Jailton?"})
        assert resp.status_code == 200
        events = parse_sse_events(resp.text)
        assert events[0][0] == "start"
        assert events[-1][0] == "error"
        assert events[-1][1]["code"] == "chat_stream_error"
