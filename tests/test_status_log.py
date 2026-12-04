"""
Created on 2026-12-03

@author: danielviladrich
"""

import contextlib
import io
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List
from unittest.mock import patch

from basemkit.basetest import Basetest
from nscholia.endpoints import UpdateState

from kgi_interop_monitor import status_log
from kgi_interop_monitor.cmd import main
from kgi_interop_monitor.nicekgi import Endpoints, KgiWebserver
from kgi_interop_monitor.registration import RegistrationForm
from kgi_interop_monitor.status_format import StatusFormat
from kgi_interop_monitor.status_log import RunDocument, StatusLog
from tests.standin import SparqlStandIn, StandInServer, made_up_run, registry_yaml


def clock(hour: int, minute: int = 0) -> type:
    """
    a clock that always says the given UTC time of 2026-12-03

    Args:
        hour: the hour
        minute: the minute

    Returns:
        a datetime class whose now() is that time
    """
    time = datetime(2026, 12, 3, hour, minute, tzinfo=timezone.utc)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            now = time.astimezone(tz) if tz else time.replace(tzinfo=None)
            return now

    return Clock


RECORD = RegistrationForm.RECORD_PREFIX
# the start of most runs in these tests
NOON = clock(12)

# error texts of the live run of 2026-12-04, shortened: a Blazegraph answer
# with its Java trace escaped in the answer body, a Virtuoso answer that
# ErrorFilter does not know, and a plain HTTP error
BLAZEGRAPH_429 = (
    "EndPointInternalError: EndPointInternalError: The endpoint returned the HTTP"
    " status code 500. \n\nResponse:\nb'SPARQL-QUERY: queryStr=#\\nSELECT * WHERE {"
    "\\n  SERVICE <https://query.wikidata.org/sparql> { SELECT (1 AS ?ok) WHERE {} }"
    "\\n}\\n\\njava.util.concurrent.ExecutionException: java.lang.RuntimeException:"
    " com.bigdata.rdf.sail.webapp.client.HttpException: Status Code=429,"
    " Status Line=Too Many Requests, Response=\\n"
    "\\tat java.util.concurrent.FutureTask.report(FutureTask.java:122)\\n"
    "\\tat java.util.concurrent.FutureTask.get(FutureTask.java:206)\\n"
    "\\t... 6 more\\n'"
)
SHORT_429 = "Status Code=429, Status Line=Too Many Requests, Response="
VIRTUOSO = (
    "EndPointInternalError: EndPointInternalError: The endpoint returned the HTTP"
    " status code 500. \n\nResponse:\nb'Virtuoso 42000 Error SQ070:SECURITY: Must"
    " have select privileges on view DB.DBA.SPARQL_SINV_2\\n\\nSPARQL query:\\n"
    "define sql:big-data-const 0 \\n#output-format:application/sparql-results+json"
    "\\n#\\nSELECT * WHERE {\\n  SERVICE <https://www.radar-service.eu/sparql>"
    " { SELECT (1 AS ?ok) WHERE {} }\\n}\\n'"
)
FORBIDDEN = "HTTPError: HTTP Error 403: Forbidden"
# made up: texts for which ErrorFilter returns "Error: Virtuoso error
# information is incomplete." and "Error: TriplyDB error information is
# incomplete." instead of a message
INCOMPLETE = [
    "QueryBadFormed: Virtuoso 37000 Error SP030: SPARQL compiler, line 1: syntax"
    " error",
    "QueryBadFormed: the endpoint refused the query",
]
# made up from frames of that run: a trace that ErrorFilter does not know,
# once escaped in the answer body and once on lines of its own
TRACE_HEAD = (
    "EndPointInternalError: EndPointInternalError: The endpoint returned the HTTP"
    " status code 500. \n\nResponse:\nb'"
)
TRACE_BODY = (
    "java.lang.RuntimeException: Service URI https://orkg.org/triplestore is not"
    " allowed{nl}{tab}at com.bigdata.rdf.sparql.ast.service.RemoteServiceCallImpl"
    ".call(RemoteServiceCallImpl.java:153){nl}{tab}... 6 more{nl}Caused by:"
    " java.lang.Exception: blocked{nl}{tab}at java.util.concurrent.FutureTask.run"
    "(FutureTask.java:266){nl}'"
)


def problems(path: Path) -> List[str]:
    """
    the problems of a saved file in the status format

    Args:
        path: the file

    Returns:
        its problems, empty when it is valid
    """
    found = StatusFormat.problems(json.loads(path.read_text(encoding="utf-8")))
    return found


