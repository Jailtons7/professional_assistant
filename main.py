from src.agent import handle_agent

if __name__ == "__main__":
    print("=== Agente Profissional de Jailton Silva ===")
    print("=== Digite 'sair' para encerrar a conversa ===\n")
    while True:
        question = input("\nO que você deseja saber hoje? ")
        if question.lower() == "sair":
            break
        handle_agent(question=question)
    print("Foi ótimo falar com você!")
