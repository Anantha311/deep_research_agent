"""MCP server that gives AI applications two research tools: web search and page reading.

The app starts it automatically. Any other MCP client can use it too, by running
`python -m app.mcp_server` from backend/.
"""
import asyncio
from urllib.parse import urlparse

import trafilatura
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel
from tavily import AsyncTavilyClient

from app.core.config import settings

FETCH_TIMEOUT_SECONDS = 20

mcp = FastMCP("deep-research-tools", log_level="WARNING")


class SearchResult(BaseModel):
    title: str
    url: str
    domain: str
    snippet: str
    score: float


class Page(BaseModel):
    url: str
    title: str
    content: str


def _clean(text: str | None) -> str:
    """PostgreSQL text can't hold NUL characters, which some pages contain."""
    return (text or "").replace("\x00", "")


@mcp.tool()
async def web_search(query: str, max_results: int = 4) -> list[SearchResult]:
    """Search the web and return matching pages with a short extract from each."""
    client = AsyncTavilyClient(api_key=settings.tavily_api_key)
    response = await client.search(query=query, search_depth="advanced", max_results=max_results)
    return [
        SearchResult(
            title=_clean(r.get("title")) or "Untitled",
            url=r["url"],
            domain=urlparse(r["url"]).netloc,
            snippet=_clean(r.get("content")),
            score=r.get("score") or 0,
        )
        for r in response.get("results", [])
        if r.get("url", "").startswith(("http://", "https://"))
    ]


def _read_page(url: str) -> Page | None:
    downloaded = trafilatura.fetch_url(url)
    text = trafilatura.extract(downloaded) if downloaded else None
    if not text:
        return None
    metadata = trafilatura.extract_metadata(downloaded)
    return Page(url=url, title=_clean(metadata.title if metadata else "") or "Untitled", content=_clean(text))


@mcp.tool()
async def fetch_page(url: str) -> Page | None:
    """Download a web page and return its readable text, or nothing if it can't be read."""
    if not url.startswith(("http://", "https://")):
        raise ValueError("Only http and https URLs are supported.")
    try:
        return await asyncio.wait_for(asyncio.to_thread(_read_page, url), FETCH_TIMEOUT_SECONDS)
    except asyncio.TimeoutError:
        return None
