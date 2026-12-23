"""The agent's snapshot and its restore in a new process: what comes back, and what is left out and reported."""

from __future__ import annotations

import asyncio
import atexit
import gc
import importlib
import linecache
import os
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Iterator, Optional
from unittest import mock

import pytest

from nuiitivet.dev.bridge import dev_directory
from nuiitivet.dev.client import BridgeClient, BridgeNotFoundError
from nuiitivet.dev.restart import HandlerWrites, Restarter, _is_app_class, relaunch, report_lines
from nuiitivet.material.overlay import MaterialOverlay
from nuiitivet.material.text import Text
from nuiitivet.material.window import MaterialWindow
from nuiitivet.navigation.navigator import Navigator
from nuiitivet.observable.value import State, set_write_listener
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from nuiitivet.widgeting.callbacks import schedule_handler, set_handler_task_listener
from nuiitivet.widgeting.view_model import flush_view_model_stops
from nuiitivet.widgeting.widget import ComposableWidget, Widget


@dataclass(frozen=True)
class HomeIntent:
    pass


@dataclass(frozen=True)
class NextIntent:
    n: int


@dataclass(frozen=True)
class DetailsIntent:
    item: str


class Home(ComposableWidget):
    def __init__(self, value: Any = 0) -> None:
        super().__init__()
        self.page = State(0)
        self.value = State(value)
        self.loading = State(False)
        self.held: Any = None

    def build(self) -> Widget:
        return Text(self.page.map(str))


