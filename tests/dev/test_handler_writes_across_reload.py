"""A save made while an async event handler waits: what the reload reports, and what a restart after it rolls back.

The app under test is a package on disk. Each save goes through the real
controller, and a restart imports the package again, as a new process does.
"""

from __future__ import annotations

import asyncio
import gc
import importlib
import sys
import weakref
from pathlib import Path
from typing import Any, Awaitable, Callable, Iterator, Optional

import pytest

from nuiitivet.dev.controller import HotReloadController
from nuiitivet.dev.journal import ReloadJournal
from nuiitivet.dev.presets import family_of
from nuiitivet.dev.restart import HandlerWrites, Restarter, report_lines
from nuiitivet.layout import layout_utils
from nuiitivet.observable.value import State
from nuiitivet.testing._leaks import active_registry
from nuiitivet.widgeting.callbacks import schedule_handler
from nuiitivet.widgeting.view_model import flush_view_model_stops

_MODEL = '''\
from dataclasses import dataclass


@dataclass
class Order:
    item: str
    price: int


class Ticket:
    def __init__(self, item):
        self.item = item


class Slotted:
    __slots__ = ("item",)

    def __init__(self, item):
        self.item = item
'''

_VIEW = '''\
import asyncio

import nuiitivet.material as nv
from hw_app import model


class OrderScreen(nv.ComposableWidget):
    def __init__(self, order=None):
        super().__init__()
        self.order = nv.State(None) if order is None else order
        self.other = nv.State(None)
        self.loading = nv.State(False)
        self.steps = asyncio.Queue()

    async def refresh(self):
        """Runs each step it is handed, until it is handed None."""
        while (step := await self.steps.get()) is not None:
            step(self)

    def build(self):
        return nv.Text("orders")


def main(shared, windows=1):
    order = nv.State(None) if shared else None
    app = nv.App(nv.Window(content=lambda: OrderScreen(order)))
    for _ in range(windows - 1):
        nv.Window(content=lambda: OrderScreen(order)).open()
    return app
'''

_REPLACE_ORDER = ("price: int", "price: float")
_EDIT_TICKET_INIT = ("        self.item = item\n\n\nclass Slotted", "        self.item = str(item)\n\n\nclass Slotted")
_ADD_A_SLOT = ('__slots__ = ("item",)', '__slots__ = ("item", "price")')


def _screen(node: Any) -> Any:
    if type(node).__name__ == "OrderScreen":
        return node
    for child in [*(getattr(node, "children", ()) or ()), getattr(node, "built_child", None)]:
        found = _screen(child) if child is not None else None
        if found is not None:
            return found
    return None


async def _settle() -> None:
    for _ in range(5):
        await asyncio.sleep(0)


