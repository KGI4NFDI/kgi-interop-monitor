"""
Created on 2026-12-07

@author: danielviladrich
"""

import asyncio
import json
import tempfile
from pathlib import Path
from typing import Any

from basemkit.basetest import Basetest
from fastmcp import Client

from kgi_interop_monitor import mcp_server
from kgi_interop_monitor.registration import RegistrationForm
from kgi_interop_monitor.status_format import StatusFormat

RUN = "runs/2026/12/2026-12-01T060000Z.json"


def save_run(folder: Path) -> dict:
    """
    save the example of the status format as the one run of a status folder,
    with registry records as its knowledge graphs: KGR1 for A, KGR2 for B

    Args:
        folder: the status folder

    Returns:
        the saved file
    """
    document = StatusFormat.example()
    for service, kg_id in zip(document["services"], ("KGR1", "KGR2")):
        service["kg"] = RegistrationForm.RECORD_PREFIX + kg_id
    (folder / RUN).parent.mkdir(parents=True)
    (folder / RUN).write_text(json.dumps(document), encoding="utf-8")
    runs = [{"path": RUN, "started": document["run"]["started"], "trigger": "manual"}]
    (folder / "index.json").write_text(json.dumps({"runs": runs}), encoding="utf-8")
    return document


class TestMcpServer(Basetest):
    """
    the two read-only tools over a status folder
    """

    def setUp(self, debug=False, profile=True):
        Basetest.setUp(self, debug=debug, profile=profile)
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()
        Basetest.tearDown(self)

    def call(self, name: str, **arguments) -> Any:
        """
        call one tool through FastMCP's client

        Args:
            name: the tool
            **arguments: its arguments

        Returns:
            the result, or the error text of a failed call
        """

        async def use():
            async with Client(mcp_server.create(self.folder)) as client:
                tools = await client.list_tools()
                result = await client.call_tool(name, arguments, raise_on_error=False)
            return tools, result

        self.tools, result = asyncio.run(use())
        value = result.content[0].text if result.is_error else result.data
        return value

    def test_get_latest_run(self):
        """
        the saved file without its federation results, which come as a matrix;
        both tools are read-only
        """
        document = save_run(self.folder)
        latest = self.call("get_latest_run")
        self.assertEqual(["get_latest_run", "list_runs"], [t.name for t in self.tools])
        for tool in self.tools:
            self.assertTrue(tool.annotations.read_only_hint, tool.name)
        self.assertEqual(RUN, latest["path"])
        self.assertEqual(document["services"], latest["services"])
        observations = document["run"]["observations"]
        self.assertEqual(observations[:3], latest["run"]["observations"])
        self.assertEqual(
            {"KGR1": {"failed": ["KGR2"]}, "KGR2": {"notTested": ["KGR1"]}},
            latest["federation"],
        )

    def test_list_runs(self):
        """
        the newest runs of index.json, at most the limit
        """
        save_run(self.folder)
        runs = [
            {"path": f"runs/{n}.json", "started": "", "trigger": "manual"}
            for n in range(5)
        ]
        (self.folder / "index.json").write_text(json.dumps({"runs": runs}))
        self.assertEqual(runs, self.call("list_runs"))
        self.assertEqual(runs[-2:], self.call("list_runs", limit=2))

    def test_no_run(self):
        """
        a monitor without any saved run says so
        """
        for tool in ("get_latest_run", "list_runs"):
            self.assertIn("no saved run yet", self.call(tool))
