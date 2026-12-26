import json
import os
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, AIMessageChunk

from app.core.config import BACKEND_DIR, normalize_database_url, settings
from app.services import research

FIXTURE = Path(__file__).parent / "fixtures" / "sample_search_results.json"
USAGE = {"input_tokens": 6, "output_tokens": 4, "total_tokens": 10}


@pytest.fixture(scope="session", autouse=True)
def database(tmp_path_factory):
    """Migrate an empty PostgreSQL database: TEST_DATABASE_URL, or a temporary server.

    The app's own DATABASE_URL is never used, so tests can't touch real chats.
    """
    if url := os.getenv("TEST_DATABASE_URL"):
        server = None
    else:
        import pgserver

        server = pgserver.get_server(tmp_path_factory.mktemp("postgres"))
        url = server.get_uri()

    settings.database_url = normalize_database_url(url)
    settings.gemini_api_key = settings.tavily_api_key = "test"
    command.upgrade(Config(BACKEND_DIR / "alembic.ini"), "head")
    yield
    if server:
        server.cleanup()


@pytest.fixture
def client():
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


class FakeLLM:
    """Stands in for Gemini and records the prompts it receives."""

    def __init__(self):
        self.plan_prompts = []
        self.answer_messages = []

    def with_structured_output(self, schema, include_raw):
        return FakePlanner(self, schema)

    async def astream(self, messages):
        self.answer_messages.append(messages)
        yield AIMessageChunk("Nvidia leads ")
        yield AIMessageChunk("[SOURCE 1].", usage_metadata=USAGE)

    async def ainvoke(self, prompt):
        return AIMessage("They discussed chips.", usage_metadata=USAGE)


class FakePlanner:
    def __init__(self, llm, schema):
        self.llm, self.schema = llm, schema

    async def ainvoke(self, prompt):
        self.llm.plan_prompts.append(prompt)
        parsed = self.schema(queries=["nvidia vs amd", "ai chip sales"])
        return {"raw": AIMessage("", usage_metadata=USAGE), "parsed": parsed}


class FakeTools:
    def __init__(self):
        self.results = [
            {"title": r["title"], "url": r["url"], "domain": r["url"].split("/")[2], "snippet": r["content"], "score": 0.5}
            for r in json.loads(FIXTURE.read_text())
        ]
        self.failing_queries = set()
        self.fetched = []

    async def search(self, query, max_results):
        if query in self.failing_queries:
            raise RuntimeError("secret detail")
        return self.results

    async def fetch(self, url):
        self.fetched.append(url)
        return None


@pytest.fixture
def llm(monkeypatch):
    fake = FakeLLM()
    monkeypatch.setattr(research, "get_llm", lambda: fake)
    return fake


@pytest.fixture
def tools(monkeypatch):
    fake = FakeTools()

    @asynccontextmanager
    async def open_fake_tools():
        yield fake

    monkeypatch.setattr(research, "open_research_tools", open_fake_tools)
    return fake
