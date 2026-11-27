import pytest

from langchain_core.documents import Document
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from src.agent import ProfessionalAgent, NO_CONTEXT_RESPONSE


class FakeVectorStore:
    def __init__(self, documents=None):
        self.documents = documents or []
        self.last_query = None
        self.last_k = None

    def similarity_search_with_relevance_scores(self, query, k):
        self.last_query = query
        self.last_k = k

        return [
            (doc, 0.9)
            for doc in self.documents[:k]
        ]


def test_retrieve_context_returns_documents():
    documents = [
        Document(page_content="Jailton works with Python and Django."),
        Document(page_content="He has experience with PostgreSQL."),
    ]

    vector_store = FakeVectorStore(documents=documents)
    llm = FakeListChatModel(responses=["Test response"])

    agent = ProfessionalAgent(
        vector_store=vector_store,
        llm=llm,
    )

    context = agent.get_context(
        question="What technologies does Jailton use?"
    )

    assert "Python and Django" in context
    assert "PostgreSQL" in context
    assert vector_store.last_k == 3


def test_run_returns_fallback_when_context_is_empty():
    vector_store = FakeVectorStore()
    llm = FakeListChatModel(responses=["This should not be called"])

    agent = ProfessionalAgent(
        vector_store=vector_store,
        llm=llm,
    )

    response = agent.run("Has Jailton worked at NASA?")

    assert response == NO_CONTEXT_RESPONSE


def test_run_generates_response_when_context_exists(capsys):
    documents = [
        Document(page_content="Jailton is a Python developer.")
    ]

    vector_store = FakeVectorStore(documents=documents)
    llm = FakeListChatModel(
        responses=["Jailton works with Python."]
    )

    agent = ProfessionalAgent(
        vector_store=vector_store,
        llm=llm,
    )

    response = agent.run("Does Jailton work with Python?")

    assert response == "Jailton works with Python."

    captured = capsys.readouterr()
    assert "Jailton works with Python." in captured.out


def test_agent_returns_fallback_when_context_is_empty():
    vector_store = FakeVectorStore()
    llm = FakeListChatModel(responses=["This should not be called"])
    agent = ProfessionalAgent(vector_store=vector_store, llm=llm)
    response = agent.run("Has Jailton worked at NASA?")
    assert response == NO_CONTEXT_RESPONSE
