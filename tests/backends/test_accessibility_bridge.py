"""The AccessKit bridge: the tree as AccessKit takes it, and the two callbacks."""

from __future__ import annotations

import importlib
import sys
import threading
import time
import types
from typing import Any, Callable, Optional
import weakref

import pytest

accesskit = pytest.importorskip("accesskit")

from nuiitivet.backends.pyglet.accessibility import AccessKitBridge, tree_update  # noqa: E402
from nuiitivet.layout.column import Column  # noqa: E402
from nuiitivet.layout.row import Row  # noqa: E402
from nuiitivet.material import Checkbox, Icon, Text  # noqa: E402
from nuiitivet.material.buttons import Button  # noqa: E402
from nuiitivet.material.slider import HorizontalRangeSlider  # noqa: E402
from nuiitivet.modifiers import focusable, semantics  # noqa: E402
from nuiitivet.observable import State  # noqa: E402
from nuiitivet.runtime.app import App  # noqa: E402
from nuiitivet.runtime.semantics_tree import ROOT_ID, SemanticsEntry, SemanticsTree  # noqa: E402
from nuiitivet.runtime.window import Window  # noqa: E402
from nuiitivet.widgets.semantics import SemanticsNode, SemanticsRole, attach_semantics  # noqa: E402


def _mounted(root) -> Window:
    window = App(Window(content=root, title="Demo"))._main_window
    window.app._build_windows()
    assert window.root is not None
    window.root.mount(window)
    window.root.layout(400, 400)
    return window


def _nodes(update: Any) -> dict[int, Any]:
    return {entry_id: node for entry_id, node in update.nodes}


def _entry(tree: SemanticsTree, role: SemanticsRole) -> SemanticsEntry:
    """The one entry of ``role`` beneath the window's own."""
    (entry,) = [
        entry for entry_id, entry in tree.entries.items() if entry.semantics.role is role and entry_id != ROOT_ID
    ]
    return entry


# --- the tree as an update ----------------------------------------------------


def test_the_window_entry_is_the_root_window_node_scaled_to_backing_pixels() -> None:
    update = tree_update(_mounted(Column([])).semantics_tree(), pixel_ratio=2.0)

    assert update.tree.root == ROOT_ID
    assert update.focus == ROOT_ID
    root = _nodes(update)[ROOT_ID]
    assert root.role == accesskit.Role.WINDOW
    assert root.label == "Demo"
    assert root.transform.coeffs == [2.0, 0.0, 0.0, 2.0, 0.0, 0.0]


def test_a_control_carries_its_role_label_bounds_and_actions() -> None:
    window = _mounted(Column([Text("Title"), Button("Save", on_click=lambda: None)]))
    tree = window.semantics_tree()
    entry = _entry(tree, SemanticsRole.BUTTON)

    node = _nodes(tree_update(tree, 1.0))[entry.id]

    assert node.role == accesskit.Role.BUTTON
    assert node.label == "Save"
    x, y, w, h = entry.rect
    assert (node.bounds.x0, node.bounds.y0, node.bounds.x1, node.bounds.y1) == (x, y, x + w, y + h)
    assert node.supports_action(accesskit.Action.CLICK)
    assert node.supports_action(accesskit.Action.FOCUS)
    assert not node.supports_action(accesskit.Action.INCREMENT)
    assert ROOT_ID in _nodes(tree_update(tree, 1.0)) and entry.id in _nodes(tree_update(tree, 1.0))[ROOT_ID].children


def test_a_text_says_its_words_as_its_value() -> None:
    tree = _mounted(Column([Text("Hello")])).semantics_tree()

    node = _nodes(tree_update(tree, 1.0))[_entry(tree, SemanticsRole.TEXT).id]

    assert node.role == accesskit.Role.LABEL
    assert node.value == "Hello"
    assert node.label is None


def test_a_labelled_group_with_nothing_beneath_it_is_said_as_a_text() -> None:
    row = Row([Icon("shopping_cart"), Text("3 items")]).modifier(semantics(label="Cart, 3 items"))
    tree = _mounted(Column([row])).semantics_tree()

    node = _nodes(tree_update(tree, 1.0))[_entry(tree, SemanticsRole.GROUP).id]

    assert node.role == accesskit.Role.LABEL
    assert node.value == "Cart, 3 items"
    assert node.label is None


def test_a_labelled_icon_that_takes_the_focus_is_said_as_a_text() -> None:
    icon = Icon("star").modifier(semantics(label="Star") | focusable())
    tree = _mounted(Column([icon])).semantics_tree()

    node = _nodes(tree_update(tree, 1.0))[_entry(tree, SemanticsRole.GROUP).id]

    assert node.role == accesskit.Role.LABEL
    assert node.value == "Star"
    assert node.supports_action(accesskit.Action.FOCUS)


