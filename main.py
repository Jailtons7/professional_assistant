from src.agent import NO_CONTEXT_RESPONSE, create_agent


def main():
    agent = create_agent()
    print("=== Jailton Silva's Professional Assistant ===")
    print("=== Type 'sair' or 'exit' to end the conversation ===\n")
    while True:
        question = input("\nWhat would you like to know? ")
        if question.strip().lower() in {"sair", "exit", "quit"}:
            break

        response = agent.run(question=question)
        # Generated answers stream from the agent. The fallback is returned
        # without streaming, so print it here.
        if response == NO_CONTEXT_RESPONSE:
            print(response)

    print("It was great talking with you!")


if __name__ == "__main__":
    main()
