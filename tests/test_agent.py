import pytest

from src.agent import get_context

@pytest.mark.parametrize(
    "question, expected_keywords",
    [
        (
            "What programming languages does Jailton use?",
            ["python", "javascript"],
        ),
        (
            "Which backed frameworks does Jailton know?",
            ["django", "django rest framework"],
        ),
        (
            "What experiences does Jailton have with architecture?",
            ["distributed systems", "monolithic"],
        ),
    ],
)
def test_retrieval_returns_relevant_information(
    question, expected_keywords
):
    context = get_context(question=question)
    assert context.strip(), f"No context retrieved for question: {question}"
    
    normalized_context = context.lower()

    for keyword in expected_keywords:
        assert keyword.lower() in normalized_context, (
            f"Expected '{keyword} in retrieved context."
            f"Question: {question}\n"
            f"Retrieved context:\n{context}"
        )
