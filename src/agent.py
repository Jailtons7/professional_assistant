from dataclasses import dataclass
import json
import logging
import re
from typing import Any, Iterator, Sequence

from langchain_chroma import Chroma
from langchain_core.messages import BaseMessage
from langchain_ollama import ChatOllama, OllamaEmbeddings

from src.prompts import followup_prompt, prompt
from src.settings import Settings, get_settings

logger = logging.getLogger(__name__)

NO_CONTEXT_RESPONSE = (
    "I am sorry, but I do not have enough information to answer that reliably. "
    "You are welcome to ask about another part of Jailton's background, or "
    "contact Jailton Silva directly."
)

NO_CONTEXT_RESPONSE_PT = (
    "Desculpe, mas não tenho informações suficientes para responder a isso com segurança. "
    "Fique à vontade para perguntar sobre outra parte da trajetória do Jailton ou "
    "entrar em contato diretamente com Jailton Silva."
)

_PORTUGUESE_HINT_RE = re.compile(
    r"\b(quem|qual|quais|como|onde|quando|por que|porque|sobre|experi[eê]ncia|"
    r"trabalhou|trabalha|habilidades|tecnologias|forma[çc][aã]o|projetos|"
    r"voc[eê]|ele|j[aá]|tem|fale|conte|queria|saber)\b|[ãõçáéíóúâêô]",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class SourceExcerpt:
    content: str
    score: float
    source: str | None = None
    start_index: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "content": self.content,
            "score": round(float(self.score), 4),
            "source": self.source,
            "start_index": self.start_index,
        }


def get_no_context_response(question: str) -> str:
    """Return a deterministic fallback message matched to English or Portuguese."""
    if _PORTUGUESE_HINT_RE.search(question):
        return NO_CONTEXT_RESPONSE_PT
    return NO_CONTEXT_RESPONSE


def _extract_chunk_text(chunk: Any) -> str:
    content = getattr(chunk, "content", chunk)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "".join(parts)
    return str(content) if content is not None else ""


def _parse_followup_json(raw_text: str) -> str | None:
    text = raw_text.strip()
    if not text:
        return None

    # Strip optional markdown code fences before extracting the JSON payload.
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence_match:
        text = fence_match.group(1)
    elif not text.startswith("{"):
        brace_match = re.search(r"\{.*\}", text, re.DOTALL)
        if brace_match:
            text = brace_match.group(0)

    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return None

    if not isinstance(payload, dict):
        return None

    suggestion = payload.get("suggested_question")
    if not isinstance(suggestion, str):
        return None

    cleaned = " ".join(suggestion.split()).strip()
    if not cleaned or cleaned.lower() in {"null", "none", "n/a"}:
        return None
    if len(cleaned) > 240:
        return None
    return cleaned


class ProfessionalAgent:
    """RAG assistant over Jailton Silva's professional profile without stdout side effects."""

    def __init__(
        self,
        vector_store: Any,
        llm: Any,
        followup_llm: Any = None,
        top_k: int = 3,
        score_threshold: float = 0.35,
    ):
        self.vector_store = vector_store
        self.llm = llm
        self.followup_llm = followup_llm
        self.top_k = top_k
        self.score_threshold = score_threshold

    def retrieve(self, question: str, k: int | None = None) -> list[SourceExcerpt]:
        """Retrieve profile chunks meeting the configured relevance score threshold."""
        limit = k if k is not None else self.top_k
        results = self.vector_store.similarity_search_with_relevance_scores(
            query=question,
            k=limit,
        )

        excerpts: list[SourceExcerpt] = []
        for doc, score in results:
            numeric_score = float(score)
            if numeric_score < self.score_threshold:
                continue
            content = (doc.page_content or "").strip()
            if not content:
                continue
            metadata = getattr(doc, "metadata", None) or {}
            raw_start = metadata.get("start_index")
            start_index = int(raw_start) if isinstance(raw_start, int) else None
            excerpts.append(
                SourceExcerpt(
                    content=content,
                    score=numeric_score,
                    source=metadata.get("source"),
                    start_index=start_index,
                )
            )

        excerpts.sort(key=lambda item: item.score, reverse=True)
        return excerpts

    def get_context(self, question: str, k: int | None = None) -> str:
        """Return filtered retrieved context concatenated as plain text."""
        excerpts = self.retrieve(question=question, k=k)
        return "\n\n".join(excerpt.content for excerpt in excerpts)

    def stream_answer_with_sources(
        self,
        question: str,
        history: Sequence[BaseMessage] = (),
        k: int | None = None,
    ) -> tuple[list[SourceExcerpt], Iterator[str]]:
        """Retrieve sources and return a token iterator without printing to stdout."""
        excerpts = self.retrieve(question=question, k=k)
        context = "\n\n".join(excerpt.content for excerpt in excerpts)

        if not context.strip():
            fallback = get_no_context_response(question)
            return [], iter((fallback,))

        chain = prompt | self.llm

        def _token_generator() -> Iterator[str]:
            for chunk in chain.stream(
                {
                    "context": context,
                    "history": list(history),
                    "question": question,
                }
            ):
                token = _extract_chunk_text(chunk)
                if token:
                    yield token

        return excerpts, _token_generator()

    def stream_answer(
        self,
        question: str,
        history: Sequence[BaseMessage] = (),
        k: int | None = None,
    ) -> Iterator[str]:
        """Yield answer tokens for a question and optional conversation history."""
        _, token_stream = self.stream_answer_with_sources(
            question=question,
            history=history,
            k=k,
        )
        return token_stream

    def generate_followup(
        self,
        question: str,
        context: str,
        answer: str,
    ) -> str | None:
        """Generate at most one grounded follow-up question, or None when unsupported."""
        if not context.strip() or not answer.strip() or self.followup_llm is None:
            return None

        chain = followup_prompt | self.followup_llm
        try:
            response = chain.invoke(
                {
                    "context": context,
                    "question": question,
                    "answer": answer,
                }
            )
            raw_text = _extract_chunk_text(response)
            return _parse_followup_json(raw_text)
        except Exception as exc:
            logger.warning("Follow-up suggestion generation failed: %s", exc)
            return None

    def run(self, question: str, history: Sequence[BaseMessage] = ()) -> str:
        """Collect streamed tokens into a full answer string without printing."""
        return "".join(self.stream_answer(question=question, history=history))


def create_agent(settings: Settings | None = None) -> ProfessionalAgent:
    """Build a ProfessionalAgent wired to Chroma and Ollama from settings."""
    cfg = settings or get_settings()

    embeddings = OllamaEmbeddings(
        model=cfg.embedding_model,
        base_url=cfg.ollama_base_url,
    )
    vector_store = Chroma(
        persist_directory=cfg.db_dir,
        embedding_function=embeddings,
        collection_name=cfg.collection_name,
    )
    llm = ChatOllama(
        model=cfg.agent_model,
        base_url=cfg.ollama_base_url,
        temperature=cfg.agent_temperature,
    )
    followup_llm = ChatOllama(
        model=cfg.agent_model,
        base_url=cfg.ollama_base_url,
        temperature=cfg.followup_temperature,
        format="json",
    )
    return ProfessionalAgent(
        vector_store=vector_store,
        llm=llm,
        followup_llm=followup_llm,
        top_k=cfg.retrieval_top_k,
        score_threshold=cfg.retrieval_score_threshold,
    )
