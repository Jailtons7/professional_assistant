from dataclasses import dataclass
import logging
from typing import Any, Iterator
from uuid import UUID

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from src.agent import ProfessionalAgent
from src.db.models import ChatMessage
from src.db.repository import SessionRepository

logger = logging.getLogger(__name__)


class SessionNotFoundOrExpiredError(Exception):
    """Raised when a supplied session ID does not exist or has expired."""


@dataclass(frozen=True, slots=True)
class PreparedChatTurn:
    session_id: UUID
    question: str
    history: list[BaseMessage]


def build_langchain_history(messages: list[ChatMessage]) -> list[BaseMessage]:
    """Convert ordered persisted chat messages into LangChain message objects."""
    history: list[BaseMessage] = []
    for msg in messages:
        if msg.role == "user":
            history.append(HumanMessage(content=msg.content))
        elif msg.role == "assistant":
            history.append(AIMessage(content=msg.content))
    return history


class ChatService:
    """Application service orchestrating session lifecycle, RAG streaming, and persistence."""

    def __init__(
        self,
        agent: ProfessionalAgent,
        repository: SessionRepository,
        session_ttl_hours: int = 24,
        max_history_messages: int = 12,
    ):
        self.agent = agent
        self.repository = repository
        self.session_ttl_hours = session_ttl_hours
        self.max_history_messages = max_history_messages

    def prepare_turn(
        self,
        message: str,
        session_id: UUID | None = None,
    ) -> PreparedChatTurn:
        """Clean expired rows and load an existing session or create a new one."""
        self.repository.delete_expired_sessions()

        if session_id is None:
            session = self.repository.create_session(ttl_hours=self.session_ttl_hours)
            return PreparedChatTurn(
                session_id=session.id,
                question=message,
                history=[],
            )

        session = self.repository.get_active_session(session_id=session_id)
        if session is None:
            raise SessionNotFoundOrExpiredError(
                f"Session '{session_id}' was not found or has expired."
            )

        stored_messages = self.repository.get_messages(
            session_id=session.id,
            limit=self.max_history_messages,
        )
        history = build_langchain_history(stored_messages)
        return PreparedChatTurn(
            session_id=session.id,
            question=message,
            history=history,
        )

    def stream_turn(
        self,
        prepared: PreparedChatTurn,
    ) -> Iterator[tuple[str, dict[str, Any]]]:
        """Yield structured SSE event tuples: (event_name, payload_dict)."""
        session_id_str = str(prepared.session_id)
        yield ("start", {"session_id": session_id_str})

        try:
            excerpts, token_stream = self.agent.stream_answer_with_sources(
                question=prepared.question,
                history=prepared.history,
            )

            answer_chunks: list[str] = []
            for token in token_stream:
                answer_chunks.append(token)
                yield ("delta", {"text": token})

            full_answer = "".join(answer_chunks)
            serialized_sources = [excerpt.to_dict() for excerpt in excerpts]

            suggested_question: str | None = None
            if excerpts:
                context = "\n\n".join(excerpt.content for excerpt in excerpts)
                suggested_question = self.agent.generate_followup(
                    question=prepared.question,
                    context=context,
                    answer=full_answer,
                )

            self.repository.append_turn_and_refresh(
                session_id=prepared.session_id,
                user_text=prepared.question,
                assistant_text=full_answer,
                sources=serialized_sources,
                suggested_question=suggested_question,
                ttl_hours=self.session_ttl_hours,
            )

            yield (
                "complete",
                {
                    "session_id": session_id_str,
                    "suggested_question": suggested_question,
                    "sources": serialized_sources,
                },
            )
        except Exception as exc:
            logger.exception("Error while streaming chat turn for session %s: %s", session_id_str, exc)
            yield (
                "error",
                {
                    "code": "chat_stream_error",
                    "message": "Unable to generate a response right now. Please try again.",
                },
            )
