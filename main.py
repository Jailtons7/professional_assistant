from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from src.agent import create_agent
from src.settings import get_settings


def main():
    settings = get_settings()
    agent = create_agent(settings=settings)
    history: list[BaseMessage] = []

    print("=== Jailton Silva's Professional Assistant ===")
    print("=== Type 'sair' or 'exit' to end the conversation ===\n")

    while True:
        question = input("\nWhat would you like to know? ").strip()
        if not question:
            continue
        if question.lower() in {"sair", "exit", "quit"}:
            break

        excerpts, token_stream = agent.stream_answer_with_sources(
            question=question,
            history=history[-settings.max_history_messages:],
        )

        chunks: list[str] = []
        for token in token_stream:
            print(token, end="", flush=True)
            chunks.append(token)
        print()

        full_answer = "".join(chunks)
        if excerpts and full_answer:
            context = "\n\n".join(excerpt.content for excerpt in excerpts)
            suggestion = agent.generate_followup(
                question=question,
                context=context,
                answer=full_answer,
            )
            if suggestion:
                print(f"\nSuggested follow-up: {suggestion}")

        history.extend([
            HumanMessage(content=question),
            AIMessage(content=full_answer),
        ])

    print("It was great talking with you!")


if __name__ == "__main__":
    main()
