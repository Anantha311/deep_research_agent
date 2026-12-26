import asyncio
import sqlite3
import uuid

import pytest
from alembic import command
from alembic.config import Config

from app.core.config import BACKEND_DIR, normalize_database_url
from app.db import repository
from app.db.engine import close_engine, db_session
from scripts.import_sqlite import import_sessions


def test_migrations_match_the_models():
    command.check(Config(BACKEND_DIR / "alembic.ini"))


@pytest.mark.parametrize("prefix", ["postgres://", "postgresql://", "postgresql+psycopg://"])
def test_common_database_urls_are_accepted(prefix):
    assert normalize_database_url(prefix + "u:p@host/db") == "postgresql+psycopg://u:p@host/db"


def test_sqlite_import_runs_once(tmp_path):
    session_id, now = str(uuid.uuid4()), "2026-05-21T10:00:00+05:30"
    path = tmp_path / "session.db"
    old = sqlite3.connect(path)
    old.executescript("""
        CREATE TABLE sessions (session_id TEXT, created_at TEXT, summary TEXT, total_planning_tokens INTEGER,
            total_answer_tokens INTEGER, total_tokens INTEGER);
        CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, role TEXT, content TEXT, timestamp TEXT,
            total_tokens INTEGER);
        CREATE TABLE turns (turn_id TEXT, session_id TEXT, query TEXT, search_queries TEXT, urls_opened TEXT,
            snippets_selected TEXT, final_answer TEXT, timestamp TEXT, planning_tokens INTEGER,
            answer_tokens INTEGER, total_tokens INTEGER);
    """)
    old.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?)", (session_id, now, "", 1, 2, 3))
    old.execute("INSERT INTO messages VALUES (1,?,?,?,?,?)", (session_id, "user", "Q", now, 1))
    old.execute(
        "INSERT INTO turns VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (str(uuid.uuid4()), session_id, "Q", '["q"]', "[]", '["https://a.com/x"]', "A", now, 1, 2, 3),
    )
    old.commit()
    old.close()

    async def turns():
        async with db_session() as db:
            found = await repository.list_turns(db, uuid.UUID(session_id))
        await close_engine()
        return found

    assert asyncio.run(import_sessions(path)) == (1, 0)
    assert asyncio.run(import_sessions(path)) == (0, 1)
    saved = asyncio.run(turns())
    assert [(t.query, t.final_answer, t.sources[0]["domain"]) for t in saved] == [("Q", "A", "a.com")]
