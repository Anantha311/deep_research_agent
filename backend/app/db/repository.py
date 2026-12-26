"""All database reads and writes used by the application."""
import uuid

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Message, ResearchSession, Turn


async def create_session(db: AsyncSession) -> uuid.UUID:
    session = ResearchSession()
    db.add(session)
    await db.flush()
    return session.id


async def get_session(db: AsyncSession, session_id: uuid.UUID) -> ResearchSession | None:
    return await db.get(ResearchSession, session_id)


async def delete_session(db: AsyncSession, session_id: uuid.UUID) -> None:
    """Delete a session. Its messages and turns go with it."""
    await db.execute(delete(ResearchSession).where(ResearchSession.id == session_id))


async def list_turns(db: AsyncSession, session_id: uuid.UUID) -> list[Turn]:
    query = select(Turn).where(Turn.session_id == session_id).order_by(Turn.created_at)
    return list(await db.scalars(query))


async def recent_messages(db: AsyncSession, session_id: uuid.UUID, limit: int) -> list[Message]:
    """Return the latest messages, oldest first."""
    query = select(Message).where(Message.session_id == session_id).order_by(Message.id.desc()).limit(limit)
    return list(await db.scalars(query))[::-1]


async def count_messages(db: AsyncSession, session_id: uuid.UUID) -> int:
    return await db.scalar(select(func.count()).select_from(Message).where(Message.session_id == session_id))


async def save_turn(db: AsyncSession, turn: Turn, query_tokens: int) -> None:
    """Save a finished turn, its two messages, and the session's new token totals."""
    db.add(turn)
    db.add(Message(session_id=turn.session_id, role="user", content=turn.query, total_tokens=query_tokens))
    await db.flush()  # Keeps the user message before the assistant message.
    db.add(
        Message(
            session_id=turn.session_id, role="assistant", content=turn.final_answer, total_tokens=turn.answer_tokens
        )
    )
    await db.execute(
        update(ResearchSession)
        .where(ResearchSession.id == turn.session_id)
        .values(
            total_planning_tokens=ResearchSession.total_planning_tokens + turn.planning_tokens,
            total_answer_tokens=ResearchSession.total_answer_tokens + turn.answer_tokens,
            total_tokens=ResearchSession.total_tokens + turn.total_tokens,
        )
    )


async def update_summary(db: AsyncSession, session_id: uuid.UUID, summary: str, tokens: int) -> None:
    await db.execute(
        update(ResearchSession)
        .where(ResearchSession.id == session_id)
        .values(summary=summary, total_tokens=ResearchSession.total_tokens + tokens)
    )
