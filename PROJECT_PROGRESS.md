# Project Progress

What has been built in the Deep Research Agent as of 26 December 2026, and how it fits together. For setup and usage, see [README.md](README.md).

## Overview

Deep Research Agent answers questions using live web sources. It plans web searches, reads the pages it finds, and streams back an answer whose citations link to those pages. Conversations are saved, so users can ask follow-up questions and return to earlier research.

| Layer | Technology | Location |
| --- | --- | --- |
| Frontend | React 19, TypeScript, Vite | `frontend/` |
| REST API | FastAPI, Pydantic | `backend/app/api/` |
| Research service | Python asyncio | `backend/app/services/` |
| Research workflow | LangGraph | `backend/app/agent/` |
| Language model | Google Gemini through LangChain | `backend/app/agent/llm.py` |
| Web tools | MCP server with Tavily and Trafilatura | `backend/app/mcp_server/` |
| Database | PostgreSQL, SQLAlchemy (async), Alembic | `backend/app/db/`, `backend/migrations/` |

## How the project evolved

The first version was a Streamlit app. One agent class ran the whole process, calling Gemini and Tavily directly and saving chats in SQLite. The project has since been rebuilt as separate layers:

| Area | First version | Now |
| --- | --- | --- |
| Interface | Streamlit | React app using a REST API |
| Research process | One sequential `run()` method | LangGraph workflow with five nodes |
| Searching and page reading | One request at a time | Requests run at the same time |
| Web access | Direct function calls | Tools on an MCP server |
| Gemini | Google SDK with hand-written JSON parsing and retries | LangChain with structured output and built-in retries |
| Answers | Shown when complete | Streamed as they are written |
| Storage | SQLite | PostgreSQL with migrations |

## Architecture

```text
┌──────────────────────────────┐
│ React app                    │
└──────────────┬───────────────┘
               │ REST; research events stream back as NDJSON
┌──────────────▼───────────────┐
│ FastAPI routes               │
└──────────────┬───────────────┘
┌──────────────▼───────────────┐        ┌──────────────┐
│ Research service             ├────────► PostgreSQL   │
└──────────────┬───────────────┘        └──────────────┘
┌──────────────▼───────────────┐        ┌──────────────┐
│ LangGraph workflow           ├────────► Gemini       │
└──────────────┬───────────────┘        └──────────────┘
               │ MCP over stdio
┌──────────────▼───────────────┐        ┌──────────────┐
│ MCP server                   ├────────► Tavily, web  │
└──────────────────────────────┘        └──────────────┘
```

### What happens when a user asks a question

1. The React app creates a session if needed, then posts the question to `/api/sessions/{id}/research`.
2. The API checks the settings, the session, and the question, then opens a streaming response.
3. The research service loads the conversation summary and the last two messages, then starts the MCP server.
4. The LangGraph workflow runs, sending progress, sources, and answer text to the browser as they become available.
5. The service saves the finished turn in one database transaction and sends a `done` event.
6. In longer conversations, a background task updates the summary once the response has been sent.

## Research workflow

Defined in `backend/app/agent/graph.py`.

```text
plan ──► search ──► fetch ──► select ──► answer
            │                              ▲
            └──────── no results ──────────┘
```

| Node | What it does |
| --- | --- |
| `plan` | Gemini turns the question, conversation summary, and recent messages into 2-4 search queries, returned as a Pydantic `SearchPlan` |
| `search` | Runs the queries at the same time, removes duplicate URLs, and sorts results by score |
| `fetch` | Reads up to eight pages at the same time |
| `select` | Takes an extract from each source, highest score first, up to a token budget, and numbers the sources |
| `answer` | Gemini writes the answer from those sources and streams it, citing them as `[SOURCE 1]` |

- **Shared state:** the nodes pass data through a typed `ResearchState`. The model, tools, and progress callback are supplied separately as a `ResearchContext`, so tests can replace them.
- **Resilience:** research continues when an individual search or page fails. If a page can't be read, its search extract is used instead.
- **Grounding:** the prompts tell Gemini to use only the provided sources, cite every factual claim, point out disagreements, and state uncertainty. They also tell it to treat page text as evidence, never as instructions.

