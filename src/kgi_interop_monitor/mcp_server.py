"""
The read-only MCP server of #78 at /mcp: the latest run that the status log
of #45 saved, and the list of saved runs

Created on 2026-12-07

@author: danielviladrich
"""

import contextlib
import json
from pathlib import Path
from typing import Any, Dict, List

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from starlette.routing import Route

from kgi_interop_monitor.registration import RegistrationForm

READ_ONLY = {"readOnlyHint": True}


def saved_runs(folder: Path) -> List[Dict[str, str]]:
    """
    the runs that index.json of a status folder lists, oldest first

    Args:
        folder: the status folder

    Returns:
        each run with its path, start time and trigger

    Raises:
        ToolError: if the folder has no saved run
    """
    index = folder / "index.json"
    runs = (
        json.loads(index.read_text(encoding="utf-8"))["runs"] if index.exists() else []
    )
    if not runs:
        raise ToolError("this monitor has no saved run yet")
    return runs


def without_federation(document: Dict[str, Any]) -> Dict[str, Any]:
    """
    a run with its federation results as one compact matrix: one result per
    ordered pair of services, each with its URLs and error text, is most of a
    run's size

    Args:
        document: the run's file in the format of #77

    Returns:
        the file without federation observations, plus "federation": for each
        source knowledge graph, its targets by state, such as
        {"KGR1": {"ok": ["KGR2"], "failed": ["KGR4"]}}
    """
    kg_of = {
        service["id"]: service["kg"].removeprefix(RegistrationForm.RECORD_PREFIX)
        for service in document["services"]
    }
    run = dict(document["run"], observations=[])
    matrix = {}
    for observation in document["run"]["observations"]:
        if observation["property"] != "federation":
            run["observations"].append(observation)
            continue
        targets = matrix.setdefault(kg_of[observation["service"]], {})
        targets.setdefault(observation["state"], []).append(
            kg_of[observation["target"]]
        )
    compact = {"run": run, "services": document["services"], "federation": matrix}
    return compact


def create(folder: Path) -> FastMCP:
    """
    the MCP server over a status folder

    Args:
        folder: the status folder, in the layout of #45

    Returns:
        the server with its two read-only tools
    """
    mcp = FastMCP("kgi-interop-monitor")

    @mcp.tool(annotations=READ_ONLY)
    def get_latest_run() -> Dict[str, Any]:
        """
        The latest saved run of the KGI4NFDI monitor, in the status format of
        https://github.com/KGI4NFDI/kgi-interop-monitor/issues/77: the state
        and triple count of each SPARQL endpoint of the registry, with error
        texts. Its federation results come as one compact matrix: for each
        source knowledge graph, the targets its federated query reached (ok),
        did not reach (failed) or did not try (notTested).
        """
        path = saved_runs(folder)[-1]["path"]
        document = json.loads((folder / path).read_text(encoding="utf-8"))
        latest = dict(without_federation(document), path=path)
        return latest

    @mcp.tool(annotations=READ_ONLY)
    def list_runs(limit: int = 100) -> List[Dict[str, str]]:
        """
        The saved runs, newest last, with their path, start time and whether
        they were scheduled or started by hand (manual).

        Args:
            limit: at most this many of the newest runs
        """
        runs = saved_runs(folder)[-limit:]
        return runs

    return mcp


def mount(app: Any, mcp: FastMCP) -> None:
    """
    offer the MCP server at /mcp in NiceGUI's app; its lifespan is wrapped
    around NiceGUI's own, because FastMCP must stop in the task it started in

    Args:
        app: NiceGUI's app
        mcp: the MCP server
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
