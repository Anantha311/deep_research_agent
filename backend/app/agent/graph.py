"""The research workflow as a LangGraph graph.

plan -> search -> fetch -> select -> answer
            \\__ (no results) _______/
"""
import asyncio
import logging
from dataclasses import dataclass
from datetime import date
from typing import Any, Callable, Literal, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from pydantic import BaseModel, Field

from app.agent import prompts
from app.agent.llm import estimate_tokens, tokens_used
from app.agent.tools import ResearchTools
from app.core.config import settings

logger = logging.getLogger(__name__)

MAX_QUERIES = 4
MAX_PAGES = 8


class SearchPlan(BaseModel):
    """Web searches that will answer the user's question."""

    queries: list[str] = Field(description="2-4 specific web search queries")


class ResearchState(TypedDict, total=False):
    # Input
    query: str
    summary: str
    history: list[BaseMessage]
    # Filled in by the nodes
    queries: list[str]
    results: list[dict[str, Any]]
    pages: dict[str, str]
    sources: list[dict[str, str]]
    context: str
    answer: str
    planning_tokens: int
    answer_tokens: int


@dataclass
class ResearchContext:
    llm: BaseChatModel
    tools: ResearchTools
    # Sends progress to the caller. LangGraph's own stream writer needs Python 3.11+ in async nodes.
    emit: Callable[[dict[str, Any]], None]


def format_history(messages: list[BaseMessage], limit: int = 1500) -> str:
    return "\n".join(f"{m.type}: {m.text[:limit]}" for m in messages) or "None"


async def plan(state: ResearchState, runtime: Runtime[ResearchContext]) -> ResearchState:
    runtime.context.emit({"step": "planning", "data": "Breaking your question into searches"})
    prompt = prompts.PLAN.format(
        today=date.today().isoformat(),
        summary=state["summary"] or "None",
        history=format_history(state["history"]),
        query=state["query"],
    )
    planner = runtime.context.llm.with_structured_output(SearchPlan, include_raw=True)
    result = await planner.ainvoke(prompt)

    queries = [q.strip() for q in result["parsed"].queries if q.strip()] if result["parsed"] else []
    if not queries:
        logger.warning("The planner returned no usable queries; searching for the question itself")
        queries = [state["query"]]
    return {"queries": queries[:MAX_QUERIES], "planning_tokens": tokens_used(result["raw"])}


async def search(state: ResearchState, runtime: Runtime[ResearchContext]) -> ResearchState:
    queries = state["queries"]
    runtime.context.emit({"step": "searching", "data": " · ".join(queries)})
    per_query = max(1, settings.max_search_results // len(queries))
    outcomes = await asyncio.gather(
        *(runtime.context.tools.search(q, per_query) for q in queries), return_exceptions=True
    )

    errors = [o for o in outcomes if isinstance(o, BaseException)]
    for error in errors:
        logger.warning("Search failed: %s", error)
    if len(errors) == len(outcomes):
        raise errors[0]

    unique: dict[str, dict[str, Any]] = {}
    for outcome in outcomes:
        if not isinstance(outcome, BaseException):
            for result in outcome:
                unique.setdefault(result["url"], result)
    return {"results": sorted(unique.values(), key=lambda r: r["score"], reverse=True)}


def after_search(state: ResearchState) -> Literal["fetch", "answer"]:
    return "fetch" if state["results"] else "answer"


async def fetch(state: ResearchState, runtime: Runtime[ResearchContext]) -> ResearchState:
    urls = [r["url"] for r in state["results"][:MAX_PAGES]]
    runtime.context.emit({"step": "fetching", "data": f"Reading {len(urls)} pages"})
    outcomes = await asyncio.gather(*(runtime.context.tools.fetch(url) for url in urls), return_exceptions=True)

    pages = {}
    for url, outcome in zip(urls, outcomes):
        if isinstance(outcome, BaseException):
            logger.warning("Couldn't read %s: %s", url, outcome)
        elif outcome:
            pages[url] = outcome["content"]
    return {"pages": pages}


async def select(state: ResearchState, runtime: Runtime[ResearchContext]) -> ResearchState:
    runtime.context.emit({"step": "selecting", "data": "Choosing the most relevant sources"})
    sources, parts, total = [], [], 0
    for result in state["results"]:
        # Pages that couldn't be read fall back to the search engine's extract.
        text = (state["pages"].get(result["url"]) or result["snippet"])[: settings.snippet_chars]
        total += estimate_tokens(text)
        if total > settings.max_context_tokens:
            break
        sources.append({key: result[key] for key in ("title", "url", "domain")})
        parts.append(f"[SOURCE {len(sources)}] {result['title']} ({result['domain']})\nURL: {result['url']}\n\n{text}")

    runtime.context.emit({"step": "sources", "sources": sources})
    return {"sources": sources, "context": "\n\n---\n\n".join(parts)}


async def answer(state: ResearchState, runtime: Runtime[ResearchContext]) -> ResearchState:
    runtime.context.emit({"step": "answering", "data": "Writing a cited answer"})
    messages = [
        SystemMessage(prompts.ANSWER_SYSTEM),
        *state["history"],
        HumanMessage(
            prompts.ANSWER.format(context=state.get("context") or "No sources were found.", query=state["query"])
        ),
    ]
    full = None
    async for chunk in runtime.context.llm.astream(messages):
        full = chunk if full is None else full + chunk
        if chunk.text:
            runtime.context.emit({"step": "token", "data": chunk.text})

    text = full.text if full else ""
    if not text.strip():
        raise RuntimeError("The model returned an empty answer")
    return {"answer": text, "answer_tokens": tokens_used(full)}


def build_graph():
    graph = StateGraph(ResearchState, context_schema=ResearchContext)
    for node in (plan, search, fetch, select, answer):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "plan")
    graph.add_edge("plan", "search")
    graph.add_conditional_edges("search", after_search)
    graph.add_edge("fetch", "select")
    graph.add_edge("select", "answer")
    graph.add_edge("answer", END)
    return graph.compile()


research_graph = build_graph()
