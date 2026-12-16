from pathlib import Path

from langchain_chroma import Chroma
from langchain_community.document_loaders import TextLoader
from langchain_core.documents import Document
from langchain_ollama import OllamaEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.settings import Settings, get_settings


def load_documents(folder: Path) -> list[Document]:
    docs = []
    for file_path in sorted(folder.glob("*.txt")):
        docs.extend(TextLoader(file_path=file_path, encoding="utf-8").load())
    return docs


def create_chunks(documents: list[Document]) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=256,
        chunk_overlap=50,
        length_function=len,
        add_start_index=True,
    )
    return splitter.split_documents(documents=documents)


def vectorize_chunks(chunks: list[Document], settings: Settings | None = None):
    cfg = settings or get_settings()
    embeddings = OllamaEmbeddings(
        model=cfg.embedding_model,
        base_url=cfg.ollama_base_url,
    )
    return Chroma.from_documents(
        documents=chunks,
        embedding=embeddings,
        collection_name=cfg.collection_name,
        persist_directory=cfg.db_dir,
    )


def create_db(settings: Settings | None = None):
    cfg = settings or get_settings()
    documents = load_documents(folder=cfg.context_folder)
    chunks = create_chunks(documents=documents)
    db = vectorize_chunks(chunks=chunks, settings=cfg)
    print(f"Base criada com {db._collection.count()} chunks")


if __name__ == "__main__":
    create_db()
