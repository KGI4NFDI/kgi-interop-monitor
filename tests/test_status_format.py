"""
Created on 2026-12-03

@author: danielviladrich
"""

import copy
from typing import Any, Callable, Dict

from basemkit.basetest import Basetest

from kgi_interop_monitor.status_format import StatusFormat


class TestStatusFormat(Basetest):
    def setUp(self, debug=False, profile=True):
        Basetest.setUp(self, debug=debug, profile=profile)
        self.example = StatusFormat.example()

    def assertRejected(
        self, change: Callable[[Dict[str, Any]], None], problem_part: str
    ):
        doc = copy.deepcopy(self.example)
        change(doc)
        problems = StatusFormat.problems(doc)
        if self.debug:
            print(problems)
        self.assertTrue(
            any(problem_part in problem for problem in problems),
            f"'{problem_part}' not in {problems}",
        )

    def obs(self, doc: Dict[str, Any], index: int) -> Dict[str, Any]:
        obs = doc["run"]["observations"][index]
        return obs

    def test_example_is_valid(self):
        self.assertEqual([], StatusFormat.problems(self.example))

    def test_value_not_a_number(self):
        self.assertRejected(
            lambda doc: self.obs(doc, 1).update(value="1234567"), "not a number"
        )

    def test_time_without_time_zone(self):
        self.assertRejected(
            lambda doc: self.obs(doc, 0).update(checked="2026-12-01T06:00:04"),
            "time zone",
        )

    def test_unknown_state(self):
        self.assertRejected(
            lambda doc: self.obs(doc, 0).update(state="okay"), "unknown state"
        )

    def test_federation_without_target(self):
        self.assertRejected(
            lambda doc: self.obs(doc, 3).pop("target"), "federation result has a"
        )

    def test_tested_without_query_or_probed_url(self):
        expected = "a tested result has"
        self.assertRejected(lambda doc: self.obs(doc, 0).pop("query"), expected)
        self.assertRejected(lambda doc: self.obs(doc, 0).pop("probedURL"), expected)
        self.assertRejected(
            lambda doc: self.obs(doc, 4).update(query="https://example.org/q.rq"),
            expected,
        )

    def test_run_neither_scheduled_nor_manual(self):
        expected = "is not either scheduled or manual"
        self.assertRejected(lambda doc: doc["run"].pop("trigger"), expected)
        self.assertRejected(lambda doc: doc["run"].update(trigger="daily"), expected)

    def test_not_one_url(self):
        expected = "not one http(s) URL"
        for value in (
            "https://orkg.org/triplestore; https://orkg.org/sparql",
            "work in progress",
        ):
            self.assertRejected(
                lambda doc: doc["services"][0].update(registeredURL=value), expected
            )
        self.assertRejected(
            lambda doc: self.obs(doc, 0).update(probedURL="ftp://a.example.org/sparql"),
            expected,
        )
