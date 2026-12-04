"""
Local stand-ins for the tests: SPARQL endpoints on 127.0.0.1, so that no
test queries a partner endpoint

Created on 2026-12-03

@author: danielviladrich
"""

import json
import threading
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, List

import yaml
from nscholia.endpoints import UpdateState

from kgi_interop_monitor.registration import RegistrationForm
from kgi_interop_monitor.status_log import Run

RECORD = RegistrationForm.RECORD_PREFIX


class SparqlStandIn(BaseHTTPRequestHandler):
    """
    a SPARQL endpoint at /ok/sparql that answers every query with one row,
    and one at /down/sparql that answers HTTP 500
    """

    # one row with every variable the monitor's queries read
    ROW = {
        "head": {"vars": ["ok", "tripleCount"]},
        "results": {
            "bindings": [
                {
                    "ok": {"type": "literal", "value": "1"},
                    "tripleCount": {
                        "type": "literal",
                        "value": "42",
                        "datatype": "http://www.w3.org/2001/XMLSchema#integer",
                    },
                }
            ]
        },
    }

    def answer(self) -> None:
        """
        answer a query by GET or POST and count it
        """
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        self.server.queries.append(self.path)
        if self.path.startswith("/ok/"):
            body = json.dumps(self.ROW).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/sparql-results+json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(500, "stand-in endpoint is down")

    do_GET = answer
    do_POST = answer

    def log_message(self, *args) -> None:
        """
        no request log on stderr
        """


class StandInServer:
    """
    an HTTP server on a free port of 127.0.0.1, in a thread
    """

    def __init__(self, handler):
        """
        constructor

        Args:
            handler: the request handler class
        """
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        # the paths of the requests, in order
        self.server.queries = []
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def queries(self) -> List[str]:
        """
        the paths of the requests so far
        """
        queries = self.server.queries
        return queries

    def stop(self) -> None:
        """
        stop the server
        """
        self.server.shutdown()
        self.server.server_close()


def registry_yaml(sparql_url: str, folder: Path) -> Path:
    """
    a registry snapshot with two knowledge graphs on the stand-in endpoints:
    KGR1 answers, KGR2 is down

    Args:
        sparql_url: the URL of the stand-in SPARQL server
        folder: where to write it

    Returns:
        the path of the YAML file
    """
    kgs = {
        "source": "stand-in",
        "kgs": {
            "KGR1": {
                "name": "Up",
                "service": f"{RECORD}KGR901",
                "endpoint": f"{sparql_url}/ok/sparql",
            },
            "KGR2": {
                "name": "Down",
                "service": f"{RECORD}KGR902",
                "endpoint": f"{sparql_url}/down/sparql",
            },
        },
    }
    path = folder / "knowledge_graphs.yaml"
    path.write_text(yaml.safe_dump(kgs), encoding="utf-8")
    return path


def made_up_run(endpoints: Any, started: datetime, trigger: str) -> Run:
    """
    a run of every endpoint, made up without a query: all states ok with 5
    triples, every federated query ok but the first source's, whose plain
    query failed

    Args:
        endpoints: the endpoints, an Endpoints of nicekgi
        started: the start of the run
        trigger: what started it

    Returns:
        the run
    """
    keys = list(endpoints.get_endpoints())
    checked = started.astimezone().replace(tzinfo=None).isoformat()
    states = {
        key: UpdateState(key, triples=5, success=True, status="ok", checked=checked)
        for key in keys
    }
    federation = {key: dict.fromkeys(keys) for key in keys}
    federation[keys[0]] = {keys[0]: "OSError: down"}
    times = {key: dict.fromkeys(row, started) for key, row in federation.items()}
    run = Run(
        started, started + timedelta(minutes=9), trigger, states, federation, times
    )
    return run
