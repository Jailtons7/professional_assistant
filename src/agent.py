from langchain_chroma import Chroma
from langchain_ollama import OllamaEmbeddings, ChatOllama

from settings import EMBEDDING_MODEL, DB_DIR, COLLECTION_NAME, AGENT_MODEL
from prompts import prompt

embeddings = OllamaEmbeddings(model=EMBEDDING_MODEL)
db = Chroma(
    persist_directory=DB_DIR,
    embedding_function=embeddings,
    collection_name=COLLECTION_NAME
)

llm = ChatOllama(model=AGENT_MODEL, temperature=0.1)

def handle_agent(question: str) -> str:
    results = db.similarity_search_with_relevance_scores(query=question, k=3)
    context = "\n\n".join(
        doc.page_content
        for doc, score in results
    )
    context = "\n\n".join(doc.page_content for doc, score in results)
    chain = prompt | llm
    full_response = ""
    for chunk in chain.stream({"context": context, "question": question}):
        token = chunk.content
        print(token, end="", flush=True)
        full_response += token
    return full_response
