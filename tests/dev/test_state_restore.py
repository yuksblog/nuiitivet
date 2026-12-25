"""A reload gives the new tree the State values the old tree held: its widgets' and its ViewModels'."""

from __future__ import annotations

import asyncio
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional
from unittest import mock

import pytest

from nuiitivet.dev.controller import HotReloadController
from nuiitivet.dev.journal import ReloadJournal
from nuiitivet.dev.reloader import ReloadResult
from nuiitivet.dev.snapshot import restore_states, restoring_at_mount, snapshot_states
from nuiitivet.layout.column import Column
from nuiitivet.material.overlay import MaterialOverlay
from nuiitivet.material.text import Text
from nuiitivet.material.window import MaterialWindow
from nuiitivet.navigation.navigator import Navigator
from nuiitivet.observable.protocols import is_internal_subscription
from nuiitivet.observable.value import State, set_write_listener
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from nuiitivet.testing._leaks import attribute
from nuiitivet.widgeting import widget_lifecycle
from nuiitivet.widgeting.view_model import ViewModel, flush_view_model_stops
from nuiitivet.widgeting.widget import ComposableWidget, Widget

_MODEL: Dict[str, float] = {"a": 30.0, "b": 0.0}


class _Screens:
    """A window whose root factory lists each root it builds."""

    def __init__(self, make: Callable[[], Widget], overlay: Optional[Callable[[], MaterialOverlay]] = None) -> None:
        self.made: List[Any] = []

        def factory() -> Widget:
            root = make()
            self.made.append(root)
            return root

        window = (
            Window(content=factory, width=200, height=100)
            if overlay is None
            else MaterialWindow(content=factory, width=200, height=100, overlay=overlay)
        )
        self.window = App(window)._main_window
        self.window.app._build_windows()
        self.window.root.mount(self.window)
        self._controller = HotReloadController(self.window, Path("."), factory)

    @property
    def root(self) -> Any:
        """The root the factory built last."""
        return self.made[-1]

    def reload(self) -> None:
        """The dev controller's reload, for a save that changed no module."""
        with mock.patch.object(self._controller._reloader, "reload", return_value=ReloadResult()):
            self._controller._reload()

    def close(self) -> None:
        self.window.root.unmount()
        flush_view_model_stops()


@pytest.fixture
def open_screen() -> Iterator[Callable[[Callable[[], Widget]], _Screens]]:
    opened: List[_Screens] = []

    def open_(make: Callable[[], Widget], overlay: Optional[Callable[[], MaterialOverlay]] = None) -> _Screens:
        screens = _Screens(make, overlay)
        opened.append(screens)
        return screens

    yield open_
    for screens in opened:
        screens.close()


def _find(root: Any, kind: type) -> List[Any]:
    found: List[Any] = []
    stack = [root]
    while stack:
        node = stack.pop()
        if isinstance(node, kind):
            found.append(node)
        stack.extend(reversed(list(getattr(node, "children", ()) or ())))
        built = getattr(node, "built_child", None)
        if built is not None and built is not node:
            stack.append(built)
    return found


# -- the reported app: a field that commits when its own copy changes -------


class _StepsViewModel(ViewModel):
    def __init__(self, model: Dict[str, float]) -> None:
        self.selected = State("a")
        self.radius = self.selected.map(lambda step: model[step])


class _Field(ComposableWidget):
    """Shows a value from outside and commits when its own copy changes."""

    def __init__(self, value: Any, on_commit: Callable[[float], None]) -> None:
        super().__init__()
        self.mirror = State(value.value)
        self.bind(value.subscribe(lambda v: self.mirror.set(v)))
        self.bind(self.mirror.subscribe(lambda v: on_commit(v) if v != value.value else None))

    def build(self) -> Widget:
        return Text(self.mirror.map(str))


class _StepsScreen(ComposableWidget):
    def __init__(self, on_commit: Callable[[float], None]) -> None:
        super().__init__()
        self.vm = _StepsViewModel(_MODEL)
        self.on_commit = on_commit

    def build(self) -> Widget:
        return _Field(self.vm.radius, self.on_commit)


