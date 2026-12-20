"""``python -m nuiitivet.dev run`` exits with the code the app passed to ``App.exit``."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Iterator

import pytest

from nuiitivet.dev import source
from nuiitivet.dev.__main__ import _parse_args, _run
from nuiitivet.dev.session import set_dev_session

_APP_MODULE = "exit_code_app"

# Builds an App and calls run(), as the app in the issue does; under the dev
# runner run() hands the App over and returns.
_APP_SOURCE = """
from nuiitivet.layout.container import Container
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window


def main():
    App(Window(content=Container)).run()
"""


@pytest.fixture
def isolated_runner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Undo the process-wide state ``_run`` installs; keep its files under ``tmp_path``."""
    monkeypatch.setenv("NUIITIVET_DEV_ROOT", str(tmp_path))
    saved_argv = list(sys.argv)
    saved_path = list(sys.path)
    try:
        yield
    finally:
        set_dev_session(None)
        source.uninstall()
        sys.argv[:] = saved_argv
        sys.path[:] = saved_path
        # Only the generated app: the runner's imports (pyglet, the runtime) stay shared with later tests.
        sys.modules.pop(_APP_MODULE, None)


def _run_with_loop_exit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int) -> int:
    """Run the app through the runner; its loop calls ``App.exit(code)`` and ends."""
    app_file = tmp_path / f"{_APP_MODULE}.py"
    app_file.write_text(_APP_SOURCE)

    def run_app(app: Any, **_kwargs: Any) -> None:
        app.exit(code)

    monkeypatch.setattr("nuiitivet.backends.pyglet.runner.run_app", run_app)
    return _run(_parse_args(["run", str(app_file)]))


def test_runner_returns_the_code_passed_to_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, isolated_runner: None
) -> None:
    assert _run_with_loop_exit(tmp_path, monkeypatch, 2) == 2


def test_runner_returns_zero_after_exit_with_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, isolated_runner: None
) -> None:
    assert _run_with_loop_exit(tmp_path, monkeypatch, 0) == 0
