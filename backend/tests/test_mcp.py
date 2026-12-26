import asyncio
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.agent.tools import ToolError, open_research_tools

PAGE = b"<html><head><title>Chips</title></head><body><article><p>%s</p></article></body></html>" % (
    b"Nvidia and AMD both sell chips for AI. " * 20
)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path == "/ok" else 404)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGE if self.path == "/ok" else b"")

    def log_message(self, *args):
        pass


def test_pages_are_read_through_the_real_mcp_server():
    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"

    async def run():
        async with open_research_tools() as tools:
            page, missing = await asyncio.gather(tools.fetch(f"{base}/ok"), tools.fetch(f"{base}/missing"))
            with pytest.raises(ToolError, match="Only http"):
                await tools.fetch("file:///etc/passwd")
        return page, missing

    try:
        page, missing = asyncio.run(run())
    finally:
        server.shutdown()
    assert page["title"] == "Chips"
    assert "Nvidia and AMD" in page["content"]
    assert missing is None
