"""
Created on 2026-11-13

@author: danielviladrich
"""

import glob
import re
from pathlib import Path
from typing import Dict, List, Tuple

from basemkit.basetest import Basetest


class TestGithubTemplates(Basetest):
    """
    Test the issue and pull request templates in .github
    """

    def read_issue_templates(self) -> Dict[str, Tuple[Dict[str, str], str]]:
        """
        Read every issue template.

        The front matter only holds flat `key: value` lines, so it is read
        without a YAML parser.

        Returns:
            Dict[str, Tuple[Dict[str, str], str]]: the front matter fields and
            the body of each template, by path
        """
        templates = {}
        for found in sorted(glob.glob(".github/ISSUE_TEMPLATE/*.md")):
            # glob gives backslash paths on Windows
            path = Path(found).as_posix()
            with open(path, encoding="utf-8") as template_file:
                _, front_matter, body = template_file.read().split("---\n", 2)
            fields = {}
            for line in front_matter.splitlines():
                key, _, value = line.partition(":")
                fields[key.strip()] = value.strip().strip("'\"")
            templates[path] = (fields, body)
        return templates

    def test_issue_templates_have_front_matter(self):
        """
        test that every issue template has the name and about fields GitHub
        needs to offer it when a new issue is opened
        """
        templates = self.read_issue_templates()
        self.assertEqual(3, len(templates))
        for path, (fields, _) in templates.items():
            for key in ("name", "about"):
                self.assertTrue(fields.get(key), f"{path}: {key} missing")

    def test_issue_templates_ask_for_acceptance_criteria(self):
        """
        test that the standard and the epic template ask for acceptance criteria
        """
        templates = self.read_issue_templates()
        for path in (
            ".github/ISSUE_TEMPLATE/KGI_standard_issue.md",
            ".github/ISSUE_TEMPLATE/KGI_epic.md",
        ):
            _, body = templates[path]
            self.assertIn("acceptance criteria", body.lower().replace("-", " "), path)

    def read_pull_request_lines(self) -> List[str]:
        """
        Read the lines of the pull request template that GitHub shows, that is
        without its HTML comments.

        Returns:
            List[str]: the shown lines
        """
        with open(
            ".github/pull_request_template.md", encoding="utf-8"
        ) as template_file:
            text = template_file.read()
        lines = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).splitlines()
        return lines

    def checkboxes(self, lines: List[str]) -> List[str]:
        """
        Get the checkbox lines.

        Args:
            lines: the lines of a template

        Returns:
            List[str]: the lines that are checkboxes
        """
        boxes = [line for line in lines if line.startswith("- [ ] ")]
        return boxes

    def test_pull_request_template_links_an_issue(self):
        """
        test that the pull request template has the line that closes the
        linked issue when the pull request is merged
        """
        lines = self.read_pull_request_lines()
        self.assertIn("Closes #", lines)

    def test_pull_request_template_asks_for_the_tier(self):
        """
        test that the pull request template has the review tier field as one
        shown line to fill in, so that an unanswered tier is visible
        """
        lines = self.read_pull_request_lines()
        self.assertIn("**Review tier**:", lines)
        self.assertIn("Tier:", lines)

    def test_pull_request_template_asks_for_the_assignee(self):
        """
        test that the assignee has its own checkbox, without the reviewers
        """
        boxes = self.checkboxes(self.read_pull_request_lines())
        assignee = [box for box in boxes if "Assignee" in box]
        self.assertEqual(1, len(assignee), boxes)
        self.assertNotIn("Reviewer", assignee[0])

    def test_pull_request_template_asks_for_a_reviewer_if_high_tier(self):
        """
        test that a reviewer is asked for only when the tier is high
        """
        boxes = self.checkboxes(self.read_pull_request_lines())
        reviewer = [box for box in boxes if "Reviewer" in box]
        self.assertEqual(1, len(reviewer), boxes)
        self.assertIn("if the tier is high", reviewer[0])