def test_a_group_with_children_stays_a_group() -> None:
    tree = _mounted(
        Column([HorizontalRangeSlider(value_start=20.0, value_end=80.0, max_value=100.0)])
    ).semantics_tree()

    node = _nodes(tree_update(tree, 1.0))[_entry(tree, SemanticsRole.GROUP).id]

    assert node.role == accesskit.Role.GROUP
    assert node.label is None


def test_an_expandable_row_carries_its_open_state() -> None:
    from nuiitivet.material.lists import ExpandableListItem, ListGroup, ListItem

    parent = ExpandableListItem("Supplies", [ListItem("Board")])
    window = _mounted(ListGroup([parent]))

    tree = window.semantics_tree()
    assert _nodes(tree_update(tree, 1.0))[_entry(tree, SemanticsRole.BUTTON).id].is_expanded is False

    parent.expanded = True

    tree = window.semantics_tree()
    assert _nodes(tree_update(tree, 1.0))[_entry(tree, SemanticsRole.BUTTON).id].is_expanded is True


def test_a_combo_box_names_its_active_option_and_the_list_box_roles_go_out() -> None:
    from nuiitivet.widgets.semantics import Semantics

    rect = (0.0, 0.0, 1.0, 1.0)
    combo_box = Semantics(role=SemanticsRole.COMBO_BOX, expanded=True, active_descendant=3)
    option = Semantics(role=SemanticsRole.LIST_BOX_OPTION, label="apple", selected=True)
    entries = {
        ROOT_ID: SemanticsEntry(id=ROOT_ID, semantics=Semantics(role=SemanticsRole.GROUP), rect=rect, children=(1, 2)),
        1: SemanticsEntry(id=1, semantics=combo_box, rect=rect),
        2: SemanticsEntry(id=2, semantics=Semantics(role=SemanticsRole.LIST_BOX), rect=rect, children=(3,)),
        3: SemanticsEntry(id=3, semantics=option, rect=rect),
    }
    nodes = _nodes(tree_update(SemanticsTree(entries=entries, focus=1), 1.0))

    assert nodes[1].role == accesskit.Role.COMBO_BOX
    assert nodes[1].active_descendant == 3
    assert nodes[2].role == accesskit.Role.LIST_BOX
    assert nodes[3].role == accesskit.Role.LIST_BOX_OPTION
    assert nodes[3].is_selected is True


def test_a_toggle_and_a_slider_carry_their_state() -> None:
    tree = _mounted(
        Column([Checkbox(indeterminate=True), HorizontalRangeSlider(value_start=20.0, value_end=80.0, max_value=100.0)])
    ).semantics_tree()
    nodes = _nodes(tree_update(tree, 1.0))

    checkbox = nodes[_entry(tree, SemanticsRole.CHECKBOX).id]
    assert checkbox.role == accesskit.Role.CHECK_BOX
    assert checkbox.toggled == accesskit.Toggled.MIXED

    group = _entry(tree, SemanticsRole.GROUP)
    start, end = (nodes[child] for child in group.children)
    assert start.role == accesskit.Role.SLIDER
    assert (start.numeric_value, start.min_numeric_value, start.max_numeric_value) == (20.0, 0.0, 80.0)
    assert end.supports_action(accesskit.Action.INCREMENT)
    assert end.supports_action(accesskit.Action.DECREMENT)


def test_a_disabled_control_is_disabled_and_takes_no_action() -> None:
    tree = _mounted(Column([Button("Save", on_click=lambda: None, disabled=True)])).semantics_tree()

    node = _nodes(tree_update(tree, 1.0))[_entry(tree, SemanticsRole.BUTTON).id]

    assert node.is_disabled
    assert not node.supports_action(accesskit.Action.CLICK)


# --- the bridge ---------------------------------------------------------------


class _Events:
    def __init__(self, log: list[str]) -> None:
        self._log = log

    def raise_events(self) -> None:
        self._log.append("raised")


class _FakeAdapter:
    def __init__(self, *, active: bool = True) -> None:
        self.active = active
        self.updates: list[Any] = []
        self.focus_states: list[bool] = []
        self.log: list[str] = []

    def update_if_active(self, update_factory: Callable[[], Any]) -> Optional[_Events]:
        if not self.active:
            return None
        self.updates.append(update_factory())
        return _Events(self.log)

    def update_view_focus_state(self, is_focused: bool) -> Optional[_Events]:
        self.focus_states.append(is_focused)
        return _Events(self.log)


