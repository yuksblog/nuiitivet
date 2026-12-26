"""Under ``python -m nuiitivet.dev run``, ``App(on_exit=...)`` runs once when the app exits, not at startup.

The runner runs its real loop, headless (``tests/helpers/headless_run.py``).
The app records to a file: the code after its ``run()`` and its ``on_exit``.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable, Iterator, List

import pytest

from nuiitivet.dev import source
from nuiitivet.dev.__main__ import _parse_args, _run
from nuiitivet.dev.controller import HotReloadController
from nuiitivet.dev.restart import Restarter
from nuiitivet.dev.session import set_dev_session
from nuiitivet.runtime.window import Window
from tests.helpers.headless_run import stand_in_display

_APP_MODULE = "on_exit_app"

# The issue's entry: cleanup after run() is right in production, and runs at startup under the dev runner.
_APP_SOURCE = """
import os

from nuiitivet.layout.container import Container
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window

WIDTH = {width}


def _record(line):
    with open(os.environ["ON_EXIT_LOG"], "a") as log:
        log.write(line + "\\n")


def main():
    app = App(Window(content=lambda: Container(width=WIDTH), width=120, height=80), on_exit=lambda: _record("on_exit"))
    try:
        app.run()
    finally:
        _record("after run()")
"""

Drive = Callable[[Restarter, Any, HotReloadController], None]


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
        sys.modules.pop(_APP_MODULE, None)


def _run_driven(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, drive: Drive) -> List[str]:
    """Run the app under the dev runner; ``drive`` runs inside its loop once the windows are up."""
    log = tmp_path / "on_exit.log"
    log.write_text("")
    monkeypatch.setenv("ON_EXIT_LOG", str(log))
    app_file = tmp_path / f"{_APP_MODULE}.py"
    app_file.write_text(_APP_SOURCE.format(width=40))

    def _realize(_owner: Any, _win: Window, _loop: Any, _renderer: Any = "auto") -> None:
        return None

    stand_in_display(monkeypatch, _realize)
    controllers: List[HotReloadController] = []

    class _Controller(HotReloadController):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            controllers.append(self)

    class _Restarter(Restarter):
        def started(self, app: Any) -> None:
            super().started(app)
            app._event_loop.clock.schedule_once(lambda _dt: drive(self, app, controllers[0]), 0.0)

    def _relaunch(*_args: Any, **_kwargs: Any) -> None:
        with open(log, "a") as out:
            out.write("relaunch\n")

    monkeypatch.setattr("nuiitivet.dev.__main__.HotReloadController", _Controller)
    monkeypatch.setattr("nuiitivet.dev.__main__.Restarter", _Restarter)
    monkeypatch.setattr("nuiitivet.dev.__main__.relaunch", _relaunch)
    assert _run(_parse_args(["run", str(app_file)])) == 0
    return log.read_text().splitlines()


def test_on_exit_runs_once_at_exit_while_code_after_run_ran_at_startup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, isolated_runner: None
) -> None:
    lines = _run_driven(tmp_path, monkeypatch, lambda _restarter, app, _controller: app.exit())

    assert lines == ["after run()", "on_exit"]


def test_a_restart_runs_on_exit_once_before_the_new_process_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, isolated_runner: None
) -> None:
    def _restart(restarter: Restarter, app: Any, _controller: HotReloadController) -> None:
        # What the dev bridge's /restart does on the UI thread.
        restarter.request(fresh=True)
        app.exit()

    lines = _run_driven(tmp_path, monkeypatch, _restart)

    assert lines == ["after run()", "on_exit", "relaunch"]


def test_a_hot_reload_does_not_run_on_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, isolated_runner: None
) -> None:
    def _reload_then_exit(_restarter: Restarter, app: Any, controller: HotReloadController) -> None:
        (tmp_path / f"{_APP_MODULE}.py").write_text(_APP_SOURCE.format(width=60))
        controller._reload()
        with open(tmp_path / "on_exit.log", "a") as out:
            out.write(f"reloaded, width {sys.modules[_APP_MODULE].WIDTH}\n")
        app.exit()

    lines = _run_driven(tmp_path, monkeypatch, _reload_then_exit)

    assert lines == ["after run()", "reloaded, width 60", "on_exit"]


def test_the_reload_and_the_snapshot_share_the_record_of_the_running_handlers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, isolated_runner: None
) -> None:
    shared: List[bool] = []

    def _compare_then_exit(restarter: Restarter, app: Any, controller: HotReloadController) -> None:
        shared.append(controller._writes is restarter._writes)
        app.exit()

    _run_driven(tmp_path, monkeypatch, _compare_then_exit)

    assert shared == [True]
