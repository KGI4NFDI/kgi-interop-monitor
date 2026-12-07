"""
A skeleton MCP server for #78: one ping tool at /mcp

Created on 2026-12-07

@author: danielviladrich
"""

import contextlib
from typing import Any

from fastmcp import FastMCP
from starlette.routing import Route

mcp = FastMCP("kgi-interop-monitor")


@mcp.tool(annotations={"readOnlyHint": True})
def ping() -> str:
    """Answer pong."""
    return "pong"


def mount(app: Any) -> None:
    """
    offer the MCP server at /mcp in NiceGUI's app; its lifespan is wrapped
    around NiceGUI's own, because FastMCP must stop in the task it started in

    Args:
        app: NiceGUI's app
    """
    mcp_app = mcp.http_app(path="/mcp", stateless_http=True, json_response=True)
    nicegui_lifespan = app.router.lifespan_context

    @contextlib.asynccontextmanager
    async def lifespan(the_app):
        async with mcp_app.lifespan(mcp_app):
            async with nicegui_lifespan(the_app):
                yield

    app.router.lifespan_context = lifespan
    app.router.routes.insert(0, Route("/mcp", endpoint=mcp_app))
