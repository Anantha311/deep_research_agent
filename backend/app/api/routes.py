import json
from typing import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.api.schemas import ResearchRequest, SessionCreated, TurnOut
from app.core.config import settings
from app.db import repository
from app.db.engine import db_session
from app.services.research import stream_research, summarise_session


def require_settings() -> None:
    if missing := settings.missing():
        raise HTTPException(status_code=503, detail=f"Add {', '.join(missing)} to .env, then restart the backend.")


async def existing_session(session_id: UUID) -> UUID:
    async with db_session() as db:
        if await repository.get_session(db, session_id) is None:
            raise HTTPException(status_code=404, detail="Session not found.")
    return session_id


router = APIRouter(prefix="/api")
sessions = APIRouter(prefix="/sessions", dependencies=[Depends(require_settings)], tags=["sessions"])


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@sessions.post("", status_code=201)
async def create_session() -> SessionCreated:
    async with db_session() as db, db.begin():
        return SessionCreated(session_id=await repository.create_session(db))


@sessions.get("/{session_id}/turns")
async def list_turns(session_id: UUID = Depends(existing_session)) -> list[TurnOut]:
    async with db_session() as db:
        turns = await repository.list_turns(db, session_id)
    return [TurnOut(query=t.query, answer=t.final_answer, sources=t.sources) for t in turns]


@sessions.delete("/{session_id}", status_code=204)
async def delete_session(session_id: UUID = Depends(existing_session)) -> None:
    async with db_session() as db, db.begin():
        await repository.delete_session(db, session_id)


@sessions.post("/{session_id}/research")
async def research(
    body: ResearchRequest, background: BackgroundTasks, session_id: UUID = Depends(existing_session)
) -> StreamingResponse:
    """Stream progress and the answer as one JSON object per line."""

    async def lines() -> AsyncIterator[str]:
        async for event in stream_research(session_id, body.query):
            yield json.dumps(event, ensure_ascii=False) + "\n"

    background.add_task(summarise_session, session_id)
    return StreamingResponse(
        lines(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        background=background,
    )


router.include_router(sessions)