def by_name(document: dict, field: str) -> Dict[str, object]:
    """
    one field of each observation of a file, by a readable name

    Args:
        document: the file
        field: the field

    Returns:
        such as {"availability-KGR1": "ok", "federation-KGR2-KGR1": ...}, for
        the observations that have the field
    """
    kg_of = {
        service["id"]: service["kg"].rsplit("/", 1)[-1]
        for service in document["services"]
    }
    found = {}
    for obs in document["run"]["observations"]:
        parts = [obs["property"], kg_of[obs["service"]]]
        if "target" in obs:
            parts.append(kg_of[obs["target"]])
        if field in obs:
            found["-".join(parts)] = obs[field]
    return found


class TestStatusLog(Basetest):
    """
    Test the daily status log against local stand-in endpoints - no partner
    endpoint is queried here
    """

    def setUp(self, debug=False, profile=True):
        Basetest.setUp(self, debug=debug, profile=profile)
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        self.sparql = StandInServer(SparqlStandIn)
        yaml_path = registry_yaml(self.sparql.url, self.folder)
        self.endpoints = Endpoints(str(yaml_path))
        self.log = StatusLog(self.folder / "status")

    def tearDown(self):
        self.sparql.stop()
        self.tmp.cleanup()
        Basetest.tearDown(self)

    def check(self, trigger: str = StatusLog.MANUAL, at: type = NOON) -> Path:
        """
        run the check at the given clock

        Args:
            trigger: what started the run
            at: the clock the check reads the time from

        Returns:
            the path of the new run file, None when nothing was saved
        """
        with patch.object(status_log, "datetime", at):
            path = status_log.check(self.log, self.endpoints, trigger)
        return path

    def run_cmd(self, *argv: str, at: type = NOON) -> int:
        """
        run the command line on the stand-in endpoints and the test's folder

        Args:
            argv: the arguments before --status-dir
            at: the clock the check reads the time from

        Returns:
            the exit code
        """
        with (
            patch("kgi_interop_monitor.cmd.Endpoints", return_value=self.endpoints),
            patch.object(status_log, "datetime", at),
            patch.object(KgiWebserver, "run") as serve,
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            exit_code = main(list(argv) + ["--status-dir", str(self.log.folder)])
        serve.assert_not_called()
        return exit_code

    def test_check_writes_one_file(self):
        """
        test that a check measures both stand-in endpoints, saves one dated
        file that is valid in the status format, lists it in the index and
        copies it to latest.json
        """
        path = self.check()
        self.assertEqual(self.log.folder / "runs/2026/12/2026-12-03T120000Z.json", path)
        self.assertEqual(
            [
                {
                    "name": "2026-12-03T120000Z.json",
                    "path": "runs/2026/12/2026-12-03T120000Z.json",
                    "started": "2026-12-03T12:00:00Z",
                    "trigger": "manual",
                }
            ],
            self.log.runs(),
        )
        latest = self.log.folder / StatusLog.LATEST
        self.assertEqual(path.read_bytes(), latest.read_bytes())
        self.assertTrue(self.sparql.queries)
        self.assertEqual([], list(self.log.folder.rglob("*.part")))
        self.assertEqual([], problems(path))

    def test_document(self):
        """
        test what the file says about the stand-in endpoints: KGR1 answers
        with 42 triples and can call KGR2; KGR2 is unreachable and its
        federated query is not sent
        """
        document = json.loads(self.check().read_text(encoding="utf-8"))
        run = document["run"]
        self.assertEqual("manual", run["trigger"])
        self.assertEqual("2026-12-03T12:00:00Z", run["started"])
        self.assertEqual(
            {
                "availability-KGR1": "ok",
                "availability-KGR2": "unreachable",
                "tripleCount-KGR2": "unreachable",
                "federation-KGR1-KGR2": "ok",
                "federation-KGR2-KGR1": "notTested",
            },
            by_name(document, "state"),
        )
        self.assertEqual({"tripleCount-KGR1": 42}, by_name(document, "value"))
        errors = by_name(document, "error")
        self.assertIn("500", errors["availability-KGR2"])
        self.assertTrue(
            errors["federation-KGR2-KGR1"].startswith(RunDocument.PLAIN_FAILED)
        )
        self.assertEqual(
            [
                {
                    "id": f"{RECORD}KGR901",
                    "kg": f"{RECORD}KGR1",
                    "registeredURL": f"{self.sparql.url}/ok/sparql",
                },
                {
                    "id": f"{RECORD}KGR902",
                    "kg": f"{RECORD}KGR2",
                    "registeredURL": f"{self.sparql.url}/down/sparql",
                },
            ],
            sorted(document["services"], key=lambda service: service["id"]),
        )

    def test_check_command(self):
        """
        test that --check saves one manual file and --check --scheduled one
        scheduled file, both valid in the status format, without starting
        the server
        """
        self.assertEqual(0, self.run_cmd("--check"))
        self.assertEqual(0, self.run_cmd("--check", "--scheduled", at=clock(13)))
        self.assertEqual(
            ["manual", "scheduled"], [run["trigger"] for run in self.log.runs()]
        )
        for run in self.log.runs():
            self.assertEqual([], problems(self.log.folder / run["path"]))

    def test_run_stops_halfway(self):
        """
        test that a run that stops halfway leaves no dated file and returns a
        non-zero exit code
        """
        with patch.object(
            Endpoints, "check_federation", side_effect=RuntimeError("stopped")
        ):
            with self.assertRaisesRegex(RuntimeError, "stopped"):
                self.check()
            self.assertNotEqual(0, self.run_cmd("--check"))
        self.assertEqual([], list(self.log.folder.rglob("*.json")))

    def test_failing_format_check_saves_nothing(self):
        """
        test that a run that fails the format check saves nothing and returns
        a non-zero exit code
        """
        with patch.object(StatusFormat, "problems", return_value=["no run"]):
            with self.assertRaisesRegex(ValueError, "no run"):
                self.check()
            self.assertNotEqual(0, self.run_cmd("--check"))
        self.assertEqual([], list(self.log.folder.rglob("*.json")))

    def test_never_overwrite(self):
        """
        test that an existing run file is never overwritten, and that the
        check stops before any query
        """
        path = self.log.folder / "runs/2026/12/2026-12-03T120000Z.json"
        path.parent.mkdir(parents=True)
        path.write_text("kept")
        with self.assertRaises(FileExistsError):
            self.check()
        self.assertEqual("kept", path.read_text())
        self.assertEqual([], self.sparql.queries)

    def test_second_scheduled_run_sends_no_query(self):
        """
        test that a second scheduled run on the same UTC day sends no query
        and saves nothing, and that a manual run still does
        """
        evening = clock(23, 59)
        self.assertIsNotNone(self.check(StatusLog.SCHEDULED))
        sent = len(self.sparql.queries)
        self.assertIsNone(self.check(StatusLog.SCHEDULED, at=evening))
        self.assertEqual(sent, len(self.sparql.queries))
        self.assertIsNotNone(self.check(StatusLog.MANUAL, at=evening))
        triggers = [run["trigger"] for run in self.log.runs()]
        self.assertEqual(["scheduled", "manual"], triggers)

    def test_run_path(self):
        """
        test that a run file's path is made from its name, and that any other
        name is refused
        """
        self.assertEqual(
            "runs/2026/12/2026-12-03T031700Z.json",
            StatusLog.run_path("2026-12-03T031700Z.json"),
        )
        for name in ["../index.json", "latest.json", "2026-12-03.json"]:
            with self.assertRaises(ValueError, msg=name):
                StatusLog.run_path(name)

    def test_short_error(self):
        """
        test that saved error texts are ErrorFilter's message where it knows
        the text, else the raw text - both without Java stack frames
        """
        self.assertEqual(SHORT_429, RunDocument.short_error(BLAZEGRAPH_429))
        for raw in [VIRTUOSO, FORBIDDEN] + INCOMPLETE:
            self.assertEqual(raw, RunDocument.short_error(raw))
        for nl, tab in (("\\n", "\\t"), ("\n", "    ")):
            raw = TRACE_HEAD + TRACE_BODY.format(nl=nl, tab=tab)
            self.assertEqual(
                TRACE_HEAD
                + "java.lang.RuntimeException: Service URI"
                + " https://orkg.org/triplestore is not allowed"
                + f"{nl}Caused by: java.lang.Exception: blocked{nl}'",
                RunDocument.short_error(raw),
                repr(nl),
            )
        self.assertIsNone(RunDocument.short_error(None))

    def test_document_saves_short_errors(self):
        """
        test that every error the file saves is shortened: a state, a
        federated query, and the plain query of a source that failed
        """
        started = datetime(2026, 12, 3, 3, 17, tzinfo=timezone.utc)
        run = made_up_run(self.endpoints, started, StatusLog.SCHEDULED)
        first, second = list(self.endpoints.get_endpoints())
        run.federation[first] = {first: BLAZEGRAPH_429}
        run.federation[second][first] = BLAZEGRAPH_429
        state = run.states[second]
        state.status, state.success = UpdateState.UNREACHABLE, False
        state.error = BLAZEGRAPH_429
        document = RunDocument.to_document(run, self.endpoints)
        self.assertEqual(
            {
                f"availability-{second}": SHORT_429,
                f"tripleCount-{second}": SHORT_429,
                f"federation-{first}-{second}": RunDocument.PLAIN_FAILED + SHORT_429,
                f"federation-{second}-{first}": SHORT_429,
            },
            by_name(document, "error"),
        )
        self.assertEqual([], StatusFormat.problems(document))
