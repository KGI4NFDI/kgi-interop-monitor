"""
The daily status log of #45: each run of the check as one dated file in a
status folder, with index.json listing the runs and latest.json a copy of the
newest

Created on 2026-12-03

@author: danielviladrich
"""

import json
import os
import re
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from nscholia.endpoints import UpdateState, UpdateStateCache
from snapquery.error_filter import ErrorFilter

from kgi_interop_monitor.registration import RegistrationForm
from kgi_interop_monitor.status_format import StatusFormat

SCHEDULED = "scheduled"
MANUAL = "manual"
REPO = "https://github.com/KGI4NFDI/kgi-interop-monitor"
DASHBOARD_QUERIES = (
    "https://github.com/WolfgangFahl/nicescholia/blob/main"
    "/nscholia_examples/dashboard_queries.yaml"
)
STATES = {
    UpdateState.OK: "ok",
    UpdateState.QUERY_FAILED: "queryFailed",
    UpdateState.UNREACHABLE: "unreachable",
}
PLAIN_FAILED = "not sent, the plain query failed: "
# what snapquery's ErrorFilter returns instead of a message, such as
# "Error: Unrecognized error format." or "Error: Virtuoso error information is
# incomplete."
PLACEHOLDER = re.compile(
    r"Error: (?:Unrecognized error format|.* information is incomplete)\."
)
JAVA_FRAME = r"(?:at [\w$.<>/-]+\([^()\n\\]*\)|\.\.\. \d+ more)"
JAVA_FRAME_LINE = re.compile(rf"^[ \t]*{JAVA_FRAME}[ \t]*(?:\n|\Z)", re.MULTILINE)
ESCAPED_JAVA_FRAME = re.compile(rf"\\n(?:\\t|[ \t])*{JAVA_FRAME}")
RegistryId = str


@dataclass
class Run:
    """
    one run of the check: the state of every endpoint and the federation
    matrix, as the dashboard measures them
    """

    started: datetime
    ended: datetime
    trigger: str
    states: Dict[RegistryId, UpdateState]
    federation: Dict[RegistryId, Dict[RegistryId, Optional[str]]]
    federation_times: Dict[RegistryId, Dict[RegistryId, datetime]]


def utc(time: datetime) -> str:
    """
    a time in UTC, to the second

    Args:
        time: the time; without a time zone it is local time, as nicescholia
            saves it

    Returns:
        the time as YYYY-MM-DDTHH:MM:SSZ
    """
    text = time.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return text


def short_error(raw: Optional[str]) -> Optional[str]:
    """
    the error text to save: snapquery's ErrorFilter message, else the raw
    text, either without its Java stack frames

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
        if not error or PLACEHOLDER.fullmatch(error):
            error = raw
        error = JAVA_FRAME_LINE.sub("", error)
        error = ESCAPED_JAVA_FRAME.sub("", error).strip()
    return error


def to_document(run: Run, endpoints: Any) -> dict:
    """
    the run as a file in the status format of #77

    Args:
        run: the run
        endpoints: the endpoints it measured, an Endpoints of nicekgi

    Returns:
        the file as JSON

    Raises:
        ValueError: if the registry snapshot names no service for a measured
            knowledge graph
    """
    kgs = endpoints.kgs.kgs
    measured = endpoints.get_endpoints()
    commit = os.environ.get("GITHUB_SHA")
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

    for key, endpoint in measured.items():
        state = run.states[key]
        checked = datetime.fromisoformat(state.checked) if state.checked else None
        tested = {
            "query": f"{DASHBOARD_QUERIES}#"
            + endpoints.update_state_query_for_endpoint(endpoint).name,
            "probedURL": endpoint.endpoint,
            "checked": utc(checked or run.started),
        }
        ok = state.status == UpdateState.OK
        observe(
            key,
            "availability",
            **tested,
            state=STATES[state.status],
            error=None if ok else short_error(state.error),
        )
        if ok and not state.error:
            observe(key, "tripleCount", **tested, value=state.triples)
        else:
            observe(
                key,
                "tripleCount",
                **tested,
                state="failed" if ok else STATES[state.status],
                error=short_error(state.error),
            )
    federation_query = (
        f"{REPO}/blob/{commit or 'main'}"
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
                    checked=utc(times[source]),
                    state="notTested",
                    error=PLAIN_FAILED + short_error(plain_error),
                )
                continue
            error = errors[target]
            observe(
                source,
                "federation",
                target=service_of[target],
                query=federation_query,
                probedURL=measured[source].endpoint,
                checked=utc(times[target]),
                state="failed" if error else "ok",
                error=short_error(error),
            )
    document = {
        "run": {
            "started": utc(run.started),
            "ended": utc(run.ended),
            "trigger": run.trigger,
            "software": f"{REPO}/commit/{commit}" if commit else REPO,
            "observations": observations,
        },
        "services": services,
    }
    return document


def check(folder: Path, endpoints: Any, trigger: str) -> Optional[Path]:
    """
    measure the endpoints as the dashboard does, then save the run as a new
    dated file in the status folder, list it in index.json and copy it to
    latest.json. A scheduled run on a UTC day that already has one sends no
    query and saves nothing.

    Args:
        folder: the status folder
        endpoints: the endpoints to check, an Endpoints of nicekgi
        trigger: SCHEDULED or MANUAL

    Returns:
        the path of the new run file, None when the day already had its
        scheduled run

    Raises:
        ValueError: if the run fails the format check; nothing is saved
        FileExistsError: if the run file exists; it is not overwritten
    """
    path = None
    started = datetime.now(timezone.utc).replace(microsecond=0)
    index = folder / "index.json"
    runs = []
    if index.exists():
        runs = json.loads(index.read_text(encoding="utf-8"))["runs"]
    day = started.date().isoformat()
    day_done = trigger == SCHEDULED and any(
        run["trigger"] == SCHEDULED and run["started"].startswith(day) for run in runs
    )
    if not day_done:
        with tempfile.TemporaryDirectory() as tmp:
            cache = UpdateStateCache(cache_path=Path(tmp) / "states.json")
            states = dict(cache.refresh(endpoints, force=True))
        times = {}
        federation = endpoints.check_federation(times)
        ended = datetime.now(timezone.utc).replace(microsecond=0)
        run = Run(started, ended, trigger, states, federation, times)
        document = to_document(run, endpoints)
        problems = StatusFormat.problems(document)
        if problems:
            raise ValueError("the run fails the format check: " + "; ".join(problems))
        content = json.dumps(document, indent=1, ensure_ascii=False).encode("utf-8")
        name = started.strftime("runs/%Y/%m/%Y-%m-%dT%H%M%SZ.json")
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as file:
            file.write(content)
        runs.append({"path": name, "started": utc(started), "trigger": trigger})
        index.write_bytes(json.dumps({"runs": runs}, indent=1).encode("utf-8"))
        (folder / "latest.json").write_bytes(content)
    return path
