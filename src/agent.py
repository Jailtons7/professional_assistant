from langchain_chroma import Chroma
from langchain_ollama import OllamaEmbeddings, ChatOllama

from src.settings import EMBEDDING_MODEL, DB_DIR, COLLECTION_NAME, AGENT_MODEL
from src.prompts import prompt


NO_CONTEXT_RESPONSE = (
    "I don't have enough information to answer this question. "
    "Please contact Jailton Silva directly."
)

embeddings = OllamaEmbeddings(model=EMBEDDING_MODEL)
db = Chroma(
    persist_directory=DB_DIR,
    embedding_function=embeddings,
    collection_name=COLLECTION_NAME
)

llm = ChatOllama(model=AGENT_MODEL, temperature=0.1)

def get_context(question: str, k: int = 3) -> str:
    results = db.similarity_search_with_relevance_scores(query=question, k=k)
    return "\n\n".join(doc.page_content for doc, score in results)

def handle_agent(question: str) -> str:
    context = get_context(question=question)

    if not context.strip():
        return NO_CONTEXT_RESPONSE

    chain = prompt | llm
    full_response = ""
    for chunk in chain.stream({"context": context, "question": question}):
        token = chunk.content
        print(token, end="", flush=True)
        full_response += token
    return full_response
