# 🔎 Deep Research Agent

A research assistant that answers questions using live web sources and cites them. It plans searches, reads the pages it finds, and streams an answer with clickable citations.

| Part | Built with |
| --- | --- |
| Frontend | React, TypeScript, Vite |
| REST API | FastAPI |
| Research workflow | LangGraph |
| Language model | Google Gemini through LangChain |
| Web search and page reading | An MCP server, using Tavily and Trafilatura |
| Database | PostgreSQL, with SQLAlchemy and Alembic |

## How it works

```text
React  --REST-->  FastAPI  -->  LangGraph workflow  --MCP-->  web_search, fetch_page
                     |                  |
                PostgreSQL       Gemini (LangChain)
```

1. **Plan:** Gemini turns your question, plus the recent conversation, into 2-4 search queries.
2. **Search:** the queries run at the same time, and duplicate URLs are dropped.
3. **Fetch:** the pages are downloaded and their text extracted.
4. **Select:** sources are ranked by search score and trimmed to a token budget.
5. **Answer:** Gemini writes an answer from those sources, with citations.

If the search finds nothing, the workflow skips straight to the answer step, which says so.

## Prerequisites

- Python 3.10 or newer
- Node.js 22.12 or newer
- A PostgreSQL database, local or hosted
- A **Gemini API key** from [Google AI Studio](https://aistudio.google.com/apikey)
- A **Tavily API key** from [Tavily](https://app.tavily.com)

## Setup

Each step starts from the project root.

### 1. Create a database

For a local PostgreSQL server:

```bash
sudo -u postgres createuser --pwprompt deep_research
sudo -u postgres createdb --owner deep_research deep_research
```

For a hosted database, copy its connection string instead.

### 2. Add your settings

```bash
cp .env.example .env
```

Fill in `GEMINI_API_KEY`, `TAVILY_API_KEY`, and `DATABASE_URL`. URLs starting with `postgres://` or `postgresql://` both work. Never commit `.env`.

### 3. Install the backend and create the tables

```bash
cd backend
python3 -m venv venv
source venv/bin/activate        # Windows PowerShell: venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
alembic upgrade head
```

`requirements.txt` alone is enough to run the app; `requirements-dev.txt` adds the test tools.

### 4. Install the frontend

```bash
cd frontend
npm ci
```

### 5. Import old chats (optional)

If you have a `session.db` from the SQLite version:

```bash
cd backend
python -m scripts.import_sqlite ../session.db
```

This copies the data into PostgreSQL. Imported chats don't appear in the sidebar, which lists only chats started in that browser.

## Run in development

Use two terminals, both starting from the project root.

```bash
cd backend
source venv/bin/activate
uvicorn app.main:app --reload
```

```bash
cd frontend
npm run dev
```

Open <http://localhost:5173>. The frontend forwards `/api` calls to the backend on port 8000. Interactive API docs are at <http://localhost:8000/docs>.

## Run a production build

FastAPI also serves the React app once it has been built. Build before starting the server:

```bash
cd frontend && npm run build
cd ../backend && source venv/bin/activate && alembic upgrade head && uvicorn app.main:app
```

Open <http://localhost:8000>.

The API has no login or rate limiting, and every question uses your Gemini and Tavily quota. Add both before exposing it to the internet.

To host the frontend separately, set `VITE_API_URL` when building it and `CORS_ORIGINS` on the backend.

## API

| Method and path | Purpose |
| --- | --- |
| `GET /api/health` | Check that the server is running |
| `POST /api/sessions` | Start a session |
| `GET /api/sessions/{id}/turns` | Saved questions, answers, and sources |
| `DELETE /api/sessions/{id}` | Delete a session and everything in it |
| `POST /api/sessions/{id}/research` | Ask a question; streams progress and the answer as one JSON object per line |

## Database changes

Edit `backend/app/db/models.py`, then create and apply a migration from `backend/`:

```bash
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
```

Review the generated file before applying it. `alembic downgrade -1` undoes the latest migration, including any data in columns or tables it created.

## MCP server

The backend starts the MCP server by itself for each question. To use the same `web_search` and `fetch_page` tools from another MCP client, have it run this command from `backend/`, using the Python in your virtual environment:

```bash
python -m app.mcp_server
```

## Tests

These use fake AI and search services and a temporary PostgreSQL server, so they need no keys and never touch your database.

```bash
cd backend && python -m pytest
cd frontend && npm test
```

Set `TEST_DATABASE_URL` to an empty database if the temporary server isn't available on your system.

## Run the evaluation

```bash
cd backend
python -m evaluation.harness
```

This runs a small set of questions (factual, multi-hop, comparison, conflicting sources, and more) and prints metrics such as keyword recall, citation coverage, and latency. Full results replace `backend/evaluation/results.json`. It makes real API calls and saves its sessions in your database.

### On every push

The GitHub workflow in `.github/workflows/evaluation.yml` runs the same evaluation on the latest commit of each push. It then commits a new JSON file to `backend/evaluation/history/` and updates the comparison table in that folder's `README.md`.

- **Setup:** in the GitHub repository, add `GEMINI_API_KEY` and `TAVILY_API_KEY` under **Settings > Secrets and variables > Actions**. To use a different model, add a `GEMINI_MODEL` variable there.
- **Before your next push:** run `git pull --rebase` to get the results commit.
- **To skip a run and save API quota:** put `[skip ci]` in the commit message.

## Project structure

```text
├── backend/
│   ├── app/
│   │   ├── main.py                # FastAPI entry point
│   │   ├── api/                   # REST routes and data models
│   │   ├── services/research.py   # Runs the workflow and saves the outcome
│   │   ├── agent/                 # LangGraph workflow, prompts, Gemini, MCP client
│   │   ├── mcp_server/            # MCP tools: web_search, fetch_page
│   │   ├── db/                    # Tables, connection, and queries
│   │   └── core/config.py         # Settings from environment variables
│   ├── migrations/                # Alembic migrations
│   ├── evaluation/                # Evaluation questions, metrics, and results for each push
│   ├── scripts/import_sqlite.py   # Copies old SQLite chats to PostgreSQL
│   └── tests/
├── frontend/src/
│   ├── api/                       # API client and stream parser
│   ├── components/                # UI components
│   ├── hooks/useResearch.ts       # Session and research state
│   └── lib/                       # Citations and the browser's session list
├── .env.example
└── PROJECT_PROGRESS.md
```

## Configuration

Optional settings in `.env`:

| Setting | Default | Purpose |
| --- | --- | --- |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model used for every step |
| `MAX_SEARCH_RESULTS` | `4` | Approximate number of search results per question |
| `MAX_CONTEXT_TOKENS` | `8000` | Token budget for source text |
| `SNIPPET_CHARS` | `1200` | Maximum characters taken from each source |
| `CORS_ORIGINS` | none | Allowed frontend origins when hosted separately |

## Troubleshooting

- **"Add … to .env, then restart the backend":** the named settings are empty. `.env` belongs in the project root.
- **"The database isn't available":** check `DATABASE_URL`, then run `alembic upgrade head`. The backend log has the full error.
- **"Research failed":** the backend log shows the cause, often an invalid API key or a used-up quota.
- **Gemini model not found:** Google has deprecated `gemini-2.5-flash`. Set `GEMINI_MODEL` to a current model from the [Gemini deprecations page](https://ai.google.dev/gemini-api/docs/deprecations).
- **"Can't reach the server" or a 500/502 error in the UI:** start the backend on port 8000.
- **`ModuleNotFoundError`:** activate the virtual environment, install the dependencies again, and run commands from `backend/`.