class Next(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.ticks = State(0)

    def build(self) -> Widget:
        return Text(self.ticks.map(str))


class _Screens:
    """The windows one run of ``main()`` builds, and the widgets in them."""

    def __init__(self, value: Any = 0) -> None:
        self.homes: list[Home] = []
        self.nexts: list[Next] = []

        def home(_intent: HomeIntent) -> Home:
            built = Home(value)
            self.homes.append(built)
            return built

        def next_(_intent: NextIntent) -> Next:
            built = Next()
            self.nexts.append(built)
            return built

        def overlay() -> MaterialOverlay:
            return MaterialOverlay(intents={DetailsIntent: lambda i: Text(i.item)})

        window = MaterialWindow(
            content=lambda: Navigator.intents(initial=HomeIntent(), routes={HomeIntent: home, NextIntent: next_}),
            width=200,
            height=100,
            overlay=overlay,
        )
        self.app = App(window)
        self.app._build_windows()

    @property
    def window(self) -> Window:
        return self.app._main_window

    @property
    def home(self) -> Home:
        return self.homes[-1]

    def dialogs(self) -> list[str]:
        overlay = self.window._overlay
        assert overlay is not None
        return [record.intent.item for record in overlay._intent_records()]

    def close(self) -> None:
        for window in list(self.app.windows):
            window.close()
        flush_view_model_stops()


@pytest.fixture
def screens() -> Iterator[Callable[..., _Screens]]:
    opened: list[_Screens] = []

    def open_(value: Any = 0) -> _Screens:
        made = _Screens(value)
        opened.append(made)
        return made

    yield open_
    for made in opened:
        made.close()


def _restarter(tmp_path: Path, writes: Optional[HandlerWrites] = None) -> Restarter:
    return Restarter(tmp_path / ".nuiitivet", tmp_path, writes)


def _restore(restarter: Restarter, make: Callable[[], _Screens]) -> tuple[_Screens, dict[str, Any]]:
    """Run ``make`` as a restarted ``main()``: inside the restore, as the dev runner does."""
    pending = restarter.restoring()
    with pending.mounting() as roots:
        made = make()
        pending.show(made.app)
    return made, pending.finish(made.app, roots)


def test_a_restart_brings_back_values_routes_dialogs_and_the_window_size(
    tmp_path: Path, screens: Callable[..., _Screens]
) -> None:
    before = screens()
    restarter = _restarter(tmp_path)
    restarter.started(before.app)
    before.home.page.value = 2
    before.window.navigator.push(NextIntent(1))
    before.nexts[-1].ticks.value = 3
    overlay = before.window._overlay
    assert isinstance(overlay, MaterialOverlay)
    overlay.dialog(DetailsIntent("b"))
    before.window.width, before.window.height = 320, 240

    taken = restarter.snapshot(before.app)
    before.close()
    after, report = _restore(restarter, screens)

    assert (taken["routes"], taken["dialogs"], taken["skipped"]) == (1, 1, [])
    assert after.home.page.value == 2
    assert after.nexts[-1].ticks.value == 3
    assert after.dialogs() == ["b"]
    assert (after.window.width, after.window.height) == (320, 240)
    assert report["restored"]["routes"] == 1
    assert report["restored"]["dialogs"] == 1
    assert report["skipped"] == []
    assert report["not_on_screen"] == []


def test_a_dialog_whose_result_is_awaited_is_reported_by_its_intent(
    tmp_path: Path, screens: Callable[..., _Screens]
) -> None:
    before = screens()
    restarter = _restarter(tmp_path)
    restarter.started(before.app)
    overlay = before.window._overlay
    assert isinstance(overlay, MaterialOverlay)

    async def scenario() -> dict[str, Any]:
        handle = overlay.dialog(DetailsIntent("awaited"))
        waiter = asyncio.ensure_future(_wait(handle))
        await asyncio.sleep(0)
        taken = restarter.snapshot(before.app)
        waiter.cancel()
        return taken

    taken = asyncio.run(scenario())

    assert taken["dialogs"] == 0
    assert taken["skipped"] == [
        {"what": "dialog", "where": f"{__name__}.DetailsIntent", "reason": "its result is awaited"}
    ]


async def _wait(handle: Any) -> Any:
    return await handle


@pytest.mark.parametrize("frozen", [False, True], ids=["heap", "frozen heap"])
def test_a_dialog_whose_handle_is_held_is_reported_and_a_free_one_is_kept(
    tmp_path: Path, screens: Callable[..., _Screens], frozen: bool
) -> None:
    before = screens()
    restarter = _restarter(tmp_path)
    restarter.started(before.app)
    overlay = before.window._overlay
    assert isinstance(overlay, MaterialOverlay)
    if frozen:
        # As the GC pacer leaves it: the widget that holds the handle was built before the freeze.
        gc.freeze()
    try:
        before.home.held = overlay.dialog(DetailsIntent("held"))
        overlay.dialog(DetailsIntent("free"))
        taken = restarter.snapshot(before.app)
    finally:
        gc.unfreeze()

    assert taken["dialogs"] == 1
    assert [(item["what"], item["reason"]) for item in taken["skipped"]] == [("dialog", "its handle is held")]


def test_a_value_that_does_not_pickle_is_skipped_alone(tmp_path: Path, screens: Callable[..., _Screens]) -> None:
    before = screens()
    restarter = _restarter(tmp_path)
    restarter.started(before.app)
    before.home.page.value = 4
    before.home.value.value = lambda: None

    taken = restarter.snapshot(before.app)
    before.close()
    after, _report = _restore(restarter, screens)

    assert [(item["what"], item["where"].split(" ")[0]) for item in taken["skipped"]] == [("value", "Home.value")]
    assert after.home.page.value == 4


def test_a_value_of_an_unrelated_type_is_skipped(tmp_path: Path, screens: Callable[..., _Screens]) -> None:
    before = screens()
    restarter = _restarter(tmp_path)
    restarter.started(before.app)
    before.home.value.value = 1.5

    restarter.snapshot(before.app)
    before.close()
    numbers, _report = _restore(restarter, lambda: screens(0))
    numbers.close()
    text, report = _restore(restarter, lambda: screens(""))

    assert numbers.home.value.value == 1.5
    assert text.home.value.value == ""
    assert report["skipped"][0]["reason"] == "holds float; the State now starts with str"


def test_a_value_whose_widget_is_gone_is_listed_not_on_screen(
    tmp_path: Path, screens: Callable[..., _Screens]
) -> None:
    before = screens()
    restarter = _restarter(tmp_path)
    restarter.started(before.app)
    before.window.navigator.push(NextIntent(1))
    before.nexts[-1].ticks.value = 3
    before.window.navigator._restore_log.clear()

    restarter.snapshot(before.app)
    before.close()
    _after, report = _restore(restarter, screens)

    assert [where.split(" ")[0] for where in report["not_on_screen"]] == ["Next.ticks"]


def test_a_window_opened_after_start_is_reported(tmp_path: Path, screens: Callable[..., _Screens]) -> None:
    before = screens()
    restarter = _restarter(tmp_path)
    restarter.started(before.app)
    later = Window(content=lambda: Text("later"), width=100, height=100).open()

    taken = restarter.snapshot(before.app)

    assert [(item["what"], item["where"], item["reason"]) for item in taken["skipped"]] == [
        ("window", str(later.id), "opened after start")
    ]


_SHAPES_V1 = """
from dataclasses import dataclass


@dataclass(frozen=True)
class Item:
    name: str


class Plain:
    def __init__(self, name):
        self.name = name


class Slotted:
    __slots__ = ("name",)

    def __init__(self, name):
        self.name = name
"""


@pytest.fixture
def shapes(tmp_path: Path) -> Iterator[Callable[[str], ModuleType]]:
    """An app module on disk under ``tmp_path``; calling the fixture with a new source reloads it."""
    path = tmp_path / "restart_shapes.py"
    path.write_text(_SHAPES_V1, encoding="utf-8")
    sys.path.insert(0, str(tmp_path))
    module = importlib.import_module("restart_shapes")

    def edit(source: str) -> ModuleType:
        path.write_text(source, encoding="utf-8")
        linecache.clearcache()
        return importlib.reload(module)

    try:
        yield edit
    finally:
        sys.path.remove(str(tmp_path))
        sys.modules.pop("restart_shapes", None)


@pytest.mark.parametrize(
    ("make", "edited", "kept"),
    [
        ("Item('b')", "    name: str\n    price: int = 0\n", True),
        ("Item('b')", "    name: str\n    price: int\n", False),
        ("Item('b')", "    name: str\n    tags: list = field(default_factory=list)\n", False),
        ("Plain('b')", None, False),
        ("Slotted('b')", None, False),
    ],
)
def test_a_value_whose_class_gained_what_the_old_object_lacks_is_skipped(
    tmp_path: Path,
    screens: Callable[..., _Screens],
    shapes: Callable[[str], ModuleType],
    make: str,
    edited: Optional[str],
    kept: bool,
) -> None:
    module = sys.modules["restart_shapes"]
    before = screens()
    restarter = _restarter(tmp_path)
    restarter.started(before.app)
    before.home.value.value = eval(make, vars(module))
    before.home.page.value = 1

    restarter.snapshot(before.app)
    before.close()
    source = _SHAPES_V1.replace("    name: str\n", edited, 1) if edited is not None else _SHAPES_V1
    source = source.replace("from dataclasses import dataclass", "from dataclasses import dataclass, field")
    source = source.replace("        self.name = name\n", "        self.name = name\n        self.price = 0\n")
    source = source.replace('__slots__ = ("name",)', '__slots__ = ("name", "price")')
    shapes(source)
    after, report = _restore(restarter, lambda: screens(None))

    assert after.home.page.value == 1
    if kept:
        assert after.home.value.value.name == "b"
        assert report["skipped"] == []
    else:
        assert after.home.value.value is None
        assert report["skipped"][0]["what"] == "value"


def test_what_a_running_handler_wrote_is_snapshotted_as_it_was_before_it(
    tmp_path: Path, screens: Callable[..., _Screens]
) -> None:
    before = screens()
    writes = HandlerWrites()
    writes.install()
    restarter = _restarter(tmp_path, writes)
    restarter.started(before.app)
    home = before.home

    async def scenario() -> tuple[dict[str, Any], dict[str, Any]]:
        gate = asyncio.Event()

        async def load() -> None:
            home.loading.value = True
            home.value.value = 7
            await gate.wait()
            home.loading.value = False

        async def finished() -> None:
            home.page.value = 5

        schedule_handler(load, load(), error_key="t", error_msg="t")
        schedule_handler(finished, finished(), error_key="t", error_msg="t")
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        # Other code wrote after the handler: that write stays.
        home.value.value = 9
        taken = restarter.snapshot(before.app)
        gate.set()
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        return taken, restarter.snapshot(before.app)

    try:
        running, done = asyncio.run(scenario())
    finally:
        writes.shutdown()
    before.close()

    assert [(work["handler"], [where.split(" ")[0] for where in work["values"]]) for work in running["unfinished"]] == [
        (f"{test_what_a_running_handler_wrote_is_snapshotted_as_it_was_before_it.__qualname__}.<locals>"
         ".scenario.<locals>.load", ["Home.loading"])
    ]
    assert done["unfinished"] == []


def test_a_rolled_back_value_comes_back_as_it_was_before_the_handler(
    tmp_path: Path, screens: Callable[..., _Screens]
) -> None:
    before = screens()
    writes = HandlerWrites()
    writes.install()
    restarter = _restarter(tmp_path, writes)
    restarter.started(before.app)
    home = before.home

    async def scenario() -> None:
        gate = asyncio.Event()

        async def load() -> None:
            home.loading.value = True
            await gate.wait()

        schedule_handler(load, load(), error_key="t", error_msg="t")
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        restarter.snapshot(before.app)
        gate.set()

    try:
        asyncio.run(scenario())
    finally:
        writes.shutdown()
    assert home.loading.value is True
    before.close()
    after, report = _restore(restarter, screens)

    assert after.home.loading.value is False
    assert any("rolled back" in line for line in report_lines(report))


@pytest.mark.parametrize(
    ("requested", "error", "deleted", "again"),
    [
        (None, None, True, False),
        (None, KeyboardInterrupt(), True, False),
        (None, SystemExit(0), True, False),
        # A crash keeps the snapshot for a start and a restart once the code is fixed.
        (None, RuntimeError("crash"), False, False),
        ("restore", None, False, True),
        # A restart that was asked for happens even when closing the app raised.
        ("restore", RuntimeError("close failed"), False, True),
    ],
)
def test_the_end_of_the_loop_settles_the_snapshot(
    tmp_path: Path,
    screens: Callable[..., _Screens],
    requested: Optional[str],
    error: Optional[BaseException],
    deleted: bool,
    again: bool,
) -> None:
    before = screens()
    restarter = _restarter(tmp_path)
    restarter.started(before.app)
    restarter.snapshot(before.app)
    restarter.mode = requested

    assert restarter.ended(error) is again
    assert restarter.path.exists() is not deleted


def test_a_restart_with_no_snapshot_says_it_starts_clean(tmp_path: Path) -> None:
    restarter = _restarter(tmp_path)

    assert restarter.request(fresh=True) == {"restarting": True, "restore": False}
    assert restarter.request(fresh=False)["note"] == "No snapshot was taken; the app starts clean."


def test_each_app_has_a_snapshot_of_its_own(tmp_path: Path, screens: Callable[..., _Screens]) -> None:
    before = screens()
    one = Restarter(tmp_path / ".nuiitivet", tmp_path, target="/apps/one.py")
    other = Restarter(tmp_path / ".nuiitivet", tmp_path, target="/apps/other.py")
    one.started(before.app)
    one.snapshot(before.app)

    assert not other.path.exists()
    # Closing the other app leaves this app's snapshot alone.
    assert other.ended(None) is False
    assert one.path.is_file()


def test_a_route_that_cannot_be_shown_again_is_reported_and_the_rest_restores(
    tmp_path: Path, screens: Callable[..., _Screens], monkeypatch: pytest.MonkeyPatch
) -> None:
    before = screens()
    restarter = _restarter(tmp_path)
    restarter.started(before.app)
    before.home.page.value = 3
    before.window.navigator.push(NextIntent(1))

    restarter.snapshot(before.app)
    before.close()

    def broken(self: Navigator, descriptors: Any) -> int:
        raise ValueError("the page no longer builds from this intent")

    monkeypatch.setattr(Navigator, "restore_stack", broken)
    after, report = _restore(restarter, screens)

    assert after.home.page.value == 3
    assert [(item["what"], item["where"]) for item in report["skipped"]] == [("route", f"{__name__}.NextIntent")]


def test_the_dev_directory_ignores_everything_in_it(tmp_path: Path) -> None:
    directory = dev_directory(tmp_path)

    assert (directory / ".gitignore").read_text(encoding="utf-8") == "*\n"


def test_the_write_listener_sees_the_old_value_and_skips_an_equal_write() -> None:
    state = State(1)
    seen: list[Any] = []
    previous = set_write_listener(lambda written: seen.append(written._value))
    try:
        state.value = 2
        state.value = 2
    finally:
        set_write_listener(previous)

    assert seen == [1]


def test_the_handler_task_listener_hears_an_async_event_handler() -> None:
    heard: list[tuple[str, Any]] = []
    previous = set_handler_task_listener(lambda task, kind, handler: heard.append((kind, handler)))

    async def handler() -> None:
        return None

    async def scenario() -> None:
        schedule_handler(handler, handler(), error_key="t", error_msg="t")
        await asyncio.sleep(0)

    try:
        asyncio.run(scenario())
    finally:
        set_handler_task_listener(previous)

    assert heard == [("event handler", handler)]


@pytest.mark.skipif(sys.platform == "win32", reason="a restart keeps the pid only outside Windows")
def test_a_restart_whose_new_process_ended_fails_at_once(tmp_path: Path) -> None:
    ended = subprocess.Popen([sys.executable, "-c", "pass"])
    ended.wait()
    client = BridgeClient(1, discovery_path=tmp_path / "missing.json", run="a", pid=ended.pid)

    with mock.patch.object(client, "_post", return_value={"restarting": True, "restore": True}):
        with pytest.raises(BridgeNotFoundError, match="ended before it answered"):
            client.restart(timeout=5.0)


def test_a_start_window_closed_before_the_snapshot_leaves_the_windows_after_it_matched(
    tmp_path: Path, screens: Callable[..., _Screens]
) -> None:
    def three() -> tuple[_Screens, list[Window], list[Home]]:
        made = screens()
        homes: list[Home] = []

        def home() -> Home:
            homes.append(Home())
            return homes[-1]

        others = [Window(content=home, width=100, height=100).open() for _ in range(2)]
        return made, others, homes

    before, others, homes = three()
    restarter = _restarter(tmp_path)
    restarter.started(before.app)
    others[0].close()
    homes[1].page.value = 6

    restarter.snapshot(before.app)
    before.close()
    pending = restarter.restoring()
    with pending.mounting() as roots:
        after, _others, after_homes = three()
        pending.show(after.app)
    pending.finish(after.app, roots)

    assert after_homes[1].page.value == 6


@pytest.mark.parametrize(
    ("steps", "expected"),
    [
        # The handler writes, other code writes, the handler writes again: the other code's value is kept.
        (["a:1", "other:5", "a:7"], 5),
        # Two handlers still running: neither one's value is kept.
        (["a:1", "b:2"], 0),
    ],
)
def test_the_value_rolled_back_to_is_the_one_no_running_handler_wrote(
    tmp_path: Path, screens: Callable[..., _Screens], steps: list[str], expected: int
) -> None:
    before = screens()
    writes = HandlerWrites()
    writes.install()
    restarter = _restarter(tmp_path, writes)
    restarter.started(before.app)
    home = before.home

    async def scenario() -> dict[str, Any]:
        gates = {name: asyncio.Event() for name in ("a", "b")}
        queues: dict[str, asyncio.Queue[int]] = {name: asyncio.Queue() for name in ("a", "b")}

        async def handler(name: str) -> None:
            while True:
                value = await queues[name].get()
                if value < 0:
                    await gates[name].wait()
                    return
                home.page.value = value

        for name in ("a", "b"):
            schedule_handler(handler, handler(name), error_key="t", error_msg="t")
        for step in steps:
            who, value = step.split(":")
            if who == "other":
                home.page.value = int(value)
            else:
                queues[who].put_nowait(int(value))
            for _ in range(3):
                await asyncio.sleep(0)
        taken = restarter.snapshot(before.app)
        for name in ("a", "b"):
            queues[name].put_nowait(-1)
            gates[name].set()
        for _ in range(3):
            await asyncio.sleep(0)
        return taken

    try:
        asyncio.run(scenario())
    finally:
        writes.shutdown()
    before.close()
    after, _report = _restore(restarter, screens)

    assert after.home.page.value == expected


def test_an_attribute_set_only_in_a_branch_of_init_does_not_skip_the_value(
    tmp_path: Path, screens: Callable[..., _Screens], shapes: Callable[[str], ModuleType]
) -> None:
    module = shapes(_SHAPES_V1 + "\n\nclass Cached:\n    def __init__(self, cache=False):\n        self.name = 'c'\n"
                    "        if cache:\n            self.cache = {}\n")
    before = screens()
    restarter = _restarter(tmp_path)
    restarter.started(before.app)
    before.home.value.value = module.Cached()

    restarter.snapshot(before.app)
    before.close()
    after, report = _restore(restarter, lambda: screens(None))

    assert after.home.value.value.name == "c"
    assert report["skipped"] == []


def test_whether_a_class_is_the_apps_depends_on_the_app_directory(tmp_path: Path) -> None:
    inside = tmp_path / "app"
    inside.mkdir()
    (inside / "restart_owned.py").write_text("class Owned:\n    pass\n", encoding="utf-8")
    sys.path.insert(0, str(inside))
    try:
        owned = importlib.import_module("restart_owned").Owned
        assert not _is_app_class(owned, (tmp_path / "elsewhere").resolve())
        assert _is_app_class(owned, inside.resolve())
    finally:
        sys.path.remove(str(inside))
        sys.modules.pop("restart_owned", None)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows starts a process instead of replacing this one")
def test_a_relaunch_runs_from_the_directory_the_runner_started_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []

    class _Replaced(Exception):
        pass

    def execve(path: str, argv: list[str], env: dict[str, str]) -> None:
        seen.append(os.getcwd())
        raise _Replaced

    monkeypatch.setattr(os, "execve", execve)
    monkeypatch.setattr(atexit, "_run_exitfuncs", lambda: None)
    started = os.getcwd()
    moved = tmp_path / "moved"
    moved.mkdir()
    os.chdir(moved)
    try:
        with pytest.raises(_Replaced):
            relaunch(["run", "app.py"], restore=True, cwd=str(tmp_path))
    finally:
        os.chdir(started)

    assert seen == [str(tmp_path)]


def test_a_restart_whose_app_does_not_close_is_not_left_armed(tmp_path: Path) -> None:
    from nuiitivet.dev import session as dev_session
    from nuiitivet.dev.bridge import DevBridge

    class _Stuck:
        windows: tuple[Any, ...] = ()

        def exit(self) -> None:
            raise RuntimeError("the app did not close")

    restarter = _restarter(tmp_path)
    dev_session.set_dev_session(dev_session.DevSession())
    bridge = DevBridge(_Stuck(), tmp_path, restarter=restarter)  # type: ignore[arg-type]
    bridge.start()

    def drain() -> None:
        for _ in range(500):
            bridge._marshaller._drain(0.0)
            time.sleep(0.002)

    pump = threading.Thread(target=drain)
    pump.start()
    try:
        port = bridge.port
        assert port is not None
        BridgeClient(port)._post("/restart", {"fresh": True})
        pump.join()
    finally:
        bridge.shutdown()
        dev_session.set_dev_session(None)

    assert restarter.mode is None
