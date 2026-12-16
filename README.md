# Professional Assistant — Local Web Demo

A local RAG chatbot demo answering technical recruiters' questions about Jailton Silva's software engineering background using **Vue 3**, **FastAPI** (SSE streaming), **LangChain**, **Ollama**, **Chroma**, and **PostgreSQL** (24-hour temporary session history).

## Architecture

- **Ollama (host dependency)**: Runs locally outside Docker Compose for chat inference (`llama3.1`) and embeddings (`qwen3-embedding:4b`).
- **Chroma (`db/`)**: Vector index built from `context/resume-english.txt` (`python -m src.create_db`).
- **FastAPI (`src/api/`)**: Streams SSE responses (`start`, `delta`, `complete`, `error`), exposes `GET /api/health` and `POST /api/chat`, and runs post-answer follow-up generation.
- **PostgreSQL + Alembic (`src/db/`, `alembic/`)**: Persists temporary sessions and ordered messages with a sliding 24-hour idle TTL cleaned on startup and chat requests.
- **Vue 3 SPA (`frontend/`)**: Streams tokens in real time, displays source excerpts, renders clickable follow-up suggestions, and supports starting a new chat.
- **CLI (`main.py`)**: Uses the same refactored agent service layer for terminal testing.

---

## 1. Host Prerequisites (Ollama + Models)

Install [Ollama](https://ollama.com/) on your host machine and pull the required models:

```bash
ollama pull llama3.1
ollama pull qwen3-embedding:4b
```

If you run the API inside Docker Compose on **Linux / WSL2**, Ollama must listen beyond `127.0.0.1` so the `api` container can reach `http://host.docker.internal:11434`:

```bash
OLLAMA_HOST=0.0.0.0 ollama serve
```

(On macOS/Windows Desktop, Ollama Desktop or `OLLAMA_HOST=0.0.0.0` exposes `host.docker.internal:11434`.)

---

## 2. Build or Refresh the Chroma Knowledge Base

If `db/` is not already populated (or after updating `context/resume-english.txt`), run from the repository root:

```bash
python -m src.create_db
```

---

## 3. Run the Demo with Docker Compose

1. Optionally copy the example environment file:

   ```bash
   cp .env.example .env
   ```

2. Start PostgreSQL, FastAPI (runs `alembic upgrade head` automatically), and Vue:

   ```bash
   docker compose up --build
   ```

3. Open the chat UI at <http://localhost:5173>.
   - Health check: <http://localhost:8000/api/health>

---

## 4. Run Locally Without Docker (Development)

1. Start PostgreSQL (e.g., `docker compose up -d postgres`) and ensure `DATABASE_URL` in `.env` points to `localhost:5432`.
2. Apply migrations and start the API:

   ```bash
   alembic upgrade head
   uvicorn src.api.app:app --reload --port 8000
   ```

3. Start the Vue dev server:

   ```bash
   cd frontend
   npm install
   npm run dev
   ```

4. Open <http://localhost:5173>.

5. You can still run the CLI directly from the repository root:

   ```bash
   python main.py
   ```

---

## 5. Running Automated Tests

- **Backend unit & API tests**:

  ```bash
  pytest -v
  ```

- **Frontend unit & component tests**:

  ```bash
  cd frontend
  npm test -- --run
  npm run build
  ```

---

## Troubleshooting

- **API `/api/health` shows `"ollama": false` or chat fails with a stream error**:
  - Verify Ollama is running (`curl http://localhost:11434/api/tags`) and both `llama3.1` and `qwen3-embedding:4b` are pulled (`ollama list`).
  - Inside Docker on Linux/WSL2, make sure Ollama was started with `OLLAMA_HOST=0.0.0.0` and host firewall allows port `11434` from Docker bridge networks.
- **Every question returns the no-context fallback**:
  - Confirm `db/` exists and is non-empty, or rebuild it with `python -m src.create_db`.
  - Check `RETRIEVAL_SCORE_THRESHOLD` (default `0.35`); lowering it slightly (e.g., `0.25`) relaxes similarity filtering if your embedding scores sit lower.
- **Database connection refused**:
  - Confirm `postgres` is healthy (`docker compose ps`) and `DATABASE_URL` matches `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_DB`.
  - You can run the command `ip -4 addr show eth0` inside a linux terminal to see WSL2's IP after restarting WLS or Windows. Use this IP as POSTGRES_HOST if you want to connect tools like PGAdmin4.
- **Recreating `db`**:
  - Use the command `OLLAMA_BASE_URL=http://127.0.0.1:11434 python -m src.create_db` If you want to (re)create db and keeps getting erro `ConnectionError: Failed to connect to Ollama...`. You need to override `OLLAMA_BASE_URL` because in `.env` we set `OLLAMA_BASE_URL=http://host.docker.internal:11434` for docker container connections.
