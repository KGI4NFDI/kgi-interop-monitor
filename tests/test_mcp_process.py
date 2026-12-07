"""
Created on 2026-12-07

@author: danielviladrich
"""

import asyncio
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from basemkit.basetest import Basetest
from fastmcp import Client

from tests.test_mcp_server import RUN, save_run

# the monitor as the container runs it, but without --serve, so that it sends
# no query to any endpoint
SERVER = """
import sys
from nicegui import app
from kgi_interop_monitor.cmd import KgiCmd
from kgi_interop_monitor.nicekgi import KgiWebserver
app.on_shutdown(lambda: print("SHUTDOWN", flush=True))
cmd = KgiCmd(KgiWebserver.get_config(), KgiWebserver)
port, folder = sys.argv[1], sys.argv[2]
args = cmd.parse_args(["--host", "127.0.0.1", "--port", port, "--status-dir", folder])
KgiWebserver().run(args)
"""


class TestMcpProcess(Basetest):
    """
    the MCP server in the running monitor
    """

    def test_mcp_in_running_monitor(self):
        """
        an MCP client reads the latest run from a running monitor, which then
        stops by its signal without errors
        """
        with tempfile.TemporaryDirectory() as tmp, socket.socket() as probe:
            save_run(Path(tmp))
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
            probe.close()
            windows = sys.platform == "win32"
            proc = subprocess.Popen(
                [sys.executable, "-c", SERVER, str(port), tmp],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if windows else 0,
            )
            try:
                for _ in range(600):
                    try:
                        socket.create_connection(("127.0.0.1", port), 0.2).close()
                        break
                    except OSError:
                        time.sleep(0.1)

                async def use():
                    async with Client(f"http://127.0.0.1:{port}/mcp") as client:
                        result = await client.call_tool("get_latest_run")
                    return result.data

                self.assertEqual(RUN, asyncio.run(use())["path"])
            finally:
                # SIGTERM, as the container stops; Windows has Ctrl+Break
                os.kill(
                    proc.pid, signal.CTRL_BREAK_EVENT if windows else signal.SIGTERM
                )
                output, _ = proc.communicate(timeout=15)
            self.assertIn("SHUTDOWN", output)
            self.assertNotIn("Traceback", output)
