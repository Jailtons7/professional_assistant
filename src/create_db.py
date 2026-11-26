from pathlib import Path

from langchain_chroma import Chroma
from langchain_community.document_loaders import TextLoader
from langchain_core.documents import Document
from langchain_ollama import OllamaEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

from settings import CONTEXT_FOLDER, DB_DIR, EMBEDDING_MODEL, COLLECTION_NAME


def load_documents(folder: Path) -> list[Document]:
    docs = []
    for f in folder.glob("*.txt"):
        docs.extend(TextLoader(file_path=f, encoding="utf-8").load())
    return docs


def create_chunks(documents: list[Document]) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=256,
        chunk_overlap=50,
        length_function=len,
        add_start_index=True
    )
    return splitter.split_documents(documents=documents)


def vectorize_chunks(chunks):
    embeddings = OllamaEmbeddings(model=EMBEDDING_MODEL)
    return Chroma.from_documents(
        documents=chunks,
        embedding=embeddings,
        collection_name=COLLECTION_NAME,
        persist_directory=DB_DIR
    )


def create_db():
    documents = load_documents(folder=CONTEXT_FOLDER)
    chunks = create_chunks(documents=documents)
    db = vectorize_chunks(chunks=chunks)
    print(f"Base criada com {db._collection.count()} chunks")


if __name__ == "__main__":
    create_db()
