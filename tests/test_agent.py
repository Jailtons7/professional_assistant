from langchain_core.documents import Document
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import AIMessage, HumanMessage

from src.agent import (
    NO_CONTEXT_RESPONSE,
    NO_CONTEXT_RESPONSE_PT,
    ProfessionalAgent,
)


class FakeVectorStore:
    def __init__(self, scored_documents=None):
        self.scored_documents = scored_documents or []
        self.last_query = None
        self.last_k = None

    def similarity_search_with_relevance_scores(self, query, k):
        self.last_query = query
        self.last_k = k
        return self.scored_documents[:k]


class CapturingFakeChatModel(FakeListChatModel):
    seen_messages: list = []

    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen_messages.append(messages)
        return super()._stream(messages, stop=stop, run_manager=run_manager, **kwargs)

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen_messages.append(messages)
        return super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)


class FailingChatModel(FakeListChatModel):
    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        raise RuntimeError("Ollama unavailable")


def test_retrieve_filters_by_score_threshold_and_sorts():
    scored = [
        (
            Document(
                page_content="Low relevance chunk",
                metadata={"source": "context/resume-english.txt", "start_index": 100},
            ),
            0.22,
        ),
        (
            Document(
                page_content="Jailton works with Python and Django.",
                metadata={"source": "context/resume-english.txt", "start_index": 0},
            ),
            0.78,
        ),
        (
            Document(
                page_content="He has experience with PostgreSQL.",
                metadata={"source": "context/resume-english.txt", "start_index": 40},
            ),
            0.89,
        ),
    ]
    vector_store = FakeVectorStore(scored_documents=scored)
    llm = FakeListChatModel(responses=["Test response"])
    agent = ProfessionalAgent(
        vector_store=vector_store,
        llm=llm,
        top_k=3,
        score_threshold=0.35,
    )

    excerpts = agent.retrieve("What technologies does Jailton use?")

    assert len(excerpts) == 2
    assert excerpts[0].content == "He has experience with PostgreSQL."
    assert excerpts[0].score == 0.89
    assert excerpts[1].content == "Jailton works with Python and Django."
    assert vector_store.last_k == 3


def test_run_returns_fallback_when_all_matches_are_weak():
    scored = [
        (Document(page_content="Unrelated snippet"), 0.15),
    ]
    vector_store = FakeVectorStore(scored_documents=scored)
    llm = FakeListChatModel(responses=["This should not be called"])
    agent = ProfessionalAgent(
        vector_store=vector_store,
        llm=llm,
        score_threshold=0.4,
    )

    response = agent.run("Has Jailton worked at NASA?")

    assert response == NO_CONTEXT_RESPONSE


def test_portuguese_no_context_returns_portuguese_fallback():
    vector_store = FakeVectorStore()
    llm = FakeListChatModel(responses=["This should not be called"])
    agent = ProfessionalAgent(vector_store=vector_store, llm=llm)

    response = agent.run("Jailton trabalhou na NASA?")

    assert response == NO_CONTEXT_RESPONSE_PT


def test_stream_answer_yields_tokens_without_printing_to_stdout(capsys):
    scored = [
        (Document(page_content="Jailton is a Python developer."), 0.9),
    ]
    vector_store = FakeVectorStore(scored_documents=scored)
    llm = CapturingFakeChatModel(responses=["Jailton works with Python."])
    agent = ProfessionalAgent(vector_store=vector_store, llm=llm)

    history = [
        HumanMessage(content="Who is Jailton?"),
        AIMessage(content="He is a Back-End Software Developer."),
    ]
    excerpts, stream = agent.stream_answer_with_sources(
        question="Does Jailton work with Python?",
        history=history,
    )
    tokens = list(stream)

    assert len(excerpts) == 1
    assert "".join(tokens) == "Jailton works with Python."
    captured = capsys.readouterr()
    assert captured.out == ""
    assert any("Who is Jailton?" in str(msg.content) for msg in llm.seen_messages[0])


def test_generate_followup_parses_json_and_handles_null_or_failures():
    agent_valid = ProfessionalAgent(
        vector_store=FakeVectorStore(),
        llm=FakeListChatModel(responses=["ok"]),
        followup_llm=FakeListChatModel(
            responses=['{"suggested_question": "Would you like to hear about his PostgreSQL experience?"}']
        ),
    )
    suggestion = agent_valid.generate_followup(
        question="What languages does Jailton use?",
        context="Jailton uses Python, TypeScript, and PostgreSQL.",
        answer="He uses Python and TypeScript.",
    )
    assert suggestion == "Would you like to hear about his PostgreSQL experience?"

    agent_null = ProfessionalAgent(
        vector_store=FakeVectorStore(),
        llm=FakeListChatModel(responses=["ok"]),
        followup_llm=FakeListChatModel(responses=['{"suggested_question": null}']),
    )
    assert (
        agent_null.generate_followup("Who is he?", "Backend developer", "Backend dev.")
        is None
    )

    agent_empty_ctx = ProfessionalAgent(
        vector_store=FakeVectorStore(),
        llm=FakeListChatModel(responses=["ok"]),
        followup_llm=FakeListChatModel(responses=['{"suggested_question": "Ignored?"}']),
    )
    assert agent_empty_ctx.generate_followup("Who?", "", NO_CONTEXT_RESPONSE) is None

    agent_failing = ProfessionalAgent(
        vector_store=FakeVectorStore(),
        llm=FakeListChatModel(responses=["ok"]),
        followup_llm=FailingChatModel(responses=["unused"]),
    )
    assert agent_failing.generate_followup("Who?", "Context", "Answer") is None
