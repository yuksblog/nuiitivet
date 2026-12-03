"""Name each failed test in a GitHub Actions annotation.

A job's log needs a token to read. Its annotations do not, so a failure seen
only on the runner can still be named.
"""

from __future__ import annotations

import os
from typing import Any

# One step shows this many error annotations.
_MOST = 10


def _data(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _property(text: str) -> str:
    return _data(text).replace(":", "%3A").replace(",", "%2C")


def annotation(nodeid: str, path: str, line: int, message: str) -> str:
    """The workflow command that marks one failed test: its id as the title, the first line of its failure.

    Args:
        nodeid: The test's id.
        path: The test's file, from the repository root.
        line: The test's line, counted from 1.
        message: The failure's text.
    """
    lines = message.strip().splitlines()
    first = lines[0] if lines else "failed"
    return f"::error file={_property(path)},line={line},title={_property(nodeid)}::{_data(first)}"


def _message(report: Any) -> str:
    crash = getattr(report.longrepr, "reprcrash", None)
    return str(getattr(crash, "message", "") or report.longrepr or "")


def pytest_terminal_summary(terminalreporter: Any) -> None:
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    reports = [*terminalreporter.stats.get("failed", []), *terminalreporter.stats.get("error", [])]
    for report in reports[:_MOST]:
        path, line, _ = report.location
        terminalreporter.write_line(annotation(report.nodeid, path, (line or 0) + 1, _message(report)))
