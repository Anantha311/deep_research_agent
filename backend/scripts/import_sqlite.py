"""Copy chats from the old SQLite database into PostgreSQL.

Run once from backend/, after `alembic upgrade head`:
    python -m scripts.import_sqlite ../session.db
Sessions already in PostgreSQL are skipped, so it is safe to run again.
"""
import argparse
import asyncio
import json
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from app.db.engine import close_engine, db_session
from app.db.models import Message, ResearchSession, Turn


def _source(url: str) -> dict[str, str]:
    """SQLite stored only source URLs, so the domain stands in for the title."""
    domain = urlparse(url).netloc
    return {"title": domain, "url": url, "domain": domain}


async def import_sessions(path: Path) -> tuple[int, int]:
    # Read-only mode also refuses to create a new file when the path is wrong.
    old = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    old.row_factory = sqlite3.Row
    imported = skipped = 0
    try:
        async with db_session() as db, db.begin():
            for s in old.execute("SELECT * FROM sessions ORDER BY rowid").fetchall():
                session_id = uuid.UUID(s["session_id"])
                if await db.get(ResearchSession, session_id):
                    skipped += 1
                    continue
                db.add(
                    ResearchSession(
                        id=session_id,
                        created_at=datetime.fromisoformat(s["created_at"]),
                        summary=s["summary"] or "",
                        total_planning_tokens=s["total_planning_tokens"] or 0,
                        total_answer_tokens=s["total_answer_tokens"] or 0,
                        total_tokens=s["total_tokens"] or 0,
                    )
                )
                await db.flush()
                rows = old.execute("SELECT * FROM messages WHERE session_id=? ORDER BY id", (s["session_id"],))
                for m in rows.fetchall():
                    db.add(
                        Message(
                            session_id=session_id,
                            role=m["role"],
                            content=m["content"] or "",
                            created_at=datetime.fromisoformat(m["timestamp"]),
                            total_tokens=m["total_tokens"] or 0,
                        )
                    )
                    await db.flush()
                rows = old.execute("SELECT * FROM turns WHERE session_id=? ORDER BY rowid", (s["session_id"],))
                for t in rows.fetchall():
                    db.add(
                        Turn(
                            id=uuid.UUID(t["turn_id"]),
                            session_id=session_id,
                            query=t["query"],
                            search_queries=json.loads(t["search_queries"]),
                            urls_opened=json.loads(t["urls_opened"]),
                            sources=[_source(url) for url in json.loads(t["snippets_selected"])],
                            final_answer=t["final_answer"] or "",
                            created_at=datetime.fromisoformat(t["timestamp"]),
                            planning_tokens=t["planning_tokens"] or 0,
                            answer_tokens=t["answer_tokens"] or 0,
                            total_tokens=t["total_tokens"] or 0,
                        )
                    )
                imported += 1
    finally:
        old.close()
        await close_engine()
    return imported, skipped


def main() -> None:
    parser = argparse.ArgumentParser(description="Copy chats from SQLite into PostgreSQL.")
    parser.add_argument("path", type=Path, help="path to the old session.db")
    path = parser.parse_args().path
    if not path.is_file():
        parser.error(f"{path} does not exist")
    imported, skipped = asyncio.run(import_sessions(path))
    print(f"Imported {imported} sessions; skipped {skipped} already in PostgreSQL.")


if __name__ == "__main__":
    main()
