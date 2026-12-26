import json
import uuid

from sqlalchemy import create_engine, text

from app.core.config import settings


def new_session(client) -> str:
    response = client.post("/api/sessions")
    assert response.status_code == 201
    return response.json()["session_id"]


def ask(client, session_id, query):
    return client.post(f"/api/sessions/{session_id}/research", json={"query": query})


def events_of(response):
    return [json.loads(line) for line in response.text.splitlines()]


def query_db(sql, **params):
    engine = create_engine(settings.database_url)
    with engine.connect() as connection:
        rows = connection.execute(text(sql), params).all()
    engine.dispose()
    return rows


def test_research_streams_progress_then_saves_the_turn(client, llm, tools):
    session_id = new_session(client)
    events = events_of(ask(client, session_id, "Nvidia or AMD?"))

    steps = list(dict.fromkeys(e["step"] for e in events))
    assert steps == ["planning", "searching", "fetching", "selecting", "sources", "answering", "token", "done"]
    assert "".join(e["data"] for e in events if e["step"] == "token") == events[-1]["answer"]
    assert events[-1]["answer"] == "Nvidia leads [SOURCE 1]."

    turns = client.get(f"/api/sessions/{session_id}/turns").json()
    assert [t["query"] for t in turns] == ["Nvidia or AMD?"]
    assert turns[0]["sources"] == events[-1]["sources"]
    assert turns[0]["sources"][0]["domain"] == "semiwiki.com"


def test_follow_up_is_planned_with_the_earlier_messages(client, llm, tools):
    session_id = new_session(client)
    ask(client, session_id, "Who makes the M1 chip?")
    ask(client, session_id, "What was its revenue?")
    assert "Who makes the M1 chip?" not in llm.plan_prompts[0].split("User question:")[0]
    assert "Who makes the M1 chip?" in llm.plan_prompts[1]


def test_long_sessions_are_summarised_and_tokens_counted(client, llm, tools):
    session_id = new_session(client)
    for i in range(3):
        ask(client, session_id, f"Question {i}")
    rows = query_db("SELECT summary, total_tokens FROM sessions WHERE id = :id", id=session_id)
    assert rows[0] == ("They discussed chips.", 3 * 20 + 10)
    roles = query_db("SELECT role FROM messages WHERE session_id = :id ORDER BY id", id=session_id)
    assert [r[0] for r in roles] == ["user", "assistant"] * 3


def test_one_failed_search_does_not_stop_the_research(client, llm, tools):
    tools.failing_queries = {"ai chip sales"}
    assert events_of(ask(client, new_session(client), "Anything"))[-1]["step"] == "done"


def test_total_failure_is_reported_without_details_and_not_saved(client, llm, tools):
    tools.failing_queries = {"nvidia vs amd", "ai chip sales"}
    session_id = new_session(client)
    response = ask(client, session_id, "Anything")
    assert events_of(response)[-1]["step"] == "error"
    assert "secret detail" not in response.text
    assert client.get(f"/api/sessions/{session_id}/turns").json() == []


def test_no_results_skips_page_reading(client, llm, tools):
    tools.results = []
    events = events_of(ask(client, new_session(client), "Anything"))
    assert "fetching" not in [e["step"] for e in events]
    assert events[-1]["step"] == "done"
    assert "No sources were found." in llm.answer_messages[0][-1].content


def test_delete_removes_the_whole_session(client, llm, tools):
    session_id = new_session(client)
    ask(client, session_id, "Nvidia or AMD?")
    assert client.delete(f"/api/sessions/{session_id}").status_code == 204
    assert client.get(f"/api/sessions/{session_id}/turns").status_code == 404
    assert query_db("SELECT 1 FROM messages WHERE session_id = :id", id=session_id) == []


def test_bad_requests_are_rejected(client):
    assert ask(client, uuid.uuid4(), "Hello").status_code == 404
    assert ask(client, new_session(client), "   ").status_code == 422


def test_missing_settings_are_named(client, monkeypatch):
    monkeypatch.setattr(settings, "tavily_api_key", "")
    response = client.post("/api/sessions")
    assert response.status_code == 503
    assert "TAVILY_API_KEY" in response.json()["detail"]
