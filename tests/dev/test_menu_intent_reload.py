"""A menu made in main() with intents: the content keeps its State values, and the entry its handler."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterator, List
from unittest import mock

import pytest

from nuiitivet.dev.controller import HotReloadController
from nuiitivet.dev.reloader import ReloadResult
from nuiitivet.dev.restart import Restarter
from nuiitivet.layout.column import Column
from nuiitivet.material.text import Text
from nuiitivet.menubar.model import MenuBar
from nuiitivet.menus import MenuEntry
from nuiitivet.modifiers.on_intent import on_intent
from nuiitivet.observable import State
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from nuiitivet.widgeting.view_model import ViewModel, flush_view_model_stops
from nuiitivet.widgeting.widget import ComposableWidget, Widget


def _define_intent() -> type:
    """Define the intent's class anew, as a hot reload of its module does."""

    class Increment:
        pass

    return Increment


class CounterViewModel(ViewModel):
    def __init__(self) -> None:
        super().__init__()
        self.count = State(0)

    def increment(self) -> None:
        self.count.value += 1


class _Run:
    """One run of ``main()``: the window, its menu and the roots built in it."""

    def __init__(self) -> None:
        self.intent = _define_intent()
        self.roots: List[Any] = []
        run = self

        class Root(ComposableWidget):
            def __init__(self) -> None:
                super().__init__(width="wt", height="wt")
                self.vm = CounterViewModel()
                run.roots.append(self)

            def build(self) -> Widget:
                return Column([Text(self.vm.count.map(str))]).modifier(
                    on_intent(run.intent, lambda _: self.vm.increment())
                )

        self.entry = MenuEntry("Increment", intent=self.intent())
        menu = MenuBar([MenuEntry("Edit", submenu=[self.entry])])
        self.app = App(Window(content=Root, width=200, height=100, menu=menu))
        self.app._build_windows()
        self._reloads = HotReloadController(self.window, Path("."), Root)

    @property
    def window(self) -> Window:
        return self.app._main_window

    @property
    def count(self) -> int:
        return int(self.roots[-1].vm.count.value)

    def choose(self) -> None:
        self.window._menubar_controller.activate(self.entry)

    def reload(self) -> None:
        self.intent = _define_intent()
        with mock.patch.object(self._reloads._reloader, "reload", return_value=ReloadResult()):
            self._reloads._reload()

    def close(self) -> None:
        for window in list(self.app.windows):
            window.close()
        flush_view_model_stops()


@pytest.fixture
def runs() -> Iterator[List[_Run]]:
    made: List[_Run] = []
    yield made
    for run in made:
        run.close()


def test_the_first_reload_keeps_the_count_and_the_entry_works_on(runs: List[_Run]) -> None:
    run = _Run()
    runs.append(run)
    for _ in range(3):
        run.choose()
    assert run.count == 3

    run.reload()
    assert len(run.roots) == 2
    assert run.count == 3
    # The menu still holds an instance of the class the reload replaced.
    assert type(run.entry.intent) is not run.intent
    run.choose()
    assert run.count == 4


def test_a_restart_after_a_reload_keeps_the_count(runs: List[_Run], tmp_path: Path) -> None:
    run = _Run()
    runs.append(run)
    restarter = Restarter(tmp_path / ".nuiitivet", tmp_path, None)
    restarter.started(run.app)
    run.choose()
    run.reload()
    run.choose()
    restarter.snapshot(run.app)
    run.close()

    pending = restarter.restoring()
    with pending.mounting() as roots:
        after = _Run()
        runs.append(after)
        pending.show(after.app)
    report = pending.finish(after.app, roots)

    assert after.count == 2
    assert report["not_on_screen"] == []