class _Request:
    def __init__(self, action: Any, target: int) -> None:
        self.action = action
        self.target = target


def _bridge(root) -> tuple[AccessKitBridge, Window, list[Callable[[], None]], _FakeAdapter]:
    window = _mounted(root)
    deferred: list[Callable[[], None]] = []
    bridge = AccessKitBridge(window, pixel_ratio=lambda: 1.0, defer=deferred.append)
    adapter = _FakeAdapter()
    bridge.attach(adapter)
    return bridge, window, deferred, adapter


def test_the_windows_adapter_lives_until_the_window_closes(monkeypatch: pytest.MonkeyPatch) -> None:
    from nuiitivet.backends.pyglet import runner
    from tests.helpers.fake_pyglet import fake_realize

    realize = fake_realize(monkeypatch)
    bridge, window, _, adapter = _bridge(Column([]))
    monkeypatch.setattr(runner, "_install_accessibility", lambda *_: bridge)
    realize(window, "win32")
    native = weakref.ref(adapter)
    del adapter

    window.hide()
    bridge.sync()
    assert native() is not None

    window.close()
    assert native() is None


def test_sync_pushes_the_tree_and_raises_its_events_only_while_active() -> None:
    bridge, _, _, adapter = _bridge(Column([Text("Hi")]))

    bridge.sync()
    assert len(adapter.updates) == 1
    assert adapter.log == ["raised"]

    adapter.active = False
    bridge.sync()
    assert len(adapter.updates) == 1


class _NativeAdapter(_FakeAdapter):
    """Calls the factory as AccessKit's native code does: an exception out of it is not handed back."""

    def __init__(self) -> None:
        super().__init__()
        self.escaped: list[BaseException] = []

    def update_if_active(self, update_factory: Callable[[], Any]) -> Optional[_Events]:
        try:
            self.updates.append(update_factory())
        except BaseException as exc:
            self.escaped.append(exc)
        return _Events(self.log)


def test_sync_hands_a_factory_that_never_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    bridge, window, _, _ = _bridge(Column([Text("Hi")]))
    adapter = _NativeAdapter()
    bridge.attach(adapter)

    def broken_tree() -> SemanticsTree:
        raise RuntimeError("tree blew up")

    monkeypatch.setattr(window, "semantics_tree", broken_tree)
    bridge.sync()

    assert adapter.escaped == []
    ((node_id, node),) = adapter.updates[0].nodes
    assert node_id == ROOT_ID


def test_the_activation_handler_lays_out_a_window_that_never_drew() -> None:
    window = App(Window(content=Column([Button("Save", on_click=lambda: None)]), title="Demo"))._main_window
    window.app._build_windows()
    assert window.root is not None
    window.root.mount(window)
    bridge = AccessKitBridge(window, pixel_ratio=lambda: 1.0, defer=lambda run: None)

    update = bridge.activation_handler()

    button = [node for _, node in update.nodes if node.role == accesskit.Role.BUTTON]
    assert len(button) == 1
    assert button[0].bounds.x1 > button[0].bounds.x0


def test_an_action_runs_on_the_next_turn_and_pushes_the_tree() -> None:
    clicks: list[bool] = []
    bridge, window, deferred, adapter = _bridge(Column([Button("Save", on_click=lambda: clicks.append(True))]))
    entry = _entry(window.semantics_tree(), SemanticsRole.BUTTON)

    bridge.action_handler(_Request(accesskit.Action.CLICK, entry.id))

    assert clicks == []
    (run,) = deferred
    run()
    assert clicks == [True]
    assert len(adapter.updates) == 1


def test_an_unknown_action_or_a_bad_request_is_dropped() -> None:
    bridge, _, deferred, _ = _bridge(Column([Button("Save", on_click=lambda: None)]))

    bridge.action_handler(_Request(accesskit.Action.SCROLL_DOWN, ROOT_ID))
    bridge.action_handler(object())

    assert deferred == []


def test_the_view_focus_state_reaches_the_adapter() -> None:
    bridge, _, _, adapter = _bridge(Column([]))

    bridge.set_view_focused(True)
    bridge.set_view_focused(False)

    assert adapter.focus_states == [True, False]


def test_the_first_ask_from_another_thread_is_built_on_the_ui_thread() -> None:
    bridge, _, deferred, _ = _bridge(Column([Button("Save", on_click=lambda: None)]))
    answers: list[Any] = []

    asker = threading.Thread(target=lambda: answers.append(bridge.activation_handler()))
    asker.start()
    while not deferred:
        time.sleep(0.01)
    assert answers == []
    (build,) = deferred
    build()
    asker.join(timeout=5)

    (update,) = answers
    assert any(node.role == accesskit.Role.BUTTON for _, node in update.nodes)


