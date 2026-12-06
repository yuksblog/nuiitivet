"""A function edited by a save that ran only at the app's start is reported as ran at start."""

from __future__ import annotations

import importlib
import sys
import threading
from pathlib import Path
from types import CodeType, FunctionType, ModuleType
from typing import Iterator

import pytest

from nuiitivet.dev.controller import HotReloadController, _watch
from nuiitivet.dev.patcher import DeferredEdits, LivingObjects, patch_bodies
from nuiitivet.dev.startup_calls import StartupCalls

SOURCE = '''\
def create_services():
    return {"port": 1}


def build():
    return "screen"


def main():
    services = create_services()
    return services, build()


def in_a_thread(done):
    def run():
        done.append(create_services())

    worker = __import__("threading").Thread(target=run)
    worker.start()
    worker.join()
'''

EDIT_SERVICES = ('return {"port": 1}', 'return {"port": 2}')
EDIT_SERVICES_AGAIN = ('return {"port": 2}', 'return {"port": 3}')
EDIT_BUILD = ('return "screen"', 'return "screen 2"')

Rewritten = list[tuple[FunctionType, CodeType]]


@pytest.fixture
def app_dir(tmp_path: Path) -> Iterator[Path]:
    """The app's directory, on ``sys.path``."""
    directory = tmp_path / "app"
    directory.mkdir()
    sys.path.insert(0, str(directory))
    try:
        yield directory
    finally:
        sys.path.remove(str(directory))
        sys.modules.pop("startup_app", None)


def _load(directory: Path) -> ModuleType:
    (directory / "startup_app.py").write_text(SOURCE, encoding="utf-8")
    importlib.invalidate_caches()
    return importlib.import_module("startup_app")


def _save(module: ModuleType, source: str, edit: tuple[str, str]) -> tuple[str, Rewritten]:
    edited = source.replace(*edit)
    return edited, patch_bodies(module, source, edited)


def _started(directory: Path) -> tuple[ModuleType, StartupCalls]:
    module = _load(directory)
    calls = StartupCalls(directory)
    with calls.at_start():
        module.main()
    return module, calls


def test_an_edit_to_a_function_main_called_is_reported(app_dir: Path) -> None:
    module, calls = _started(app_dir)

    _source, rewritten = _save(module, SOURCE, EDIT_SERVICES)
    watch = calls.watch(rewritten)
    module.build()
    started = watch.stop()

    assert started == {"startup_app.create_services"}
    assert DeferredEdits(rewritten).report(started) == {"startup_app.create_services": "ran at start"}


def test_an_edit_to_a_function_the_rebuild_calls_is_not_reported(app_dir: Path) -> None:
    module, calls = _started(app_dir)

    _source, rewritten = _save(module, SOURCE, EDIT_BUILD)
    watch = calls.watch(rewritten)
    module.build()

    assert watch.stop() == set()


def test_a_second_save_to_the_same_function_is_reported_again(app_dir: Path) -> None:
    module, calls = _started(app_dir)
    source, rewritten = _save(module, SOURCE, EDIT_SERVICES)
    calls.watch(rewritten).stop()

    _source, rewritten = _save(module, source, EDIT_SERVICES_AGAIN)

    assert calls.watch(rewritten).stop() == {"startup_app.create_services"}


def test_a_function_that_ran_in_the_rebuild_is_not_reported_on_the_next_save(app_dir: Path) -> None:
    module, calls = _started(app_dir)
    source, rewritten = _save(module, SOURCE, EDIT_SERVICES)
    watch = calls.watch(rewritten)
    module.create_services()
    watch.stop()

    _source, rewritten = _save(module, source, EDIT_SERVICES_AGAIN)

    assert calls.watch(rewritten).stop() == set()


def test_a_function_that_did_not_run_at_the_start_is_not_reported(app_dir: Path) -> None:
    module = _load(app_dir)
    calls = StartupCalls(app_dir)
    with calls.at_start():
        module.build()

    _source, rewritten = _save(module, SOURCE, EDIT_SERVICES)

    assert calls.watch(rewritten).stop() == set()


def test_a_function_outside_the_app_directory_is_not_recorded(app_dir: Path, tmp_path: Path) -> None:
    module = _load(app_dir)
    calls = StartupCalls(tmp_path / "elsewhere")
    with calls.at_start():
        module.main()

    _source, rewritten = _save(module, SOURCE, EDIT_SERVICES)

    assert calls.watch(rewritten).stop() == set()


