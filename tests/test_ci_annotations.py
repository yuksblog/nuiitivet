"""A failed test is named in an annotation on a GitHub runner, and nowhere else."""

from __future__ import annotations

from pathlib import Path
from typing import List

import pytest

from tests.helpers.ci_annotations import annotation

_PLUGIN = ("-p", "tests.helpers.ci_annotations", "-p", "no:asyncio")

_FAILING = """
    def test_broken():
        assert 1 == 2, "one, not two: 50%"

    def test_fine():
        pass
"""


def _errors(result: pytest.RunResult, capsys: pytest.CaptureFixture[str]) -> List[str]:
    """The annotation lines of the sub-session.

    The sub-session's output is dropped from this test's own: printed in a
    failure report on a runner, its ``::error`` lines would become annotations.
    """
    capsys.readouterr()
    return [line for line in result.outlines if line.startswith("::error ")]


def test_an_annotation_carries_the_test_and_the_first_line_of_its_failure() -> None:
    line = annotation("tests/a.py::test_x[1,2]", "tests/a.py", 7, "AssertionError: 50% off\nassert 1 == 2")

    assert line == "::error file=tests/a.py,line=7,title=tests/a.py%3A%3Atest_x[1%2C2]::AssertionError: 50%25 off"


def test_a_failed_test_is_annotated_on_a_github_runner(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    pytester.makepyfile(_FAILING)

    result = pytester.runpytest_inprocess(*_PLUGIN)
    errors = _errors(result, capsys)

    result.assert_outcomes(passed=1, failed=1)
    assert len(errors) == 1
    assert "title=test_a_failed_test_is_annotated_on_a_github_runner.py%3A%3Atest_broken::" in errors[0]
    assert errors[0].endswith("::AssertionError: one, not two: 50%25")


def test_a_parallel_run_annotates_what_its_workers_failed(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    # The sub-session starts in a temporary directory: it finds the plugin by the repository's path.
    monkeypatch.setenv("PYTHONPATH", str(Path(__file__).resolve().parents[1]))
    pytester.makepyfile(_FAILING)

    result = pytester.runpytest_subprocess(*_PLUGIN, "-n", "2")
    errors = _errors(result, capsys)

    result.assert_outcomes(passed=1, failed=1)
    assert len(errors) == 1 and "test_broken" in errors[0]


def test_nothing_is_annotated_off_a_github_runner(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    pytester.makepyfile(_FAILING)

    result = pytester.runpytest_inprocess(*_PLUGIN)

    assert _errors(result, capsys) == []
