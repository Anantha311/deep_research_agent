# 🔎 Deep Research Agent

A research assistant that answers questions using live web sources and cites them. It plans search queries with Google Gemini, searches the web with Tavily, reads the pages it finds, and writes an answer based on that content. Chats run in a Streamlit UI and are saved in a local SQLite database, so follow-up questions keep their context.

## How it works

1. **Plan:** Gemini turns your question into 2–4 search queries.
2. **Search:** Tavily runs each query and duplicate URLs are dropped.
3. **Fetch:** Trafilatura downloads the pages and extracts their text.
4. **Select:** Snippets are ranked by search score and trimmed to an 8,000-token budget.
5. **Answer:** Gemini answers from those snippets, with citations.

## Prerequisites

- Python 3.10 or newer (developed on 3.10)
- Git
- A **Gemini API key** from [Google AI Studio](https://aistudio.google.com/apikey)
- A **Tavily API key** from [Tavily](https://app.tavily.com)

No GPU is needed; the models run through APIs.

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/<your-username>/deep-research-agent.git
cd deep-research-agent
```

### 2. Create and activate a virtual environment

Linux / macOS:

```bash
python3 -m venv venv
source venv/bin/activate
```

Windows (PowerShell):

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
```

### 3. Install the dependencies

```bash
pip install streamlit google-genai tavily-python trafilatura tiktoken python-dotenv requests tzdata
```

These are the only packages the app needs. `requirements.txt` is a full, pinned snapshot of the Linux development environment. It also includes large CUDA and PyTorch packages that the app does not use, and some of them do not install on macOS or Windows.

### 4. Add your API keys

Create a file named `.env` in the project root:

```env
GEMINI_API_KEY=your_gemini_api_key
TAVILY_API_KEY=your_tavily_api_key
```

Never commit this file or share your keys.

## Run the app

From the project root:

```bash
streamlit run ui/app.py
```

Open <http://localhost:8501> and ask a question. Use **New Session** in the sidebar to start a fresh conversation. `session.db` is created automatically if it does not exist.

## Run the evaluation

```bash
python evaluation/harness.py
```

This runs a small set of questions (factual, multi-hop, comparison, conflicting sources, and more) and prints metrics such as keyword recall, citation coverage, and latency. Full results are written to `eval/results.json`. It makes real API calls, so it uses your Gemini and Tavily quota.

## Project structure

```text
├── agent/research_agent.py      # Plan, search, fetch, select, answer pipeline
├── retrieval/
│   ├── tavily_client.py         # Tavily web search
│   └── page_fetcher.py          # Page download and text extraction
├── memory/store.py              # SQLite storage for sessions, messages, and turns
├── ui/app.py                    # Streamlit chat interface
├── evaluation/harness.py        # Evaluation questions and metrics
├── eval/results.json            # Latest evaluation output
└── requirements.txt             # Pinned development environment
```

## Configuration

These are set in `DeepResearchAgent` in `agent/research_agent.py`:

| Setting | Default | Purpose |
| --- | --- | --- |
| `self.model` | `gemini-2.5-flash` | Gemini model used for every step |
| `self.MAX_CONTEXT_TOKENS` | `8000` | Token budget for source snippets |
| `self.SNIPPET_CHARS` | `1200` | Maximum characters taken from each source |
| `max_search_results` (argument of `run`) | `4` | Approximate number of search results per question |

## Troubleshooting

- **Missing or invalid API key:** check that `.env` is in the project root and the variable names match exactly, then restart the app.
- **`Gemini overloaded. Retrying...`:** Gemini returned a 503. The agent retries up to 5 times with increasing waits.
- **Gemini model not found:** Google has deprecated `gemini-2.5-flash`. Set `self.model` to a current model from the [Gemini deprecations page](https://ai.google.dev/gemini-api/docs/deprecations).
- **`ModuleNotFoundError`:** activate the virtual environment and install the dependencies again.
