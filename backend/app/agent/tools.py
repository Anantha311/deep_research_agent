"""Connects the agent to the MCP server's tools."""
import os
import sys
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools

from app.core.config import BACKEND_DIR


class ToolError(RuntimeError):
    pass


class ResearchTools:
    def __init__(self, tools: list[BaseTool]):
        self._tools = {tool.name: tool for tool in tools}

    async def _call(self, name: str, args: dict[str, Any]) -> Any:
        message = await self._tools[name].ainvoke({"type": "tool_call", "id": name, "name": name, "args": args})
        if message.status == "error":
            raise ToolError(f"{name} failed: {message.text}")
        return message.artifact["structured_content"]["result"]

    async def search(self, query: str, max_results: int) -> list[dict[str, Any]]:
        return await self._call("web_search", {"query": query, "max_results": max_results})

    async def fetch(self, url: str) -> dict[str, Any] | None:
        return await self._call("fetch_page", {"url": url})


@asynccontextmanager
async def open_research_tools() -> AsyncIterator[ResearchTools]:
    """Start the MCP server for one research run, and stop it afterwards."""
    client = MultiServerMCPClient(
        {
            "research": {
                "transport": "stdio",
                "command": sys.executable,
                "args": ["-m", "app.mcp_server"],
                "cwd": str(BACKEND_DIR),
                "env": dict(os.environ),
            }
        }
    )
    async with client.session("research") as session:
        yield ResearchTools(await load_mcp_tools(session))