def test_a_view_model_state_survives_a_reload_and_no_field_commits_a_stale_value(open_screen: Any) -> None:
    committed: List[float] = []
    screens = open_screen(lambda: _StepsScreen(committed.append))
    screens.root.vm.selected.value = "b"

    screens.reload()

    assert screens.root.vm.selected.value == "b"
    assert committed == []


def test_restore_states_alone_restores_a_mounted_tree_the_same_way(open_screen: Any) -> None:
    committed: List[float] = []
    old = open_screen(lambda: _StepsScreen(committed.append))
    old.root.vm.selected.value = "b"
    snapshot = snapshot_states(old.window.root)

    new = open_screen(lambda: _StepsScreen(committed.append))
    restore_states(new.window.root, snapshot)

    assert new.root.vm.selected.value == "b"
    assert committed == []


def test_a_derived_state_is_not_in_the_snapshot(open_screen: Any) -> None:
    screens = open_screen(lambda: _StepsScreen(lambda value: None))

    attributes = {path[-1] for path in snapshot_states(screens.window.root) if path[-2].endswith(":_StepsViewModel")}

    assert attributes == {"selected"}


# -- what reads a value once -------------------------------------------------


class _ReadingViewModel(ViewModel):
    def __init__(self, log: List[str]) -> None:
        self.selected = State("a")
        self.while_active(lambda: log.append(f"start {self.selected.value}"))


class _ReadingScreen(ComposableWidget):
    """Reads its ViewModel's State and its own once each, in build()."""

    def __init__(self, log: List[str]) -> None:
        super().__init__()
        self.vm = _ReadingViewModel(log)
        self.page = State("home")
        self.log = log

    def on_mount(self) -> None:
        self.log.append(f"on_mount {self.page.value}")
        super().on_mount()

    def build(self) -> Widget:
        return Text(f"{self.vm.selected.value} on {self.page.value}")


def test_a_start_function_on_mount_and_build_read_the_restored_values(open_screen: Any) -> None:
    log: List[str] = []
    screens = open_screen(lambda: _ReadingScreen(log))
    screens.root.vm.selected.value = "b"
    screens.root.page.value = "settings"
    del log[:]

    screens.reload()

    assert log == ["start b", "on_mount settings"]
    assert [text.label for text in _find(screens.window.root, Text)] == ["b on settings"]


# -- rows built from a list ---------------------------------------------------


class _RowViewModel(ViewModel):
    def __init__(self) -> None:
        self.note = State("")


class _Row(ComposableWidget):
    def __init__(self, name: str) -> None:
        super().__init__()
        self.name = name
        self.count = State(0)
        self.vm = _RowViewModel()

    def build(self) -> Widget:
        return Text(f"{self.name} {self.count.value}")


class _ListViewModel(ViewModel):
    def __init__(self) -> None:
        self.items = State(["a"])