class _DevRun:
    """The app under the parts of the dev runner a save and a restart go through."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.package = root / "hw_app"
        self.package.mkdir()
        (self.package / "__init__.py").write_text("", encoding="utf-8")
        (self.package / "model.py").write_text(_MODEL, encoding="utf-8")
        (self.package / "view.py").write_text(_VIEW, encoding="utf-8")
        self.writes = HandlerWrites()
        self.writes.install()
        self.journal = ReloadJournal()
        self.app: Any = None
        self._shared = False
        self._windows = 1
        self.restoring: Any = None

    def edit_view(self, old: str, new: str) -> None:
        path = self.package / "view.py"
        source = path.read_text(encoding="utf-8")
        assert old in source
        path.write_text(source.replace(old, new), encoding="utf-8")

    def start(self, *, shared: bool = False, windows: int = 1) -> None:
        self._shared, self._windows = shared, windows
        self.app = importlib.import_module("hw_app.view").main(shared, windows)
        self.app._build_windows()
        self._watch()

    def _watch(self) -> None:
        window = self.app._main_window
        self.controller = HotReloadController(
            window, self.root, window._root_factory, journal=self.journal, writes=self.writes
        )
        self.controller._reloader.track()
        self.restarter = Restarter(self.root / ".nuiitivet", self.root, self.writes)
        self.restarter.started(self.app)

    @property
    def model(self) -> Any:
        return sys.modules["hw_app.model"]

    def screen(self, window: int = 0) -> Any:
        return _screen(self.app.windows[window].root)

    def press_refresh(self, window: int = 0) -> Callable[..., Awaitable[None]]:
        """Run the handler as a click does; return what hands it its next step."""
        screen = self.screen(window)
        schedule_handler(screen.refresh, screen.refresh(), error_key="t", error_msg="t")
        steps = screen.steps

        async def hand(step: Optional[Callable[[Any], None]]) -> None:
            steps.put_nowait(step)
            await _settle()

        return hand

    def save(self, *edit: str) -> dict[str, Any]:
        """Save an edit of the model; return what the reload journal records."""
        old, new = edit
        path = self.package / "model.py"
        source = path.read_text(encoding="utf-8")
        assert old in source
        path.write_text(source.replace(old, new), encoding="utf-8")
        self.controller._do_reload()
        event = self.journal.recent()[-1].to_dict()
        assert event["outcome"] == "success", event
        return event

    def snapshot(self) -> dict[str, Any]:
        return self.restarter.snapshot(self.app)

    def restart(self) -> dict[str, Any]:
        """Start the app again from the snapshot; return the restore report."""
        self.close()
        _forget_the_package()
        # Kept, as the dev runner keeps it.
        self.restoring = self.restarter.restoring()
        with self.restoring.mounting() as roots:
            self.app = importlib.import_module("hw_app.view").main(self._shared, self._windows)
            self.app._build_windows()
            self.restoring.show(self.app)
        report: dict[str, Any] = self.restoring.finish(self.app, roots)
        self._watch()
        return report

    def close(self) -> None:
        for window in list(self.app.windows) if self.app is not None else ():
            window.close()
        flush_view_model_stops()


def _forget_the_package() -> None:
    for name in [name for name in sys.modules if name.split(".")[0] == "hw_app"]:
        del sys.modules[name]


@pytest.fixture
def run(tmp_path: Path) -> Iterator[_DevRun]:
    sys.path.insert(0, str(tmp_path))
    made = _DevRun(tmp_path)
    try:
        yield made
    finally:
        made.close()
        made.writes.shutdown()
        sys.path.remove(str(tmp_path))
        _forget_the_package()


def _names(places: list[str]) -> list[str]:
    return [place.split(" ")[0] for place in places]


def _begin_loading(screen: Any) -> None:
    screen.loading.value = True
    screen.order.value = None


@pytest.mark.parametrize("held", ["Order('tea', 3)", "[Order('tea', 3)]"])
async def test_a_save_does_not_report_the_value_a_waiting_handler_replaced(
    run: _DevRun, capsys: Any, held: str
) -> None:
    run.start()
    run.screen().order.value = eval(held, vars(run.model))
    hand = run.press_refresh()
    await hand(_begin_loading)

    event = run.save(*_REPLACE_ORDER)
    await hand(None)

    assert "hw_app.model" in event["modules"]
    assert "stale" not in event
    assert "Restart the app" not in capsys.readouterr().err


_DIALOG = """\
class OrderDialog(nv.ComposableWidget):
    def __init__(self, order):
        super().__init__()
        self.order = order

    def build(self):
        return nv.Button("Close", on_click=lambda: None)