def test_the_first_ask_from_another_thread_gets_the_empty_tree_when_the_ui_thread_is_silent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import nuiitivet.backends.pyglet.accessibility as module

    monkeypatch.setattr(module, "ACTIVATION_TIMEOUT", 0.05)
    bridge, _, _, _ = _bridge(Column([Button("Save", on_click=lambda: None)]))
    answers: list[Any] = []

    asker = threading.Thread(target=lambda: answers.append(bridge.activation_handler()))
    asker.start()
    asker.join(timeout=5)

    (update,) = answers
    assert [entry_id for entry_id, _ in update.nodes] == [ROOT_ID]


def test_a_build_the_first_ask_gave_up_on_is_pushed_when_the_ui_thread_gets_to_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import nuiitivet.backends.pyglet.accessibility as module

    monkeypatch.setattr(module, "ACTIVATION_TIMEOUT", 0.05)
    bridge, _, deferred, adapter = _bridge(Column([Button("Save", on_click=lambda: None)]))
    answers: list[Any] = []

    asker = threading.Thread(target=lambda: answers.append(bridge.activation_handler()))
    asker.start()
    asker.join(timeout=5)
    (build,) = deferred
    build()

    # Pushed a turn later, once the adapter took the answer the asker gave.
    assert adapter.updates == []
    _, push = deferred
    push()
    (update,) = adapter.updates
    assert any(node.role == accesskit.Role.BUTTON for _, node in update.nodes)


