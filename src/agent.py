from langchain_chroma import Chroma
from langchain_ollama import OllamaEmbeddings, ChatOllama

from src.settings import EMBEDDING_MODEL, DB_DIR, COLLECTION_NAME, AGENT_MODEL
from src.prompts import prompt


NO_CONTEXT_RESPONSE = (
    "I am sorry, but I do not have enough information to answer that reliably. "
    "You are welcome to ask about another part of Jailton's background, or "
    "contact Jailton Silva directly."
)


class ProfessionalAgent:
    def __init__(self, vector_store, llm):
        self.vector_store = vector_store
        self.llm = llm

    def get_context(self, question: str, k: int = 3) -> str:
        results = self.vector_store.similarity_search_with_relevance_scores(query=question, k=k)
        return "\n\n".join(doc.page_content for doc, score in results)

    def run(self, question: str) -> str:
        context = self.get_context(question=question)

        if not context.strip():
            return NO_CONTEXT_RESPONSE

        chain = prompt | self.llm
        full_response = ""
        for chunk in chain.stream({"context": context, "question": question}):
            token = chunk.content
            print(token, end="", flush=True)
            full_response += token
        return full_response


def create_agent() -> ProfessionalAgent:
    embeddings = OllamaEmbeddings(model=EMBEDDING_MODEL)

    vector_store = Chroma(
        persist_directory=DB_DIR,
        embedding_function=embeddings,
        collection_name=COLLECTION_NAME
    )
    llm = ChatOllama(model=AGENT_MODEL, temperature=0.1)
    return ProfessionalAgent(vector_store=vector_store, llm=llm)
