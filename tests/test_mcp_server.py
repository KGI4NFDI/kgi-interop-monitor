"""
Created on 2026-12-07

@author: danielviladrich
"""

import asyncio

from basemkit.basetest import Basetest
from fastmcp import Client

from kgi_interop_monitor import mcp_server


class TestMcpServer(Basetest):
    """
    the skeleton MCP server
    """

    def test_ping(self):
        """
        a client lists the one read-only tool, and ping answers pong
        """

        async def use():
            async with Client(mcp_server.mcp) as client:
                tools = await client.list_tools()
                result = await client.call_tool("ping")
            return tools, result.data

        tools, answer = asyncio.run(use())
        self.assertEqual(["ping"], [tool.name for tool in tools])
        self.assertTrue(tools[0].annotations.read_only_hint)
        self.assertEqual("pong", answer)