class _ListScreen(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.vm = _ListViewModel()

    def build(self) -> Widget:
        return Column.builder(self.vm.items, lambda item, index: _Row(item))


def test_rows_built_from_a_restored_list_get_their_own_states_back(open_screen: Any) -> None:
    screens = open_screen(_ListScreen)
    screens.root.vm.items.value = ["a", "b", "c"]
    for number, row in enumerate(_find(screens.window.root, _Row), start=1):
        row.count.value = number
        row.vm.note.value = f"note {number}"

    screens.reload()

    rows = _find(screens.window.root, _Row)
    assert [(row.name, row.count.value, row.vm.note.value) for row in rows] == [
        ("a", 1, "note 1"),
        ("b", 2, "note 2"),
        ("c", 3, "note 3"),
    ]
    # Each row's build() read the count the old tree held, the first row's too.
    assert [text.label for text in _find(screens.window.root, Text)] == ["a 1", "b 2", "c 3"]


# -- which ViewModel is restored ----------------------------------------------


class _Counter(ViewModel):
    def __init__(self) -> None:
        self.count = State(0)


class _OtherCounter(ViewModel):
    def __init__(self) -> None:
        self.count = State(0)


class _TwoCounters(ComposableWidget):
    """Owns two ViewModels of one class, and is handed a third it does not own."""

    def __init__(self, handed: _Counter, second: type = _Counter) -> None:
        super().__init__()
        self.first = _Counter()
        self.second = second()
        self.handed = handed

    def build(self) -> Widget:
        return Text("counters")


def test_each_view_model_of_a_widget_gets_its_own_value_back(open_screen: Any) -> None:
    screens = open_screen(lambda: _TwoCounters(_Counter()))
    screens.root.first.count.value = 1
    screens.root.second.count.value = 2

    screens.reload()

    assert (screens.root.first.count.value, screens.root.second.count.value) == (1, 2)


def test_a_view_model_created_outside_a_widget_init_is_not_restored(open_screen: Any) -> None:
    screens = open_screen(lambda: _TwoCounters(_Counter()))
    screens.root.handed.count.value = 5

    screens.reload()

    assert screens.root.handed.count.value == 0


def test_a_view_model_of_another_class_at_the_same_place_keeps_its_initial_value(open_screen: Any) -> None:
    classes: List[type] = [_Counter]
    screens = open_screen(lambda: _TwoCounters(_Counter(), second=classes[-1]))
    screens.root.second.count.value = 2
    classes.append(_OtherCounter)

    screens.reload()

    assert isinstance(screens.root.second, _OtherCounter)
    assert screens.root.second.count.value == 0


# -- the order of the writes --------------------------------------------------


class _Ordered(ComposableWidget):
    def __init__(self, log: List[str]) -> None:
        super().__init__()
        self.vm = _Counter()
        self.own = State(0)
        self.bind(self.vm.count.subscribe(lambda value: log.append("view model")))
        self.bind(self.own.subscribe(lambda value: log.append("widget")))

    def build(self) -> Widget:
        return Text("ordered")


def test_restore_states_writes_the_view_models_ahead_of_the_widgets(open_screen: Any) -> None:
    log: List[str] = []
    old = open_screen(lambda: _Ordered(log))
    old.root.vm.count.value = 1
    old.root.own.value = 1
    snapshot = snapshot_states(old.window.root)
    new = open_screen(lambda: _Ordered(log))
    del log[:]

    restore_states(new.window.root, snapshot)

    assert log == ["view model", "widget"]


def test_at_its_mount_a_widgets_view_models_are_written_ahead_of_the_widget_and_once(open_screen: Any) -> None:
    log: List[str] = []
    screens = open_screen(lambda: _Ordered(log))
    screens.root.vm.count.value = 1
    screens.root.own.value = 1
    del log[:]

    screens.reload()

    assert log == ["view model", "widget"]


class _Lone(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.own = State(0)

    def build(self) -> Widget:
        return Text("lone")


class _ResetsOnMount(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.page = State(0)

    def on_mount(self) -> None:
        self.page.value = 0
        super().on_mount()

    def build(self) -> Widget:
        return Text("page")


def test_what_on_mount_writes_after_the_write_at_its_mount_stays(open_screen: Any) -> None:
    screens = open_screen(_ResetsOnMount)
    screens.root.page.value = 3

    screens.reload()

    assert screens.root.page.value == 0


class _OpensSession(ViewModel):
    opened = 0

    def __init__(self) -> None:
        self.session = State(0)
        self.while_active(self._open)

    def _open(self) -> None:
        _OpensSession.opened += 1
        self.session.value = _OpensSession.opened


class _SessionScreen(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.vm = _OpensSession()

    def build(self) -> Widget:
        return Text("session")


def test_what_a_start_function_writes_is_not_written_over(open_screen: Any) -> None:
    _OpensSession.opened = 0
    screens = open_screen(_SessionScreen)
    assert screens.root.vm.session.value == 1

    screens.reload()

    assert screens.root.vm.session.value == 2


class _Advances(ViewModel):
    """Its start function moves the step on."""

    def __init__(self) -> None:
        self.step = State(0)
        self.while_active(lambda: self.step.set(self.step.value + 10))


class _SharesItsParentsState(ComposableWidget):
    def __init__(self, step: Any) -> None:
        super().__init__()
        self.step = step

    def build(self) -> Widget:
        return Text("child")


class _AdvancingScreen(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.vm = _Advances()

    def build(self) -> Widget:
        return _SharesItsParentsState(self.vm.step)


def test_a_state_a_second_holder_shares_is_not_written_again_at_that_holders_mount(open_screen: Any) -> None:
    screens = open_screen(_AdvancingScreen)
    assert screens.root.vm.step.value == 10

    screens.reload()

    # Written once, at the owner's mount; the start function then moved it on.
    assert screens.root.vm.step.value == 20


class _RebuildsOnChange(ComposableWidget):
    """Subscribes in its constructor, and builds again at each change."""

    def __init__(self) -> None:
        super().__init__()
        self.vm = _Counter()
        self.page = State("home")
        self.bind(self.page.subscribe(lambda _: self.rebuild()))

    def build(self) -> Widget:
        return Text(f"{self.page.value} {self.vm.count.value}")


def test_a_constructor_subscription_that_rebuilds_shows_the_restored_values(
    open_screen: Any, caplog: pytest.LogCaptureFixture
) -> None:
    screens = open_screen(_RebuildsOnChange)
    screens.root.vm.count.value = 4
    screens.root.page.value = "settings"

    with caplog.at_level("WARNING"):
        screens.reload()

    assert [text.label for text in _find(screens.window.root, Text)] == ["settings 4"]
    assert [record for record in caplog.records if record.levelname in ("WARNING", "ERROR")] == []


class _HoldsAHelper(ComposableWidget):
    """Parents a widget by hand, outside its children and outside what it built."""

    def __init__(self) -> None:
        super().__init__()
        self.helper = _Lone()
        self.helper._parent = self

    def on_mount(self) -> None:
        self.helper.mount(self._app)
        super().on_mount()

    def on_unmount(self) -> None:
        self.helper.unmount()
        super().on_unmount()

    def build(self) -> Widget:
        return _Lone()


def test_a_widget_its_parent_neither_lists_nor_built_is_not_written_at_its_mount(open_screen: Any) -> None:
    screens = open_screen(_HoldsAHelper)
    (built,) = [lone for lone in _find(screens.window.root, _Lone)]
    built.own.value = 6

    screens.reload()

    (built,) = [lone for lone in _find(screens.window.root, _Lone)]
    assert built.own.value == 6
    assert screens.root.helper.own.value == 0


# -- a State that does not exist yet when the mount begins ------------------


class _DeclaresItsState(ComposableWidget):
    """Declares its State in the class body: the State is created at its first read."""

    count = State(0)

    def build(self) -> Widget:
        return Text(f"count {self.count.value}")


def test_a_state_declared_in_the_class_body_is_back_when_build_first_reads_it(open_screen: Any) -> None:
    screens = open_screen(_DeclaresItsState)
    screens.root.count.value = 3

    screens.reload()

    assert screens.root.count.value == 3
    assert [text.label for text in _find(screens.window.root, Text)] == ["count 3"]


class _DeclaresAStateItNeverReads(ComposableWidget):
    spare = State(0)

    def __init__(self) -> None:
        super().__init__()
        self.own = State(0)

    def build(self) -> Widget:
        return Text("spare")


def test_a_declared_state_the_old_tree_never_created_is_not_created_by_the_reload(open_screen: Any) -> None:
    screens = open_screen(_DeclaresAStateItNeverReads)
    screens.root.own.value = 1

    screens.reload()

    assert screens.root.own.value == 1
    assert "_obs_spare" not in vars(screens.root)


class _CreatesItsStateOnMount(ComposableWidget):
    def on_mount(self) -> None:
        if not hasattr(self, "late"):
            self.late = State(0)
        super().on_mount()

    def build(self) -> Widget:
        return Text("late")


def test_a_state_created_during_the_mount_is_written_after_the_commit(open_screen: Any) -> None:
    screens = open_screen(_CreatesItsStateOnMount)
    screens.root.late.value = 8

    screens.reload()

    assert screens.root.late.value == 8


# -- a pushed route --------------------------------------------------------------


@dataclass(frozen=True)
class _Home:
    pass


@dataclass(frozen=True)
class _Detail:
    item: int


class _DetailScreen(ComposableWidget):
    def __init__(self, item: int) -> None:
        super().__init__()
        self.item = item
        self.count = State(0)
        self.vm = _RowViewModel()

    def build(self) -> Widget:
        return Text(f"detail {self.item}, {self.count.value}")


def _navigator() -> Widget:
    return Navigator.intents(
        initial=_Home(), routes={_Home: lambda _: Text("home"), _Detail: lambda intent: _DetailScreen(intent.item)}
    )


def test_a_pushed_route_gets_its_states_back(open_screen: Any) -> None:
    screens = open_screen(_navigator)
    screens.window._navigator.push(_Detail(7))
    (detail,) = _find(screens.window.root, _DetailScreen)
    detail.count.value = 5
    detail.vm.note.value = "typed"

    screens.reload()

    (detail,) = _find(screens.window.root, _DetailScreen)
    assert (detail.count.value, detail.vm.note.value) == (5, "typed")
    assert "detail 7, 5" in [text.label for text in _find(screens.window.root, Text)]


def test_a_screen_pushed_as_a_widget_that_a_save_closes_is_reported(open_screen: Any, capsys: Any) -> None:
    screens = open_screen(_navigator)
    journal = ReloadJournal()
    screens._controller._journal = journal
    screens.window._navigator.push(_Detail(7))
    screens.window._navigator.push(_DetailScreen(8))
    screens.window._navigator.push(_Detail(9))

    screens.reload()

    err = capsys.readouterr().err
    assert "This save closed 2 screen(s): a screen pushed as a widget, and the screens above it." in err
    assert "Navigator.push(intent)" in err
    assert journal.recent()[-1].to_dict()["closed_screens"] == 2


def test_a_screen_whose_intent_the_save_unregistered_is_reported(open_screen: Any, capsys: Any) -> None:
    make: List[Callable[[], Widget]] = [_navigator]
    screens = open_screen(lambda: make[0]())
    journal = ReloadJournal()
    screens._controller._journal = journal
    screens.window._navigator.push(_Detail(7))
    make[0] = lambda: Navigator.intents(initial=_Home(), routes={_Home: lambda _: Text("home")})

    screens.reload()

    assert "This save closed 1 screen(s):" in capsys.readouterr().err
    assert journal.recent()[-1].to_dict()["closed_screens"] == 1


def test_screens_pushed_as_intents_report_no_closed_screen(open_screen: Any, capsys: Any) -> None:
    screens = open_screen(_navigator)
    journal = ReloadJournal()
    screens._controller._journal = journal
    screens.window._navigator.push(_Detail(7))

    screens.reload()

    assert "closed" not in capsys.readouterr().err
    assert "closed_screens" not in journal.recent()[-1].to_dict()


# -- the mount listener ---------------------------------------------------------


def test_a_widget_outside_the_root_is_not_written_at_its_mount(open_screen: Any) -> None:
    screens = open_screen(_Lone)
    screens.root.own.value = 4
    # A widget with no parent would read as the root of the snapshot's paths.
    snapshot: Dict[tuple[str, ...], Any] = {("own",): 9}
    outsider = _Lone()

    with restoring_at_mount(screens.window.root, snapshot):
        outsider.mount(None)
    outsider.unmount()

    assert outsider.own.value == 0


def test_the_mount_listener_is_cleared_when_the_block_ends(open_screen: Any) -> None:
    screens = open_screen(_Lone)
    snapshot = snapshot_states(screens.window.root)

    with pytest.raises(RuntimeError):
        with restoring_at_mount(screens.window.root, snapshot):
            assert widget_lifecycle._mount_listener is not None
            raise RuntimeError("the commit raised")

    assert widget_lifecycle._mount_listener is None


def test_an_empty_snapshot_installs_no_listener() -> None:
    root: Optional[Widget] = None

    with restoring_at_mount(root, {}):
        assert widget_lifecycle._mount_listener is None


# -- work that spans the reload writes to the new tree ----------------------------


class _Waits(ViewModel):
    def __init__(self) -> None:
        self.message = State("none")
        self.count = State(0)
        self.busy = State(False)

    async def fetch(self, reply: "asyncio.Future[str]") -> None:
        self.message.value = await reply

    async def add_one_after(self, gate: "asyncio.Future[None]") -> None:
        await gate
        self.count.value += 1

    async def hold_busy(self, gate: "asyncio.Future[None]") -> None:
        async with self.busy.while_value(True):
            await gate


class _WaitingScreen(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.vm = _Waits()
        self.label = State("idle")

    async def on_tap(self, reply: "asyncio.Future[str]") -> None:
        self.label.value = await reply

    def build(self) -> Widget:
        return Column([Text(self.vm.message), Text(self.label)])


async def test_a_view_model_write_after_an_await_across_a_reload_shows_on_the_new_screen(open_screen: Any) -> None:
    screens = open_screen(_WaitingScreen)
    reply: "asyncio.Future[str]" = asyncio.get_running_loop().create_future()
    task = asyncio.ensure_future(screens.root.vm.fetch(reply))
    await asyncio.sleep(0)

    screens.reload()
    reply.set_result("fetched")
    await task

    assert screens.root.vm.message.value == "fetched"


async def test_a_widget_handler_write_after_an_await_across_a_reload_lands_on_the_new_widget(
    open_screen: Any,
) -> None:
    screens = open_screen(_WaitingScreen)
    reply: "asyncio.Future[str]" = asyncio.get_running_loop().create_future()
    task = asyncio.ensure_future(screens.root.on_tap(reply))
    await asyncio.sleep(0)

    screens.reload()
    reply.set_result("tapped")
    await task

    assert screens.root.label.value == "tapped"


async def test_an_old_state_reads_the_value_written_to_the_new_one(open_screen: Any) -> None:
    screens = open_screen(_WaitingScreen)
    screens.root.vm.count.value = 2
    gate: "asyncio.Future[None]" = asyncio.get_running_loop().create_future()
    task = asyncio.ensure_future(screens.root.vm.add_one_after(gate))
    await asyncio.sleep(0)

    screens.reload()
    screens.root.vm.count.value = 7
    gate.set_result(None)
    await task

    assert screens.root.vm.count.value == 8


async def test_a_flag_held_while_work_runs_is_released_on_the_new_screen(open_screen: Any) -> None:
    screens = open_screen(_WaitingScreen)
    gate: "asyncio.Future[None]" = asyncio.get_running_loop().create_future()
    task = asyncio.ensure_future(screens.root.vm.hold_busy(gate))
    await asyncio.sleep(0)

    screens.reload()
    assert screens.root.vm.busy.value is True
    gate.set_result(None)
    await task

    assert screens.root.vm.busy.value is False


async def test_writes_after_two_reloads_reach_the_newest_state(open_screen: Any) -> None:
    screens = open_screen(_WaitingScreen)
    reply: "asyncio.Future[str]" = asyncio.get_running_loop().create_future()
    task = asyncio.ensure_future(screens.root.vm.fetch(reply))
    await asyncio.sleep(0)

    screens.reload()
    screens.reload()
    reply.set_result("twice")
    await task

    assert screens.root.vm.message.value == "twice"


def test_a_write_queued_off_the_ui_thread_before_a_reload_lands_on_the_new_state(open_screen: Any) -> None:
    screens = open_screen(_WaitingScreen)
    old = screens.root.vm
    queued: List[Callable[[float], None]] = []
    with mock.patch("nuiitivet.observable.runtime.clock") as clock:
        clock.schedule_once = lambda func, _dt: queued.append(func)
        writer = threading.Thread(target=lambda: old.message.set("from a worker"))
        writer.start()
        writer.join()

    screens.reload()
    for flush in queued:
        flush(0.0)

    assert screens.root.vm.message.value == "from a worker"


def test_a_subscription_made_on_an_old_state_hears_the_new_one(open_screen: Any) -> None:
    screens = open_screen(_WaitingScreen)
    old = screens.root.vm
    screens.reload()
    heard: List[str] = []

    old.message.subscribe(heard.append)
    screens.root.vm.message.value = "new"

    assert heard == ["new"]


def test_the_relay_to_an_old_states_subscribers_is_an_internal_subscription(open_screen: Any) -> None:
    screens = open_screen(_CountsScreen)
    old_count = screens.root.vm.count

    screens.reload()

    _state, relay, _owner = attribute(old_count.__dict__["_relay"])
    assert is_internal_subscription(relay)


def test_the_relay_writes_an_old_state_through_its_compare_and_the_write_listener(open_screen: Any) -> None:
    screens = open_screen(_WaitingScreen)
    old_message = screens.root.vm.message
    heard: List[str] = []
    subscription = old_message.subscribe(heard.append)
    screens.reload()
    new_message = screens.root.vm.message
    written: List[Any] = []
    previous = set_write_listener(written.append)
    try:
        new_message.value = "new"
        old_message._value = "same"
        new_message.value = "same"
    finally:
        set_write_listener(previous)
        subscription.dispose()

    assert heard == ["new"]
    assert [w is old_message for w in written] == [False, True, False]


_SHARED = State(0)


class _HoldsTheShared(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.shared = _SHARED

    def build(self) -> Widget:
        return Text(self.shared.map(str))


def test_a_state_the_new_tree_still_holds_does_not_forward(open_screen: Any) -> None:
    screens = open_screen(_HoldsTheShared)
    screens.reload()

    _SHARED.value = 3

    assert type(_SHARED) is State
    assert screens.root.shared.value == 3


_STORE_A = State("a")
_STORE_B = State("b")
_BORROWED: List[State[str]] = [_STORE_A]


class _Borrows(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.selected = _BORROWED[0]

    def build(self) -> Widget:
        return Text(self.selected)


def test_a_state_the_tree_holds_again_has_its_own_value(open_screen: Any) -> None:
    screens = open_screen(_Borrows)
    _BORROWED[0] = _STORE_B
    screens.reload()
    _BORROWED[0] = _STORE_A
    screens.reload()

    assert type(_STORE_A) is State
    _STORE_A.value = "again"
    assert screens.root.selected.value == "again"


class _Counts(ViewModel):
    def __init__(self) -> None:
        self.count = State(0)
        self.label = self.count.map(str)

    async def count_after(self, gate: "asyncio.Future[int]") -> str:
        self.count.value = await gate
        return self.label.value


class _CountsScreen(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.vm = _Counts()

    def build(self) -> Widget:
        return Text(self.vm.label)


async def test_a_state_derived_before_the_reload_follows_the_forwarded_writes(open_screen: Any) -> None:
    screens = open_screen(_CountsScreen)
    gate: "asyncio.Future[int]" = asyncio.get_running_loop().create_future()
    task = asyncio.ensure_future(screens.root.vm.count_after(gate))
    await asyncio.sleep(0)

    screens.reload()
    gate.set_result(4)

    assert await task == "4"


class _SeesItsTarget(State[int]):
    """Records whether its forward target was set when its class was swapped."""

    target_set_at_swap: List[bool] = []

    def __setattr__(self, name: str, value: Any) -> None:
        if name == "__class__":
            _SeesItsTarget.target_set_at_swap.append("_forward_to" in self.__dict__)
        super().__setattr__(name, value)


class _HoldsAWatched(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.watched = _SeesItsTarget(0)

    def build(self) -> Widget:
        return Text(self.watched.map(str))


def test_an_old_state_has_its_target_before_it_forwards(open_screen: Any) -> None:
    screens = open_screen(_HoldsAWatched)
    _SeesItsTarget.target_set_at_swap.clear()

    screens.reload()

    assert _SeesItsTarget.target_set_at_swap == [True]


class _Unreadable(State[int]):
    @property  # type: ignore[override]
    def value(self) -> int:
        raise RuntimeError("unreadable")

    @value.setter
    def value(self, v: int) -> None:
        pass


class _HoldsAnUnreadable(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.broken = _Unreadable(0)

    def build(self) -> Widget:
        return Text("x")


def test_an_old_state_whose_value_was_not_read_does_not_forward(open_screen: Any) -> None:
    screens = open_screen(_HoldsAnUnreadable)
    old = screens.root.broken

    screens.reload()

    assert type(old) is _Unreadable


@dataclass(frozen=True)
class _AskCount:
    initial: int


class _AsksViewModel(ViewModel):
    def __init__(self, overlay: Any) -> None:
        self._overlay = overlay
        self.message = State("No result yet")

    async def ask(self) -> None:
        result = await self._overlay.dialog(_AskCount(5))
        if result.value is not None:
            self.message.value = f"Final Count: {result.value}"


class _AsksScreen(ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.vm = _AsksViewModel(MaterialOverlay.proxy(self))

    def build(self) -> Widget:
        return Text(self.vm.message)


async def test_a_dialog_result_awaited_across_a_reload_shows_on_the_new_screen(open_screen: Any) -> None:
    screens = open_screen(_AsksScreen, lambda: MaterialOverlay(intents={_AskCount: lambda i: Text(str(i.initial))}))
    task = asyncio.ensure_future(screens.root.vm.ask())
    await asyncio.sleep(0)

    screens.reload()
    screens.window.overlay.close(5)
    await task

    assert screens.root.vm.message.value == "Final Count: 5"
