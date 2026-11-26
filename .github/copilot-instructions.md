# Repository instructions

## Running the application

Select the existing `professional_assistant` Python environment (`ms-python.python:pyenv`) before running commands.

- Start the interactive assistant from the repository root with `PYTHONPATH=src python main.py`. Enter `sair` to exit.
- Build or refresh the local Chroma knowledge base from the repository root with `python src/create_db.py`. It loads `*.txt` files from `context/` and writes the database to `db/`.

There is no dependency manifest, configured test suite, or lint/build command in the repository. No individual test command is currently available.

## Architecture

This application answers questions about the professional profile using retrieval-augmented generation:

1. `src/create_db.py` loads UTF-8 text files from `context/`, splits them into 256-character chunks with 50-character overlap, embeds them with the configured Ollama embedding model, and persists them in the `knowledge_base` Chroma collection.
2. `src/agent.py` retrieves the three most relevant chunks for a question and streams the generated answer.
3. `src/prompts.py` combines the retrieved context and question, and defines the assistant's factuality, language-matching, and instruction-boundary behavior.
4. `main.py` provides the interactive terminal loop. `src/settings.py` centralizes the model names, collection, and relative paths.

The chat and embedding models are served through Ollama; Chroma stores the local vector database.

## Repository-specific conventions

- Run commands from the repository root: `CONTEXT_FOLDER` and `DB_DIR` are relative paths (`context/` and `db/`).
- The modules under `src/` use bare sibling imports such as `from settings import ...`; set `PYTHONPATH=src` when launching `main.py` from the root. The database builder can be run directly as `python src/create_db.py`.
- Knowledge-base source material is plain `.txt` files in `context/`, read as UTF-8. The assistant's prompt requires answers to stay grounded in the retrieved profile context; update the source material rather than hard-coding profile facts into the answering flow.
