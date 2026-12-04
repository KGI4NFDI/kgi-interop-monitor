"""
Created on 2026-12-03

@author: danielviladrich
"""

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


class StatusFormat:
    STATES = ("ok", "failed", "queryFailed", "unreachable", "notTested")
    TRIGGERS = ("scheduled", "manual")

    @classmethod
    def example(cls) -> Dict[str, Any]:
        """
        the example file, with invented services

        Returns:
            the parsed resources/status/example.json
        """
        path = Path(__file__).parent / "resources" / "status" / "example.json"
        with open(path, encoding="utf-8") as stream:
            example = json.load(stream)
        return example

    @classmethod
    def is_one_url(cls, text: Any) -> bool:
        """
        is the text one absolute http(s) URL?

        Args:
            text: a field value

        Returns:
            True if it is a string with scheme http or https, a host and no
            white space
        """
        is_url = isinstance(text, str) and bool(
            re.fullmatch(r"https?://[^\s/]+\S*", text)
        )
        return is_url

    @classmethod
    def has_time_zone(cls, text: Any) -> bool:
        """
        is the text an ISO 8601 time with a time zone?

        Args:
            text: a field value

        Returns:
            True if it parses as a time and names its time zone
        """
        try:
            has_zone = datetime.fromisoformat(text).tzinfo is not None
        except (TypeError, ValueError):
            has_zone = False
        return has_zone

    @classmethod
    def problems(cls, doc: Dict[str, Any]) -> List[str]:
        """
        check a status file against the format

        Args:
            doc: the parsed JSON of the file

        Returns:
            its problems, empty when the file is valid
        """
        problems = []
        run = doc.get("run", {})
        if run.get("trigger") not in cls.TRIGGERS:
            problems.append("the run is not either scheduled or manual")
        times = [run.get("started"), run.get("ended")]
        urls = [
            service["registeredURL"]
            for service in doc.get("services", [])
            if "registeredURL" in service
        ]
        for index, obs in enumerate(run.get("observations", [])):
            where = f"observation {index}"
            times.append(obs.get("checked"))
            if "probedURL" in obs:
                urls.append(obs["probedURL"])
            if "state" in obs and obs["state"] not in cls.STATES:
                problems.append(f"{where} has the unknown state {obs['state']}")
            if "value" in obs and type(obs["value"]) not in (int, float):
                problems.append(f"{where}: the value is not a number: {obs['value']!r}")
            if (obs.get("property") == "federation") != ("target" in obs):
                problems.append(
                    f"{where}: a federation result has a target, others none"
                )
            tested = obs.get("state") != "notTested"
            for key in ("query", "probedURL"):
                if (key in obs) != tested:
                    problems.append(
                        f"{where}: a tested result has {key}, notTested none"
                    )
        problems += [
            f"not a time with a time zone: {time}"
            for time in times
            if not cls.has_time_zone(time)
        ]
        problems += [
            f"not one http(s) URL: {url}" for url in urls if not cls.is_one_url(url)
        ]
        return problems
