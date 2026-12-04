"""
The daily status log of #45: one dated file per run in a status folder, an
index of the runs and a copy of the newest

Created on 2026-12-03

@author: danielviladrich
"""

import json
import os
import re
import tempfile
from dataclasses import dataclass
from datetime import date, datetime, timezone
from importlib import metadata
from pathlib import Path
from typing import Any, Dict, List, Optional

from nscholia.endpoints import UpdateState, UpdateStateCache
from snapquery.error_filter import ErrorFilter

from kgi_interop_monitor.registration import RegistrationForm
from kgi_interop_monitor.status_format import StatusFormat

# the file name of a run: its start in UTC, to the second
RUN_NAME = re.compile(r"(\d{4})-(\d{2})-\d{2}T\d{6}Z\.json")


class StatusLog:
    """
    a status folder: runs/YYYY/MM/<UTC time>.json, one file per run,
    index.json listing the runs and latest.json, a copy of the newest run
    """

    INDEX = "index.json"
    LATEST = "latest.json"
    SCHEDULED = "scheduled"
    MANUAL = "manual"

    def __init__(self, folder: Optional[Path] = None):
        """
        constructor

        Args:
            folder: the status folder, ~/.kgi-interop-monitor/status when None
        """
        self.folder = Path(folder or self.default_folder())

    @staticmethod
    def default_folder() -> Path:
        """
        the status folder when none is set

        Returns:
            ~/.kgi-interop-monitor/status
        """
        folder = Path.home() / ".kgi-interop-monitor" / "status"
        return folder

    @staticmethod
    def utc(time: datetime) -> str:
        """
        a time as UTC, to the second

        Args:
            time: the time, with its time zone

        Returns:
            the time as YYYY-MM-DDTHH:MM:SSZ
        """
        text = time.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return text

    @staticmethod
    def run_name(started: datetime) -> str:
        """
        the file name of the run that started at the given time

        Args:
            started: the start of the run, with its time zone

        Returns:
            the file name, such as 2026-12-03T031700Z.json
        """
        name = started.astimezone(timezone.utc).strftime("%Y-%m-%dT%H%M%SZ.json")
        return name

    @staticmethod
    def run_path(name: str) -> str:
        """
        the path of a run file in the status folder

        Args:
            name: the file name of the run

        Returns:
            the path as runs/YYYY/MM/<name>

        Raises:
            ValueError: if the name is not the name of a run file
        """
        match = RUN_NAME.fullmatch(name)
        if not match:
            raise ValueError(f"not the name of a run file: {name}")
        path = f"runs/{match.group(1)}/{match.group(2)}/{name}"
        return path

    def runs(self) -> List[Dict[str, str]]:
        """
        the saved runs, as index.json lists them

        Returns:
            per run its name, path, start and trigger, oldest first
        """
        path = self.folder / self.INDEX
        runs = []
        if path.exists():
            runs = json.loads(path.read_text(encoding="utf-8"))["runs"]
        return runs

    def has_scheduled_run(self, day: date) -> bool:
        """
        whether the given UTC day already has a scheduled run

        Args:
            day: the day in UTC

        Returns:
            True if the index lists a scheduled run that started that day
        """
        prefix = day.isoformat()
        has_run = any(
            run["trigger"] == self.SCHEDULED and run["started"].startswith(prefix)
            for run in self.runs()
        )
        return has_run

    @staticmethod
    def write(path: Path, content: bytes) -> None:
        """
        write a file in one step: a temporary file next to it, renamed when
        complete

        Args:
            path: the file
            content: its content
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(f".{path.name}.part")
        part.write_bytes(content)
        os.replace(part, path)

    def save(self, document: dict, started: datetime, trigger: str) -> Path:
        """
        save one run as a new dated file, list it in index.json and copy the
        newest run to latest.json

        Args:
            document: the run in the status format
            started: the start of the run, with its time zone
            trigger: SCHEDULED or MANUAL

        Returns:
            the path of the new run file

        Raises:
            ValueError: if the document fails the format check - nothing is
                saved
            FileExistsError: if a run file of that name exists
        """
        problems = StatusFormat.problems(document)
        if problems:
            raise ValueError("the run fails the format check: " + "; ".join(problems))
        name = self.run_name(started)
        path = self.folder / self.run_path(name)
        if path.exists():
            raise FileExistsError(path)
        content = json.dumps(document, indent=1, ensure_ascii=False).encode("utf-8")
        self.write(path, content)
        runs = self.runs() + [
            {
                "name": name,
                "path": self.run_path(name),
                "started": self.utc(started),
                "trigger": trigger,
            }
        ]
        runs.sort(key=lambda run: run["started"])
        index = json.dumps({"runs": runs}, indent=1).encode("utf-8")
        self.write(self.folder / self.INDEX, index)
        latest = (self.folder / runs[-1]["path"]).read_bytes()
        self.write(self.folder / self.LATEST, latest)
        return path


@dataclass
class Run:
    """
    one run of the check: the state of every endpoint and the federation
    matrix, as the dashboard measures them
    """

    started: datetime
    ended: datetime
    trigger: str
    # by registry id
    states: Dict[str, UpdateState]
    # as Endpoints.check_federation returns it
    federation: Dict[str, Dict[str, Optional[str]]]
    # the UTC time of each answer of the federation check, keyed alike
    federation_times: Dict[str, Dict[str, datetime]]

    @classmethod
    def measure(
        cls, endpoints: Any, trigger: str, started: Optional[datetime] = None
    ) -> "Run":
        """
        measure the endpoint states with nicescholia's UpdateStateCache, as
        the Endpoint page does, then run the federation check

        Args:
            endpoints: the endpoints to measure, an Endpoints of nicekgi
            trigger: StatusLog.SCHEDULED or StatusLog.MANUAL
            started: the start of the run, now when None

        Returns:
            the run
        """
        started = started or datetime.now(timezone.utc).replace(microsecond=0)
        with tempfile.TemporaryDirectory() as tmp:
            cache = UpdateStateCache(cache_path=Path(tmp) / "states.json")
            states = dict(cache.refresh(endpoints, force=True))
        times = {}
        federation = endpoints.check_federation(times)
        ended = datetime.now(timezone.utc).replace(microsecond=0)
        run = cls(started, ended, trigger, states, federation, times)
        return run


class RunDocument:
    """
    a run as a file in the status format of #77
    """

    REPO = "https://github.com/KGI4NFDI/kgi-interop-monitor"
    NICESCHOLIA = "https://github.com/WolfgangFahl/nicescholia"
    STATES = {
        UpdateState.OK: "ok",
        UpdateState.QUERY_FAILED: "queryFailed",
        UpdateState.UNREACHABLE: "unreachable",
    }
    # the error of a federated query that was not sent
    PLAIN_FAILED = "not sent, the plain query failed: "
    # what snapquery's ErrorFilter returns instead of a message, such as
    # "Error: Unrecognized error format." or "Error: Virtuoso error
    # information is incomplete."
    PLACEHOLDER = re.compile(
        r"Error: (?:Unrecognized error format|.* information is incomplete)\."
    )
    # a Java stack frame: "at a.B.c(B.java:1)" or "... 3 more"
    FRAME = r"(?:at [\w$.<>/-]+\([^()\n\\]*\)|\.\.\. \d+ more)"
    # a frame on a line of its own, and one in an escaped answer body
    FRAME_LINE = re.compile(rf"^[ \t]*{FRAME}[ \t]*(?:\n|\Z)", re.MULTILINE)
    ESCAPED_FRAME = re.compile(rf"\\n(?:\\t|[ \t])*{FRAME}")

    @classmethod
    def commit(cls) -> Optional[str]:
        """
        the commit of this monitor: GITHUB_SHA in a workflow run

        Returns:
            the commit, None outside a workflow run
        """
        commit = os.environ.get("GITHUB_SHA") or None
        return commit

    @classmethod
    def nicescholia_commit(cls) -> str:
        """
        the commit of the installed nicescholia, as pip recorded it

        Returns:
            the commit, main when pip recorded none
        """
        commit = "main"
        try:
            direct_url = metadata.distribution("nicescholia").read_text(
                "direct_url.json"
            )
            commit = json.loads(direct_url or "{}").get("vcs_info", {})["commit_id"]
        except (metadata.PackageNotFoundError, KeyError, ValueError):
            pass
        return commit

    @classmethod
    def short_error(cls, raw: Optional[str]) -> Optional[str]:
        """
        the error text to save: snapquery's ErrorFilter message, else the
        raw text - either without its Java stack frames

        Args:
            raw: the error text as the query raised it, None for no error

        Returns:
            the shortened text, None for no error
        """
        error = raw
        if raw:
            try:
                error = ErrorFilter(raw).get_message(for_html=False)
            except Exception:
                # a filter failure must not stop the run
                error = None
            if not error or cls.PLACEHOLDER.fullmatch(error):
                error = raw
            error = cls.ESCAPED_FRAME.sub("", cls.FRAME_LINE.sub("", error)).strip()
        return error

    @staticmethod
    def utc(checked: Optional[str], default: datetime) -> str:
        """
        a time as nicescholia saves it - local time without a time zone - in
        UTC

        Args:
            checked: the time, None when unknown
            default: the time to use when it is unknown

        Returns:
            the time in UTC
        """
        time = default
        if checked:
            time = datetime.fromisoformat(checked).astimezone(timezone.utc)
        utc = StatusLog.utc(time)
        return utc

    @classmethod
    def to_document(cls, run: Run, endpoints: Any) -> dict:
        """
        the run as a file in the status format

        Args:
            run: the run
            endpoints: the endpoints it measured, an Endpoints of nicekgi

        Returns:
            the file as JSON

        Raises:
            ValueError: if the registry snapshot names no service for a
                measured knowledge graph
        """
        kgs = endpoints.kgs.kgs
        measured = endpoints.get_endpoints()
        commit = cls.commit()
        services, service_of = [], {}
        for key in measured:
            kg = kgs[key]
            if not kg.service:
                raise ValueError(f"the registry snapshot names no service for {key}")
            service_of[key] = kg.service
            service = {"id": kg.service, "kg": RegistrationForm.RECORD_PREFIX + key}
            if StatusFormat.is_one_url(kg.endpoint):
                service["registeredURL"] = kg.endpoint
            services.append(service)
        observations = []

        def observe(key: str, kind: str, **fields) -> None:
            observation = {"service": service_of[key], "property": kind}
            observation.update({name: v for name, v in fields.items() if v is not None})
            observations.append(observation)

        nicescholia = f"{cls.NICESCHOLIA}/blob/{cls.nicescholia_commit()}"
        for key, endpoint in measured.items():
            state = run.states[key]
            query = endpoints.update_state_query_for_endpoint(endpoint)
            tested = {
                "query": f"{nicescholia}/nscholia_examples/dashboard_queries.yaml#{query.name}",
                "probedURL": endpoint.endpoint,
                "checked": cls.utc(state.checked, run.started),
            }
            ok = state.status == UpdateState.OK
            observe(
                key,
                "availability",
                **tested,
                state=cls.STATES[state.status],
                error=None if ok else cls.short_error(state.error),
            )
            if ok and not state.error:
                observe(key, "tripleCount", **tested, value=state.triples)
            else:
                observe(
                    key,
                    "tripleCount",
                    **tested,
                    state="failed" if ok else cls.STATES[state.status],
                    error=cls.short_error(state.error),
                )
        federation_query = (
            f"{cls.REPO}/blob/{commit or 'main'}"
            "/src/kgi_interop_monitor/resources/queries/federation.rq"
        )
        for source, errors in run.federation.items():
            times = run.federation_times[source]
            plain_error = errors.get(source)
            for target in measured:
                if target == source:
                    continue
                if plain_error:
                    observe(
                        source,
                        "federation",
                        target=service_of[target],
                        checked=StatusLog.utc(times[source]),
                        state="notTested",
                        error=cls.PLAIN_FAILED + cls.short_error(plain_error),
                    )
                    continue
                error = errors[target]
                observe(
                    source,
                    "federation",
                    target=service_of[target],
                    query=federation_query,
                    probedURL=measured[source].endpoint,
                    checked=StatusLog.utc(times[target]),
                    state="failed" if error else "ok",
                    error=cls.short_error(error),
                )
        document = {
            "run": {
                "started": StatusLog.utc(run.started),
                "ended": StatusLog.utc(run.ended),
                "trigger": run.trigger,
                "software": f"{cls.REPO}/commit/{commit}" if commit else cls.REPO,
                "observations": observations,
            },
            "services": services,
        }
        return document


def check(log: StatusLog, endpoints: Any, trigger: str) -> Optional[Path]:
    """
    run the check and save it in the status folder - a scheduled run on a
    UTC day that already has one sends no query and saves nothing

    Args:
        log: the status folder
        endpoints: the endpoints to check, an Endpoints of nicekgi
        trigger: StatusLog.SCHEDULED or StatusLog.MANUAL

    Returns:
        the path of the new run file, None when the day already had its
        scheduled run

    Raises:
        FileExistsError: if the run file exists - before any query
    """
    path = None
    started = datetime.now(timezone.utc).replace(microsecond=0)
    skip = trigger == StatusLog.SCHEDULED and log.has_scheduled_run(started.date())
    if not skip:
        name = log.run_name(started)
        if (log.folder / log.run_path(name)).exists():
            raise FileExistsError(name)
        run = Run.measure(endpoints, trigger, started)
        document = RunDocument.to_document(run, endpoints)
        path = log.save(document, run.started, trigger)
    return path
