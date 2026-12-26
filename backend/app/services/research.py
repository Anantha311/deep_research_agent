"""Runs the research graph for a session and saves the outcome."""
import asyncio
import logging
import uuid
from typing import Any, AsyncIterator

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from app.agent import prompts
from app.agent.graph import ResearchContext, format_history, research_graph
from app.agent.llm import estimate_tokens, get_llm, tokens_used
from app.agent.tools import open_research_tools
from app.db import repository
from app.db.engine import db_session
from app.db.models import Message, Turn

logger = logging.getLogger(__name__)

RECENT_MESSAGES = 2
SUMMARISE_AFTER_MESSAGES = 4


def _to_langchain(messages: list[Message]) -> list[BaseMessage]:
    return [HumanMessage(m.content) if m.role == "user" else AIMessage(m.content) for m in messages]


async def _run(session_id: uuid.UUID, query: str, events: asyncio.Queue) -> None:
    async with db_session() as db:
        session = await repository.get_session(db, session_id)
        history = await repository.recent_messages(db, session_id, RECENT_MESSAGES)
    if session is None:
        raise LookupError(f"Session {session_id} was deleted")

    # No database connection is held while the slow research runs.
    inputs = {"query": query, "summary": session.summary, "history": _to_langchain(history)}
    async with open_research_tools() as tools:
        # Saving happens inside this block because, when the user stops the research, the MCP
        # session absorbs the cancellation. Code after the block would still run.
        context = ResearchContext(llm=get_llm(), tools=tools, emit=events.put_nowait)
        state = await research_graph.ainvoke(inputs, context=context)

        sources = state.get("sources", [])
        turn = Turn(
            session_id=session_id,
            query=query,
            search_queries=state["queries"],
            urls_opened=list(state.get("pages", {})),
            sources=sources,
            final_answer=state["answer"],
            planning_tokens=state["planning_tokens"],
            answer_tokens=state["answer_tokens"],
            total_tokens=state["planning_tokens"] + state["answer_tokens"],
        )
        async with db_session() as db, db.begin():
            await repository.save_turn(db, turn, query_tokens=estimate_tokens(query))
        await events.put({"step": "done", "answer": state["answer"], "sources": sources})


async def stream_research(session_id: uuid.UUID, query: str) -> AsyncIterator[dict[str, Any]]:
    """Yield progress events, answer tokens, and finally one `done` or `error` event.

    The work runs in its own task because the MCP connection must be opened and closed
    in the same task, which a generator that a client can abandon doesn't guarantee.
    """
    events: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

    async def produce() -> None:
        try:
            await _run(session_id, query, events)
        except Exception:
            logger.exception("Research failed for session %s", session_id)
            await events.put({"step": "error", "data": "Research failed. Check the server log, then try again."})
        finally:
            events.put_nowait(None)

    task = asyncio.create_task(produce())
    try:
        while (event := await events.get()) is not None:
            yield event
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def summarise_session(session_id: uuid.UUID) -> None:
    """Refresh a longer session's summary. Failing here must not affect the answer."""
    try:
        async with db_session() as db:
            if await repository.count_messages(db, session_id) <= SUMMARISE_AFTER_MESSAGES:
                return
            session = await repository.get_session(db, session_id)
            messages = await repository.recent_messages(db, session_id, SUMMARISE_AFTER_MESSAGES)

        prompt = prompts.SUMMARY.format(
            summary=session.summary or "None", history=format_history(_to_langchain(messages))
        )
        response = await get_llm().ainvoke(prompt)
        async with db_session() as db, db.begin():
            await repository.update_summary(db, session_id, response.text, tokens_used(response))
    except Exception:
        logger.exception("Couldn't summarise session %s", session_id)