def test_a_function_main_ran_on_a_thread_it_started_is_recorded(app_dir: Path) -> None:
    module = _load(app_dir)
    calls = StartupCalls(app_dir)
    done: list[object] = []
    with calls.at_start():
        module.in_a_thread(done)

    _source, rewritten = _save(module, SOURCE, EDIT_SERVICES)

    assert done == [{"port": 1}]
    assert "startup_app.create_services" in calls.watch(rewritten).stop()


def test_recording_and_watching_leave_no_hook_behind(app_dir: Path) -> None:
    module, calls = _started(app_dir)
    _source, rewritten = _save(module, SOURCE, EDIT_SERVICES)
    calls.watch(rewritten).stop()

    assert sys.getprofile() is None
    assert threading.getprofile() is None
    monitoring = getattr(sys, "monitoring", None)
    if monitoring is not None:
        assert all(monitoring.get_tool(tool) is None for tool in (2, 3, 4))


INIT_SOURCE = '''\
def open_port():
    return 1


class Service:
    def __init__(self):
        self.port = open_port()
'''


def test_an_init_edit_with_living_objects_is_counted_not_reported_as_ran_at_start(app_dir: Path) -> None:
    (app_dir / "startup_init.py").write_text(INIT_SOURCE, encoding="utf-8")
    importlib.invalidate_caches()
    module = importlib.import_module("startup_init")
    try:
        calls = StartupCalls(app_dir)
        with calls.at_start():
            made = module.Service()
        before = LivingObjects([module.Service])

        edited = INIT_SOURCE.replace("self.port = open_port()", "self.port = int(open_port())")
        rewritten = patch_bodies(module, INIT_SOURCE, edited)
        started = calls.watch(rewritten).stop()

        assert started == {"startup_init.Service.__init__"}
        assert DeferredEdits(rewritten, before=before).report(started) == {"startup_init.Service.__init__": 1}
        del made
    finally:
        sys.modules.pop("startup_init", None)


@pytest.mark.skipif(not hasattr(sys, "monitoring"), reason="sys.monitoring arrived in Python 3.12")
def test_with_every_monitoring_id_taken_nothing_is_reported(app_dir: Path) -> None:
    monitoring = getattr(sys, "monitoring")
    module, calls = _started(app_dir)
    _source, rewritten = _save(module, SOURCE, EDIT_SERVICES)
    taken = [tool for tool in (2, 3, 4) if monitoring.get_tool(tool) is None]
    for tool in taken:
        monitoring.use_tool_id(tool, "someone else")
    try:
        assert calls.watch(rewritten).stop() == set()
    finally:
        for tool in taken:
            monitoring.free_tool_id(tool)


def test_a_reload_that_raises_leaves_no_hook_behind(app_dir: Path) -> None:
    module, calls = _started(app_dir)
    _source, rewritten = _save(module, SOURCE, EDIT_SERVICES)
    controller = HotReloadController.__new__(HotReloadController)
    controller._watch = None

    def interrupted() -> None:
        controller._watch = calls.watch(rewritten)
        raise KeyboardInterrupt

    controller._reload_tree = interrupted  # type: ignore[method-assign]
    with pytest.raises(KeyboardInterrupt):
        controller._reload()

    assert sys.getprofile() is None
    assert threading.getprofile() is None
    monitoring = getattr(sys, "monitoring", None)
    if monitoring is not None:
        assert all(monitoring.get_tool(tool) is None for tool in (2, 3, 4))


def test_a_watch_that_cannot_start_does_not_fail_the_save() -> None:
    class _Broken:
        def watch(self, rewritten: object) -> object:
            raise RuntimeError("no hook")

    assert _watch(_Broken(), []) is None  # type: ignore[arg-type]


WIDGET_SOURCE = '''\
import nuiitivet.material as nv


class Details(nv.ComposableWidget):
    def build(self):
        return nv.Text("details")
'''


def test_a_widget_method_is_not_reported_when_the_rebuild_does_not_reach_its_widget(app_dir: Path) -> None:
    """A dialog's content built at the start and closed since: its next build runs the edit."""
    (app_dir / "startup_widget.py").write_text(WIDGET_SOURCE, encoding="utf-8")
    importlib.invalidate_caches()
    module = importlib.import_module("startup_widget")
    try:
        calls = StartupCalls(app_dir)
        with calls.at_start():
            module.Details().build()

        rewritten = patch_bodies(module, WIDGET_SOURCE, WIDGET_SOURCE.replace('"details"', '"more details"'))

        assert calls.watch(rewritten).stop() == set()
    finally:
        sys.modules.pop("startup_widget", None)