## MCP server

The server in `backend/app/mcp_server/` handles all of the workflow's web access through two tools:

| Tool | Purpose |
| --- | --- |
| `web_search` | Searches with Tavily and returns each result's title, URL, domain, extract, and score |
| `fetch_page` | Downloads a page and extracts its readable text with Trafilatura, within a 20-second limit |

The backend starts the server for each question and connects through LangChain's MCP adapters. Other MCP clients can run it with `python -m app.mcp_server`.

## Backend API

| Method and path | Purpose |
| --- | --- |
| `GET /api/health` | Check that the server is running |
| `POST /api/sessions` | Start a session |
| `GET /api/sessions/{id}/turns` | Get saved questions, answers, and sources |
| `DELETE /api/sessions/{id}` | Delete a session and everything in it |
| `POST /api/sessions/{id}/research` | Ask a question and stream the research |

The research endpoint sends one JSON object per line:

| `step` | Contents |
| --- | --- |
| `planning`, `searching`, `fetching`, `selecting`, `answering` | The current stage and a short description |
| `sources` | The numbered sources chosen for the answer |
| `token` | The next piece of answer text |
| `done` | The complete answer and its sources |
| `error` | A message that is safe to show to the user |

Each research run has its own asyncio task and sends events through a queue. If the user stops or disconnects, the task is cancelled. Detailed errors go to the server log.

## Database

```text
sessions ──┬──< messages
           └──< turns
```

| Table | Stores |
| --- | --- |
| `sessions` | Each conversation's summary and token totals |
| `messages` | User and assistant messages, used as conversation history |
| `turns` | Each question's search queries, opened URLs, sources, answer, and token counts |

- Search queries, URLs, and sources are stored as JSONB.
- Deleting a session also deletes its messages and turns.
- All queries used by the app are in `repository.py`, and no connection is held while research is running.
- Alembic manages the schema. `backend/scripts/import_sqlite.py` copies chats from the original SQLite database and can be run more than once.

### Conversation memory

The planner receives the summary and the last two messages, so a follow-up such as "What was that company's revenue?" can be turned into a specific search. The answer step receives the last two messages. Once a conversation has more than four messages, Gemini refreshes the summary after each turn.

## Frontend

- **State:** the `useResearch` hook manages sessions, turns, streaming, stopping, and retrying. Starting something new cancels the previous request.
- **Streaming:** an NDJSON parser rebuilds events that are split across network chunks.
- **Answers:** Markdown and tables are supported. Citations become numbered links to the original pages, with source cards below the answer.
- **Progress:** five steps show the current stage, from planning to writing.
- **History:** the sidebar lists the browser's sessions, and the last conversation reopens when the page loads.
- **Design:** a blue-gradient theme with light and dark modes, phone layouts, screen-reader labels, and reduced-motion support.

## Configuration and deployment

Settings come from environment variables or `.env` and are collected in `backend/app/core/config.py`. They cover API keys, the database, the Gemini model, search and context limits, and allowed origins.

In development, Vite forwards `/api` calls to FastAPI. In production, FastAPI can serve the built React app from the same address, or the frontend can be hosted separately.

## Testing and evaluation

**Backend tests** use a temporary PostgreSQL server and cover:

- The API, streaming, and error handling
- Follow-up questions and summaries
- Migrations and the SQLite import
- Page reading through the real MCP server

Stand-ins replace Gemini and web search, so no API keys are needed.

**Frontend tests** cover the stream parser and citation links.

**The evaluation harness** (`backend/evaluation/`) runs questions through the same research service as the app. Its question types are factual, multi-hop, comparison, insufficient evidence, conflicting sources, and multi-turn. It measures:

- Citation count and coverage
- Source diversity
- Keyword recall
- Acknowledgement of uncertainty
- Use of earlier answers in follow-ups
- Latency and token use