class OrderScreen("""


async def test_a_save_does_not_report_what_only_the_old_tree_s_open_dialog_held(run: _DevRun) -> None:
    run.edit_view("class OrderScreen(", _DIALOG)
    run.start()
    window = run.app._main_window
    dialog = sys.modules["hw_app.view"].OrderDialog(run.model.Order("tea", 3))
    window.overlay.show(dialog)
    del dialog
    window._release_focus_if_blocked()
    assert window._focused_node is not None
    # The leak check keeps every subscription made in a test, and through the dialog's own the dialog.
    registry = active_registry()
    assert registry is not None
    registry.records.clear()

    event = run.save(*_REPLACE_ORDER)

    assert "stale" not in event


async def test_a_dialog_opened_after_a_save_gives_the_focus_back(run: _DevRun) -> None:
    run.edit_view("class OrderScreen(", _DIALOG)
    run.edit_view('nv.Text("orders")', 'nv.Button("Open", on_click=lambda: None)')
    run.start()
    window = run.app._main_window

    def open_and_close() -> None:
        [opener] = window._collect_focus_nodes()
        window.request_focus(opener)
        dialog = window.overlay.show(sys.modules["hw_app.view"].OrderDialog(None))
        window._release_focus_if_blocked()
        assert window._focused_node is not None and window._focused_node is not opener
        dialog.close()
        window._release_focus_if_blocked()
        assert window._focused_node is opener

    open_and_close()
    window.overlay.show(sys.modules["hw_app.view"].OrderDialog(None))
    window._release_focus_if_blocked()
    run.save(*_REPLACE_ORDER)
    window._release_focus_if_blocked()
    open_and_close()


_CART = '''\


class Cart:
    EMPTY = Slotted("none")
'''


async def test_a_save_does_not_report_what_only_a_replaced_class_held(run: _DevRun) -> None:
    path = run.package / "model.py"
    path.write_text(_MODEL + _CART, encoding="utf-8")
    run.start()
    run.screen().order.value = run.model.Cart()
    hand = run.press_refresh()
    await hand(_begin_loading)

    # Slotted is replaced for its slot, and Cart for its new base.
    path.write_text((_MODEL + _CART).replace("class Cart:", "class Cart(Ticket):"), encoding="utf-8")
    event = run.save(*_ADD_A_SLOT)
    await hand(None)

    assert "stale" not in event


async def test_a_save_after_a_restart_does_not_report_what_only_a_replaced_class_held(run: _DevRun) -> None:
    path = run.package / "model.py"
    path.write_text(_MODEL + _CART, encoding="utf-8")
    run.start()
    run.screen().order.value = run.model.Cart()
    run.snapshot()
    run.restart()
    assert type(run.screen().order.value) is run.model.Cart
    run.screen().order.value = None

    path.write_text((_MODEL + _CART).replace("class Cart:", "class Cart(Ticket):"), encoding="utf-8")
    event = run.save(*_ADD_A_SLOT)

    assert "stale" not in event


@pytest.mark.parametrize("base", ["nv.ViewModel", "nv.State"])
async def test_a_second_save_does_not_report_what_only_a_replaced_holder_class_held(run: _DevRun, base: str) -> None:
    holder = f"\n\nclass Extra:\n    pass\n\n\nclass Holder({base}):\n    EMPTY = Slotted('none')\n"
    source = "import nuiitivet.material as nv\n" + _MODEL + holder
    path = run.package / "model.py"
    path.write_text(source, encoding="utf-8")
    made = "model.Holder()" if base == "nv.ViewModel" else "model.Holder(0)"
    run.edit_view("        self.other =", f"        self.holder = {made}\n        self.other =")
    run.start()

    run.save(*_REPLACE_ORDER)
    kept = path.read_text(encoding="utf-8")
    path.write_text(kept.replace(f"({base})", f"({base}, Extra)"), encoding="utf-8")
    event = run.save(*_ADD_A_SLOT)

    assert "stale" not in event


_TAG = '''\


class Look:
    NONE = Order("none", 0)


class Tag(nv.Text):
    NONE = Order("none", 0)

    @classmethod
    def editable_parameters(cls):
        return {"look": Look}
'''


@pytest.mark.parametrize("used", ["painted", "picked in layout edit mode"])
async def test_a_save_does_not_report_what_only_a_replaced_widget_class_held(run: _DevRun, used: str) -> None:
    path = run.package / "model.py"
    path.write_text("import nuiitivet.material as nv\n" + _MODEL + _TAG, encoding="utf-8")
    run.edit_view('nv.Text("orders")', 'nv.VerticalScrollable(nv.Column([model.Tag("orders")]))')
    run.start()
    if used == "painted":
        run.app._main_window._render_snapshot()
        assert run.model.Tag in layout_utils._replay_safe_types
    else:
        assert family_of(run.model.Tag("a"), "look") is not None

    source = path.read_text(encoding="utf-8")
    # Both classes are replaced, for a new base.
    source = source.replace("class Look:", "class Look(Ticket):").replace("Tag(nv.Text)", "Tag(nv.Text, Extra)")
    path.write_text(source.replace("class Look", "class Extra:\n    pass\n\n\nclass Look"), encoding="utf-8")
    event = run.save(*_REPLACE_ORDER)

    assert "stale" not in event


async def test_a_save_of_an_init_does_not_report_the_value_a_waiting_handler_replaced(
    run: _DevRun, capsys: Any
) -> None:
    run.start()
    run.screen().order.value = run.model.Ticket("tea")
    hand = run.press_refresh()
    await hand(_begin_loading)

    event = run.save(*_EDIT_TICKET_INIT)
    await hand(None)

    assert "deferred" not in event
    assert "Restart the app" not in capsys.readouterr().err


async def test_a_save_reports_only_the_object_the_app_holds(run: _DevRun, capsys: Any) -> None:
    run.start()
    model = run.model
    run.screen().order.value = model.Order("tea", 3)
    hand = run.press_refresh()
    await hand(lambda screen: screen.order.set(model.Order("milk", 9)))

    event = run.save(*_REPLACE_ORDER)
    await hand(None)

    assert event["stale"] == {"hw_app.model.Order": 1}
    assert "hw_app.model.Order x1. Restart the app" in capsys.readouterr().err


@pytest.mark.parametrize("shared", [False, True], ids=["the screen's State", "main()'s State"])
@pytest.mark.parametrize("saves", [1, 2])
async def test_a_restart_after_the_save_rolls_the_waiting_handler_back(
    run: _DevRun, shared: bool, saves: int
) -> None:
    run.start(shared=shared)
    run.screen().order.value = run.model.Order("tea", 3)
    hand = run.press_refresh()
    await hand(_begin_loading)

    run.save(*_REPLACE_ORDER)
    if saves == 2:
        run.save("price: float", "price: complex")
    taken = run.snapshot()
    await hand(None)
    report = run.restart()

    assert taken["skipped"] == []
    assert [_names(work["values"]) for work in taken["unfinished"]] == [["OrderScreen.order", "OrderScreen.loading"]]
    assert run.screen().loading.value is False
    order = run.screen().order.value
    assert type(order) is run.model.Order and order.item == "tea"
    assert any("rolled back" in line for line in report_lines(report))


async def test_a_restart_after_the_save_rolls_back_a_handler_of_a_second_window(run: _DevRun) -> None:
    run.start(windows=2)
    hand = run.press_refresh(window=1)
    await hand(_begin_loading)

    run.save(*_REPLACE_ORDER)
    assert run.screen(1).loading.value is True
    run.snapshot()
    await hand(None)
    run.restart()

    assert run.screen(1).loading.value is False


_BADGE = """\
class Badge(nv.ComposableWidget):
    def __init__(self, loading):
        super().__init__()
        self.shown = loading

    def build(self):
        return nv.Text("badge")


class OrderScreen("""


async def test_each_state_a_save_split_a_shared_one_into_is_rolled_back(run: _DevRun) -> None:
    run.edit_view("class OrderScreen(", _BADGE)
    run.edit_view('return nv.Text("orders")', "return Badge(self.loading)")
    run.start()
    hand = run.press_refresh()
    await hand(_begin_loading)

    run.edit_view("return Badge(self.loading)", "return Badge(nv.State(False))")
    run.save(*_REPLACE_ORDER)
    # Only a re-executed module gives the Badge its own State.
    assert run.screen().loading is not run.screen().built_child.shown
    assert (run.screen().loading.value, run.screen().built_child.shown.value) == (True, True)

    taken = run.snapshot()
    await hand(None)
    run.restart()

    [unfinished] = taken["unfinished"]
    assert {"OrderScreen.loading", "Badge.shown"} <= set(_names(unfinished["values"]))
    assert (run.screen().loading.value, run.screen().built_child.shown.value) == (False, False)


async def test_what_the_handler_writes_after_the_save_is_rolled_back_too(run: _DevRun) -> None:
    run.start()
    run.screen().order.value = run.model.Order("tea", 3)
    run.screen().other.value = "before"
    hand = run.press_refresh()
    await hand(_begin_loading)

    run.save(*_REPLACE_ORDER)
    # Written before the save, and again after it.
    await hand(lambda screen: screen.order.set("half-way"))
    # Written after the save only.
    await hand(lambda screen: screen.other.set("half-way"))
    assert run.screen().order.value == "half-way"
    run.snapshot()
    await hand(None)
    run.restart()

    assert run.screen().order.value.item == "tea"
    assert run.screen().other.value == "before"


async def test_a_handler_that_finished_after_the_save_is_not_rolled_back(run: _DevRun) -> None:
    run.start()
    hand = run.press_refresh()
    await hand(_begin_loading)

    run.save(*_REPLACE_ORDER)
    await hand(lambda screen: screen.order.set("done"))
    await hand(None)
    taken = run.snapshot()
    run.restart()

    assert taken["unfinished"] == []
    assert run.screen().order.value == "done"
    assert run.screen().loading.value is True


_ON_MOUNT = '''\
    def on_mount(self):
        super().on_mount()
        self.order.value = "loaded at mount"

    def build(self):
'''

_ON_UNMOUNT = '''\
    def on_unmount(self):
        self.loading.value = False
        super().on_unmount()

    def build(self):
'''


async def test_what_the_new_tree_wrote_at_its_mount_is_not_rolled_back(run: _DevRun) -> None:
    run.edit_view("    def build(self):\n", _ON_MOUNT)
    run.start()
    hand = run.press_refresh()
    await hand(_begin_loading)

    run.save(*_REPLACE_ORDER)
    taken = run.snapshot()
    await hand(None)

    assert run.screen().order.value == "loaded at mount"
    assert [_names(work["values"]) for work in taken["unfinished"]] == [["OrderScreen.loading"]]


async def _a_save_with_a_second_window(run: _DevRun, second: str, then: str = "") -> dict[str, Any]:
    """Save while a handler of the main window waits; return the snapshot after it.

    The save makes the module-level ``LOADING`` of the view anew. ``second`` is
    what a second window's ``main()`` shows, and ``then`` is what the save
    makes of it.
    """
    run.edit_view("\n\nclass OrderScreen", "\nLOADING = nv.State(False)\n\n\nclass OrderScreen")
    run.edit_view("        self.loading = nv.State(False)", "        self.loading = LOADING")
    run.edit_view(
        "class OrderScreen",
        "class Detail(nv.ComposableWidget):\n    def __init__(self, loading):\n        super().__init__()\n"
        "        self.shown = loading\n\n    def build(self):\n        return nv.Text(\"detail\")\n\n\n"
        "class OrderScreen",
    )
    run.edit_view(
        "    for _ in range(windows - 1):\n        nv.Window(content=lambda: OrderScreen(order)).open()\n",
        f"    loading = LOADING\n    nv.Window(content=lambda: {second}).open()\n",
    )
    run.edit_view("from hw_app import model", "from hw_app import model\nfrom hw_app.model import Order")
    run.start()
    hand = run.press_refresh()
    await hand(_begin_loading)
    if then:
        run.edit_view(second, then)
    run.save(*_REPLACE_ORDER)
    assert run.screen().loading.value is True
    taken = run.snapshot()
    await hand(None)
    return taken


async def test_a_second_window_that_keeps_the_old_state_is_rolled_back_too(run: _DevRun) -> None:
    taken = await _a_save_with_a_second_window(run, "Detail(loading)")

    assert [_names(work["values"]) for work in taken["unfinished"]] == [
        ["OrderScreen.loading", "Detail.shown"]
    ]


async def test_a_second_window_whose_rebuild_failed_is_rolled_back_too(run: _DevRun) -> None:
    taken = await _a_save_with_a_second_window(run, "Detail(loading)", "Detail(loading, 1 / 0)")

    assert run.journal.recent()[-2].to_dict()["outcome"] == "error"
    assert [_names(work["values"]) for work in taken["unfinished"]] == [
        ["OrderScreen.loading", "Detail.shown"]
    ]


async def test_a_state_two_windows_hold_keeps_what_the_new_tree_wrote_at_its_mount(run: _DevRun) -> None:
    run.edit_view("    def build(self):\n", _ON_MOUNT)
    run.edit_view("\n\nclass OrderScreen", "\nORDER = nv.State(None)\n\n\nclass OrderScreen")
    run.edit_view("nv.State(None) if order is None else order", "ORDER")
    run.start(windows=2)
    hand = run.press_refresh()
    await hand(_begin_loading)

    # Makes the view's module-level State anew too: the view imports the model.
    run.edit_view("from hw_app import model", "from hw_app import model\nfrom hw_app.model import Order")
    run.save(*_REPLACE_ORDER)
    taken = run.snapshot()
    await hand(None)

    assert run.screen().order.value == "loaded at mount"
    assert [_names(work["values"]) for work in taken["unfinished"]] == [["OrderScreen.loading"]]


@pytest.mark.parametrize("shared", [False, True], ids=["the screen's State", "main()'s State"])
async def test_what_the_old_tree_wrote_at_its_unmount_does_not_stop_the_roll_back(
    run: _DevRun, shared: bool
) -> None:
    run.edit_view("    def build(self):\n", _ON_UNMOUNT)
    if shared:
        run.edit_view("        self.loading = nv.State(False)\n", "        self.loading = LOADING\n")
        # A module the save leaves alone, so both trees hold its State.
        run.edit_view("from hw_app import model\n", "from hw_app import model\nfrom hw_app.shared import LOADING\n")
        (run.package / "shared.py").write_text(
            "import nuiitivet.material as nv\n\nLOADING = nv.State(False)\n", encoding="utf-8"
        )
    run.start()
    hand = run.press_refresh()
    await hand(_begin_loading)

    run.save(*_REPLACE_ORDER)
    # The reload took the values before the old tree unmounted.
    assert run.screen().loading.value is True
    run.snapshot()
    await hand(None)
    run.restart()

    assert run.screen().loading.value is False


async def test_a_save_that_raises_reports_no_value_and_keeps_the_roll_back(run: _DevRun) -> None:
    run.start()
    run.screen().order.value = run.model.Order("tea", 3)
    hand = run.press_refresh()
    await hand(_begin_loading)

    path = run.package / "model.py"
    source = path.read_text(encoding="utf-8")
    path.write_text(source.replace(*_REPLACE_ORDER) + "\n\nraise RuntimeError('half saved')\n", encoding="utf-8")
    run.controller._do_reload()
    event = run.journal.recent()[-1].to_dict()
    taken = run.snapshot()
    await hand(None)

    assert event["outcome"] == "error"
    assert "stale" not in event
    assert taken["skipped"] == []
    assert [_names(work["values"]) for work in taken["unfinished"]] == [["OrderScreen.order", "OrderScreen.loading"]]


class _NoPickle:
    def __reduce__(self) -> Any:
        raise TypeError("holds a socket")


@pytest.mark.parametrize("saved", [False, True], ids=["no save", "a save"])
async def test_a_value_that_does_not_pickle_is_skipped_and_not_called_rolled_back(run: _DevRun, saved: bool) -> None:
    run.start()
    value = _NoPickle()
    alive = weakref.ref(value)
    run.screen().order.value = value
    del value
    hand = run.press_refresh()
    await hand(_begin_loading)

    if saved:
        run.save(*_REPLACE_ORDER)
        gc.collect()
        assert alive() is None
    taken = run.snapshot()
    await hand(None)

    assert [(_names([item["where"]]), item["reason"]) for item in taken["skipped"]] == [
        (["OrderScreen.order"], "does not pickle: TypeError: holds a socket")
    ]
    assert [_names(work["values"]) for work in taken["unfinished"]] == [["OrderScreen.loading"]]


async def test_each_value_is_checked_against_the_slots_its_class_had_when_it_was_pickled(run: _DevRun) -> None:
    run.start()
    run.screen().order.value = run.model.Slotted("old slots")
    hand = run.press_refresh()
    await hand(_begin_loading)

    run.save(*_ADD_A_SLOT)
    run.screen().other.value = run.model.Slotted("new slots")
    run.snapshot()
    await hand(None)
    report = run.restart()

    assert run.screen().other.value.item == "new slots"
    assert run.screen().order.value is None
    assert [(_names([item["where"]]), item["reason"]) for item in report["skipped"]] == [
        (["OrderScreen.order"], "hw_app.model.Slotted changed its __slots__")
    ]


async def test_a_save_after_a_restart_does_not_report_a_restored_value_the_app_replaced(run: _DevRun) -> None:
    run.start()
    run.screen().order.value = run.model.Order("tea", 3)
    run.snapshot()
    run.restart()
    assert run.screen().order.value.item == "tea"
    run.screen().order.value = None

    event = run.save(*_REPLACE_ORDER)

    assert "stale" not in event


async def test_a_handlers_state_that_nothing_else_holds_is_freed() -> None:
    writes = HandlerWrites()
    writes.install()
    gate = asyncio.Event()

    async def handler() -> None:
        state = State(0)
        state.value = 1
        freed.append(weakref.ref(state))
        del state
        await gate.wait()

    freed: list[weakref.ref[Any]] = []
    try:
        schedule_handler(handler, handler(), error_key="t", error_msg="t")
        await _settle()
        gc.collect()
        assert freed[0]() is None
        gate.set()
        await _settle()
    finally:
        writes.shutdown()