def test_the_first_ask_on_the_ui_thread_is_built_there_whichever_thread_made_the_bridge(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import nuiitivet.backends.pyglet.accessibility as module

    monkeypatch.setattr(module, "ACTIVATION_TIMEOUT", 0.05)
    window = _mounted(Column([Button("Save", on_click=lambda: None)]))
    deferred: list[Callable[[], None]] = []
    made: list[AccessKitBridge] = []
    maker = threading.Thread(
        target=lambda: made.append(AccessKitBridge(window, pixel_ratio=lambda: 1.0, defer=deferred.append))
    )
    maker.start()
    maker.join(timeout=5)

    update = made[0].activation_handler()

    assert deferred == []
    assert any(node.role == accesskit.Role.BUTTON for _, node in update.nodes)


def test_a_state_label_written_alone_asks_for_a_frame_that_pushes_it() -> None:
    label = State("Unread: 1")
    badge = Column([]).modifier(semantics(label=label, role=SemanticsRole.IMAGE))
    bridge, window, _, adapter = _bridge(Column([badge]))
    window._dirty = False

    label.value = "Unread: 2"

    # The runner pushes the tree after a frame that changed something.
    assert window._dirty
    bridge.sync()
    (update,) = adapter.updates
    assert [node.label for _, node in update.nodes if node.role == accesskit.Role.IMAGE] == ["Unread: 2"]


def test_a_state_label_written_before_the_node_is_attached_is_followed() -> None:
    label = State("Unread: 1")
    node = SemanticsNode()
    node.label = label
    badge = Column([])
    attach_semantics(badge, node)
    _, window, _, _ = _bridge(Column([badge]))
    window._dirty = False

    label.value = "Unread: 2"

    assert window._dirty


def test_a_state_label_asks_for_no_frame_once_replaced_or_unmounted() -> None:
    first, second = State("First"), State("Second")
    labelled = Column([]).modifier(semantics(label=first)).modifier(semantics(label=second))
    _, window, _, _ = _bridge(Column([labelled]))
    window._dirty = False

    first.value = "First again"
    assert not window._dirty

    labelled.unmount()
    second.value = "Second again"
    assert not window._dirty


def test_a_raising_tree_build_answers_an_empty_tree() -> None:
    window = _mounted(Column([]))
    bridge = AccessKitBridge(window, pixel_ratio=lambda: 1 / 0, defer=lambda run: None)

    update = bridge.activation_handler()

    assert [entry_id for entry_id, _ in update.nodes] == [ROOT_ID]


# --- the Windows install ------------------------------------------------------


class _FakeSubclassingAdapter:
    """``accesskit.windows.SubclassingAdapter`` as the install sees it."""

    created: list["_FakeSubclassingAdapter"] = []

    def __init__(self, hwnd: Any, activation_handler: Any, action_handler: Any) -> None:
        self.hwnd = hwnd
        self.activation_handler = activation_handler
        self.action_handler = action_handler
        self.updates: list[Any] = []
        _FakeSubclassingAdapter.created.append(self)

    def update_if_active(self, update_factory: Callable[[], Any]) -> _Events:
        self.updates.append(update_factory())
        return _Events([])


def _platform_install(monkeypatch: pytest.MonkeyPatch, module: str, platform: str, submodule: str, **fakes: Any) -> Any:
    """Import ``accessibility_<module>`` as it imports on ``platform``, over a fake ``accesskit.<submodule>``."""
    name = f"nuiitivet.backends.pyglet.accessibility_{module}"
    fake = types.ModuleType(f"accesskit.{submodule}")
    for attr, value in fakes.items():
        setattr(fake, attr, value)
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setitem(sys.modules, f"accesskit.{submodule}", fake)
    monkeypatch.setattr(accesskit, submodule, fake, raising=False)
    sys.modules.pop(name, None)
    return importlib.import_module(name).install


def test_the_windows_install_subclasses_the_hwnd_with_the_bridge_callbacks(monkeypatch: pytest.MonkeyPatch) -> None:
    install = _platform_install(monkeypatch, "windows", "win32", "windows", SubclassingAdapter=_FakeSubclassingAdapter)
    try:
        _FakeSubclassingAdapter.created.clear()
        bridge = AccessKitBridge(_mounted(Column([Text("Hi")])), pixel_ratio=lambda: 1.0, defer=lambda run: None)

        install(types.SimpleNamespace(_hwnd=0x1234), bridge)
        bridge.sync()
        bridge.set_view_focused(True)

        (adapter,) = _FakeSubclassingAdapter.created
        assert adapter.hwnd == 0x1234
        assert adapter.activation_handler == bridge.activation_handler
        assert adapter.action_handler == bridge.action_handler
        assert len(adapter.updates) == 1
    finally:
        sys.modules.pop("nuiitivet.backends.pyglet.accessibility_windows", None)


# --- the Linux install --------------------------------------------------------


class _FakeUnixAdapter:
    """``accesskit.unix.Adapter`` as the install sees it: every call returns nothing."""

    created: list["_FakeUnixAdapter"] = []

    def __init__(self, activation_handler: Any, action_handler: Any, deactivation_handler: Any) -> None:
        self.activation_handler = activation_handler
        self.action_handler = action_handler
        self.deactivation_handler = deactivation_handler
        self.updates: list[Any] = []
        self.focus_states: list[bool] = []
        self.bounds: list[tuple[Any, Any]] = []
        _FakeUnixAdapter.created.append(self)

    def update_if_active(self, update_factory: Callable[[], Any]) -> None:
        self.updates.append(update_factory())

    def update_window_focus_state(self, is_focused: bool) -> None:
        self.focus_states.append(is_focused)

    def set_root_window_bounds(self, outer: Any, inner: Any) -> None:
        self.bounds.append((outer, inner))


class _FakeXlibWindow:
    def __init__(self) -> None:
        self.handlers: dict[str, Callable[..., Any]] = {}

    def push_handlers(self, **handlers: Callable[..., Any]) -> None:
        self.handlers.update(handlers)

    def get_location(self) -> tuple[int, int]:
        return (100, 50)

    def get_framebuffer_size(self) -> tuple[int, int]:
        return (800, 600)


def test_the_linux_install_hands_the_adapter_the_callbacks_the_bounds_and_the_focus(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install = _platform_install(monkeypatch, "linux", "linux", "unix", Adapter=_FakeUnixAdapter)
    try:
        _FakeUnixAdapter.created.clear()
        bridge = AccessKitBridge(_mounted(Column([Text("Hi")])), pixel_ratio=lambda: 1.0, defer=lambda run: None)
        window = _FakeXlibWindow()

        install(window, bridge)
        window.handlers["on_resize"](800, 600)
        bridge.sync()
        bridge.set_view_focused(True)

        (adapter,) = _FakeUnixAdapter.created
        assert adapter.activation_handler == bridge.activation_handler
        assert adapter.action_handler == bridge.action_handler
        adapter.deactivation_handler()
        assert set(window.handlers) == {"on_show", "on_resize", "on_move"}
        ((outer, inner),) = adapter.bounds
        assert (outer.x0, outer.y0, outer.x1, outer.y1) == (100.0, 50.0, 900.0, 650.0)
        assert (inner.x0, inner.y0, inner.x1, inner.y1) == (100.0, 50.0, 900.0, 650.0)
        assert len(adapter.updates) == 1
        assert adapter.focus_states == [True]
    finally:
        sys.modules.pop("nuiitivet.backends.pyglet.accessibility_linux", None)
