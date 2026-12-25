"""A callback that raised and was contained must not read as one that worked.

The framework catches exceptions out of user callbacks and carries on, which is
correct in production and is the failure this package exists to remove in a test.
The async half of that already surfaces (``idle()`` re-raises what the handler
raised); these cover the synchronous half, the containment sites it reaches
through, and the guarantee that production behaviour is unchanged.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import warnings
from typing import Any, Callable

import pytest

from nuiitivet.backends.web.clock import BrowserClock
from nuiitivet.common import contained as _report
from nuiitivet.animation import LinearMotion
from nuiitivet.animation.transition_definition import TransitionDefinition
from nuiitivet.animation.transition_pattern import FadePattern
from nuiitivet.layout.collapsible import Collapsible
from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.layout.cross_aligned import CrossAligned
from nuiitivet.layout.for_each import ForEach
from nuiitivet.layout.grid import Grid, GridItem
from nuiitivet.layout.scrollable import VerticalScrollable
from nuiitivet.material.buttons import Button
from nuiitivet.material.navigation_visual_state import _paint_widget_with_visual_params
from nuiitivet.material.text import Text
from nuiitivet.modifiers.block_focus_traversal import BlockFocusTraversalBox
from nuiitivet.modifiers.focus import focusable
from nuiitivet.modifiers.transform import TransformBox
from nuiitivet.modifiers.visible import _AnimatedVisibleBox
from nuiitivet.modifiers.pop_guard import pop_guard
from nuiitivet.navigation.navigator import Navigator
from nuiitivet.observable import State
from nuiitivet.observable.runtime import _ThreadClock
from nuiitivet.overlay.overlay_entry import OverlayEntry
from nuiitivet.rendering.sizing import Sizing
from nuiitivet.rendering.skia import make_raster_surface
from nuiitivet.runtime.app import App
from nuiitivet.runtime.chrome import CustomChrome
from nuiitivet.runtime.window import Window
from nuiitivet.testing import AppHarness, ContainedCallbackWarning, mount
from nuiitivet.testing.mount import WidgetHost
from nuiitivet.widgeting import callbacks as _callbacks
from nuiitivet.widgeting.hit_participation import HitParticipationBox
from nuiitivet.widgeting.widget import ComposableWidget, Widget
from nuiitivet.widgets.box import Box
from nuiitivet.widgets.interaction import FocusNode
from nuiitivet.widgets.raster_surface import RasterSurface


SIZE = (400, 300)


def _text(value: object, key: str) -> Widget:
    return Text(value, key=key)  # type: ignore[arg-type]


class _Screen(ComposableWidget):
    """A screen whose button runs a synchronous handler."""

    def __init__(self, work) -> None:
        super().__init__()
        self.status = State("idle")
        self._work = work

    def build(self) -> Widget:
        return Column(
            children=[
                _text(self.status, "status"),
                Button("go", on_click=self._go, key="go"),
            ]
        )

    def _go(self) -> None:
        self.status.value = "working"
        self._work()
        self.status.value = "done"


def _boom() -> None:
    raise ValueError("handler blew up")


# -- the failure this issue exists for -------------------------------------


def test_a_sync_handler_that_raises_fails_at_the_click(nuiitivet_app) -> None:
    """The whole point: the click raises, rather than the assert after it."""
    screen = _Screen(_boom)
    app = nuiitivet_app(screen, size=SIZE)

    with pytest.raises(ValueError, match="handler blew up"):
        app.click(key="go")


def test_without_the_check_the_test_would_have_gone_green(nuiitivet_app) -> None:
    """What ``callback_errors="off"`` restores -- and why it is not the default.

    The handler stops on its first line, ``status`` never reaches ``"done"``,
    and nothing anywhere says so. This is the production behaviour, pinned.
    """
    screen = _Screen(_boom)
    app = nuiitivet_app(screen, size=SIZE, callback_errors="off")

    app.click(key="go")

    assert screen.status.value == "working"  # never reached "done"


def test_the_exception_keeps_its_own_type_and_traceback(nuiitivet_app) -> None:
    """A ``ValueError`` arrives as a ``ValueError``, from the handler's own line."""
    app = nuiitivet_app(_Screen(_boom), size=SIZE)

    with pytest.raises(ValueError) as excinfo:
        app.click(key="go")

    assert excinfo.traceback[-1].name == "_boom"


def test_the_owner_and_the_site_ride_along_as_a_note(nuiitivet_app) -> None:
    app = nuiitivet_app(_Screen(_boom), size=SIZE)

    with pytest.raises(ValueError) as excinfo:
        app.click(key="go")

    note = "\n".join(getattr(excinfo.value, "__notes__", []))
    assert "contained by the framework" in note
    assert 'callback_errors="off"' in note


# -- the containment sites -------------------------------------------------


class _RaisingOnMount(Widget):
    def on_mount(self) -> None:
        super().on_mount()
        raise ValueError("on_mount blew up")


def test_a_raising_on_mount_reaches_the_test() -> None:
    """``mount()`` runs it, so the failure surfaces at the first settle."""
    with pytest.raises(ValueError, match="on_mount blew up"):
        with mount(_RaisingOnMount()) as host:
            host.layout(100, 100)


class _RaisingInvalidate(Widget):
    """A widget whose rebuild raises when its binding source changes."""

    def __init__(self, source) -> None:
        super().__init__()
        self._source = source

    def on_mount(self) -> None:
        super().on_mount()
        self._observe(self._source, lambda _value: None, dependency="text")

    def invalidate(self, immediate: bool = False) -> None:
        raise ValueError("invalidate blew up")


# The change's frame request and the flush each call invalidate(): two failures.
@pytest.mark.filterwarnings("ignore::nuiitivet.testing.ContainedCallbackWarning")
def test_a_raising_invalidate_during_a_binding_flush_reaches_the_test() -> None:
    source = State("a")
    with pytest.raises(ValueError, match="invalidate blew up"):
        with mount(_RaisingInvalidate(source)) as host:
            host.layout(100, 100)
            source.value = "b"
            host.settle()


def test_a_raising_dispose_callback_reaches_the_test() -> None:
    """Contained at unmount, so the only boundary left is the teardown report."""

    class _RaisingDispose(Widget):
        def on_mount(self) -> None:
            super().on_mount()
            self.on_dispose(_boom)

    with pytest.raises(ValueError, match="handler blew up"):
        with mount(_RaisingDispose()) as host:
            host.layout(100, 100)


def _fail(*_args: Any) -> Any:
    raise ValueError("app code blew up")


def _fail_on_one(value: int, *_args: Any) -> Any:
    if value == 1:
        raise ValueError("app code blew up")
    return value


class _RaisingBuild(ComposableWidget):
    def build(self) -> Widget:
        raise ValueError("app code blew up")


class _RaisingScope(ComposableWidget):
    def build(self) -> Widget:
        return self.render_scope("body", _fail)


def _raises_at_settle(host: WidgetHost, action: Callable[[], object]) -> None:
    """Run ``action`` and settle: the settle hands over what the app code raised."""
    action()
    with pytest.raises(ValueError, match="app code blew up"):
        host.settle()


def test_a_raising_build_reaches_the_test_as_itself() -> None:
    with pytest.raises(ValueError, match="app code blew up") as excinfo:
        with mount(_RaisingBuild()) as host:
            host.layout(100, 100)

    assert excinfo.traceback[-1].name == "build"


# The fragment builds as its scope renders, and again as it mounts: two failures.
@pytest.mark.filterwarnings("ignore::nuiitivet.testing.ContainedCallbackWarning")
def test_a_raising_scope_factory_reaches_the_test() -> None:
    with pytest.raises(ValueError, match="app code blew up"):
        with mount(_RaisingScope()) as host:
            host.layout(100, 100)


def test_a_raising_build_measured_unmounted_reaches_the_test() -> None:
    with mount(Widget()) as host:
        host.layout(100, 100)
        _raises_at_settle(host, lambda: _RaisingBuild().preferred_size(100, 100))


class _RaisingPaint(Widget):
    def paint(self, canvas: Any, x: int, y: int, width: int, height: int) -> None:
        raise ValueError("app code blew up")


def _faded_to(alpha: float) -> TransitionDefinition:
    return TransitionDefinition(motion=LinearMotion(1.0), pattern=FadePattern(start_alpha=0.0, end_alpha=alpha))


@pytest.mark.parametrize(
    "wrap",
    [
        Container,
        lambda child: CrossAligned(child, "center"),
        TransformBox,
        lambda child: TransformBox(child, rotation=45.0),
        Collapsible,
        lambda child: _AnimatedVisibleBox(child, True, _faded_to(1.0)),
        lambda child: _AnimatedVisibleBox(child, True, _faded_to(0.5)),
    ],
    ids=[
        "container",
        "cross_aligned",
        "transform_plain",
        "transform_rotated",
        "collapsible",
        "visible_plain",
        "visible_faded",
    ],
)
def test_a_raising_child_paint_reaches_the_test(wrap: Callable[[Widget], Widget]) -> None:
    parent = wrap(_RaisingPaint())
    canvas = make_raster_surface(100, 100).getCanvas()
    with mount(parent) as host:
        host.layout(100, 100)
        with pytest.raises(ValueError, match="app code blew up") as excinfo:
            parent.paint(canvas, 0, 0, 100, 100)
            host.settle()

    assert "_RaisingPaint" in "\n".join(getattr(excinfo.value, "__notes__", []))


def test_a_raising_page_paint_in_a_navigation_layer_reaches_the_test() -> None:
    canvas = make_raster_surface(100, 100).getCanvas()
    with mount(Widget()) as host:
        host.layout(100, 100)
        _raises_at_settle(
            host,
            lambda: _paint_widget_with_visual_params(
                canvas, _RaisingPaint(), 0, 0, 100, 100, opacity=0.5, scale=(1.0, 1.0), translation=(0.0, 0.0)
            ),
        )


class _RaisingInput(Widget):
    """A widget whose own input overrides raise."""

    def __init__(self) -> None:
        super().__init__(width=100, height=100)

    def on_pointer_event(self, event: Any) -> bool:
        raise ValueError("app code blew up")

    def on_scroll_event(self, event: Any) -> bool:
        raise ValueError("app code blew up")

    def on_file_drop_event(self, event: Any) -> bool:
        raise ValueError("app code blew up")


@pytest.mark.parametrize(
    "act",
    [
        lambda app, widget: app.window._dispatch_mouse_press(10, 10),
        lambda app, widget: app.window._dispatch_mouse_scroll(10, 10, 0.0, 1.0),
        lambda app, widget: app.window._dispatch_file_drop(10, 10, ["a.txt"]),
        lambda app, widget: app.window._handle_pointer_cancel(1, widget, None),
    ],
    ids=["pointer", "scroll", "file_drop", "pointer_cancel"],
)
def test_a_raising_input_override_reaches_the_test(nuiitivet_app, act: Callable[[Any, Widget], object]) -> None:
    widget = _RaisingInput()
    app = nuiitivet_app(widget, size=SIZE)

    act(app, widget)

    with pytest.raises(ValueError, match="app code blew up") as excinfo:
        app.settle()

    assert "_RaisingInput" in "\n".join(getattr(excinfo.value, "__notes__", []))


@pytest.mark.parametrize(
    ("handler", "act"),
    [
        ("on_key", lambda window: window._dispatch_key_press("a")),
        ("on_key_up", lambda window: window._dispatch_key_release("a")),
        ("on_text", lambda window: window._dispatch_text("a")),
        ("on_text_motion", lambda window: window._dispatch_text_motion(1)),
        ("on_ime_composition", lambda window: window._dispatch_ime_composition("a", 0, 1)),
    ],
)
def test_a_raising_key_handler_reaches_the_test(
    nuiitivet_app, handler: str, act: Callable[[Any], object]
) -> None:
    widget: Any = Widget(width=100, height=100).modifier(focusable())
    app = nuiitivet_app(widget, size=SIZE)
    node = widget.get_node(FocusNode)
    assert node is not None
    # A text field sets the text handlers; focusable() exposes only the key ones.
    setattr(node, f"_{handler}", _fail)
    node.request_focus()

    act(app.window)

    with pytest.raises(ValueError, match="app code blew up"):
        app.settle()


def test_a_raising_root_paint_in_a_snapshot_reaches_the_test(nuiitivet_app) -> None:
    app = nuiitivet_app(_RaisingPaint(), size=SIZE)

    app.window._render_snapshot(scale=1.0)

    with pytest.raises(ValueError, match="app code blew up"):
        app.settle()


class _RaisingMeasure(Widget):
    def preferred_size(self, max_width: int | None = None, max_height: int | None = None) -> tuple[int, int]:
        raise ValueError("app code blew up")


class _RaisingLayout(Widget):
    def layout(self, width: int, height: int) -> None:
        raise ValueError("app code blew up")


class _RaisingOutsets(Widget):
    def paint_outsets(self) -> tuple[int, int, int, int]:
        raise ValueError("app code blew up")


class _RaisingHitTest(Widget):
    def __init__(self) -> None:
        super().__init__(width=100, height=100)

    def hit_test(self, x: int, y: int) -> Any:
        raise ValueError("app code blew up")


def _notes(excinfo: pytest.ExceptionInfo[BaseException]) -> str:
    return "\n".join(getattr(excinfo.value, "__notes__", []))


_ONE_CHILD_WRAPPERS = [
    TransformBox,
    lambda child: _AnimatedVisibleBox(child, True, _faded_to(1.0)),
    BlockFocusTraversalBox,
    lambda child: HitParticipationBox(child, descend_children=True, self_opaque=False),
    Collapsible,
]
_ONE_CHILD_WRAPPER_IDS = ["transform", "visible", "block_focus_traversal", "hit_participation", "collapsible"]


# A wrapper that measures in its own layout reports there and again at the explicit measure.
@pytest.mark.filterwarnings("ignore::nuiitivet.testing.ContainedCallbackWarning")
@pytest.mark.parametrize(
    "wrap",
    [
        *_ONE_CHILD_WRAPPERS,
        lambda child: Grid(rows=[Sizing.auto()], columns=[Sizing.auto()], children=[GridItem(child, row=0, column=0)]),
        lambda child: Column([child]),
        lambda child: Box(child=child),
    ],
    ids=[*_ONE_CHILD_WRAPPER_IDS, "grid", "column", "box"],
)
def test_a_raising_child_measure_reaches_the_test(wrap: Callable[[Widget], Widget]) -> None:
    parent = wrap(_RaisingMeasure())
    with pytest.raises(ValueError, match="app code blew up") as excinfo:
        with mount(parent) as host:
            host.layout(100, 100)
            parent.preferred_size(100, 100)
            host.settle()

    assert "_RaisingMeasure" in _notes(excinfo) and "preferred_size()" in _notes(excinfo)


# Each layout reports, and the host lays the tree out more than once.
@pytest.mark.filterwarnings("ignore::nuiitivet.testing.ContainedCallbackWarning")
@pytest.mark.parametrize("wrap", _ONE_CHILD_WRAPPERS, ids=_ONE_CHILD_WRAPPER_IDS)
def test_a_raising_child_layout_reaches_the_test(wrap: Callable[[Widget], Widget]) -> None:
    with pytest.raises(ValueError, match="app code blew up") as excinfo:
        with mount(wrap(_RaisingLayout())) as host:
            host.layout(100, 100)

    assert "_RaisingLayout" in _notes(excinfo) and "layout()" in _notes(excinfo)


@pytest.mark.filterwarnings("ignore::nuiitivet.testing.ContainedCallbackWarning")
def test_a_raising_screen_layout_in_a_navigator_reaches_the_test() -> None:
    nav = Navigator(_RaisingLayout())
    # A window sized by its content adds the screen before the mount; else the first paint does.
    nav.add_top_screen()
    with pytest.raises(ValueError, match="app code blew up") as excinfo:
        with mount(nav) as host:
            host.layout(100, 100)

    assert "_RaisingLayout" in _notes(excinfo) and "layout()" in _notes(excinfo)


# A column reads the outsets more than once in one paint.
@pytest.mark.filterwarnings("ignore::nuiitivet.testing.ContainedCallbackWarning")
@pytest.mark.parametrize(
    "wrap",
    [lambda child: Box(child=child), lambda child: CrossAligned(child, "center"), lambda child: Column([child])],
    ids=["box", "cross_aligned", "column"],
)
def test_a_raising_child_paint_outsets_reaches_the_test(wrap: Callable[[Widget], Widget]) -> None:
    parent = wrap(_RaisingOutsets())
    canvas = make_raster_surface(100, 100).getCanvas()
    with pytest.raises(ValueError, match="app code blew up") as excinfo:
        with mount(parent) as host:
            host.layout(100, 100)
            parent.paint_outsets()
            parent.paint(canvas, 0, 0, 100, 100)
            host.settle()

    assert "_RaisingOutsets" in _notes(excinfo) and "paint_outsets()" in _notes(excinfo)


@pytest.mark.parametrize(
    "act",
    [
        lambda window: window._dispatch_mouse_press(10, 10),
        lambda window: window._dispatch_mouse_release(10, 10),
        lambda window: window._dispatch_mouse_motion(10, 10),
        lambda window: window._dispatch_mouse_scroll(10, 10, 0.0, 1.0),
        lambda window: window._dispatch_file_drop(10, 10, ["a.txt"]),
    ],
    ids=["press", "release", "motion", "scroll", "file_drop"],
)
def test_a_raising_hit_test_reaches_the_test(nuiitivet_app, act: Callable[[Any], object]) -> None:
    app = nuiitivet_app(_RaisingHitTest(), size=SIZE)

    act(app.window)

    with pytest.raises(ValueError, match="app code blew up") as excinfo:
        app.settle()

    assert "hit_test()" in _notes(excinfo)


@pytest.mark.parametrize("measured", ["content", "header"])
def test_a_raising_measure_for_an_auto_sized_window_reaches_the_test(measured: str) -> None:
    content: Widget = _RaisingMeasure() if measured == "content" else Widget()
    chrome = CustomChrome(header=_RaisingMeasure()) if measured == "header" else None
    with mount(Widget()) as host:
        host.layout(100, 100)
        _raises_at_settle(
            host, lambda: App(Window(content=content, width="auto", height="auto", chrome=chrome))._build_windows()
        )


class _Ambiguous:
    """An app's value whose truth cannot be told."""

    def __bool__(self) -> bool:
        raise ValueError("app code blew up")


@pytest.mark.parametrize(
    "read",
    [
        lambda flag: _AnimatedVisibleBox(Widget(), flag, _faded_to(1.0)),
        lambda flag: BlockFocusTraversalBox(Widget(), flag),
        lambda flag: HitParticipationBox(Widget(), flag, descend_children=False, self_opaque=False),
        lambda flag: Collapsible(Widget(), opened=flag).blocks_focus_traversal,
        lambda flag: VerticalScrollable(Widget(), scrollbar_visible=flag)._wants_scrollbar(),
    ],
    ids=["visible", "block_focus_traversal", "hit_participation", "collapsible", "scrollable"],
)
def test_a_raising_condition_read_reaches_the_test(read: Callable[[State[Any]], object]) -> None:
    with mount(Widget()) as host:
        host.layout(100, 100)
        _raises_at_settle(host, lambda: read(State(_Ambiguous())))


class _Unprintable:
    """An app's value that cannot be shown as text."""

    def __str__(self) -> str:
        raise ValueError("app code blew up")


def test_a_raising_label_read_of_a_text_reaches_the_test() -> None:
    text = Text(State(_Unprintable()))  # type: ignore[arg-type]
    with mount(Widget()) as host:
        host.layout(100, 100)
        with pytest.raises(ValueError, match="app code blew up") as excinfo:
            text.preferred_size(100, 100)
            host.settle()

    assert "label read" in _notes(excinfo)


@pytest.mark.parametrize(
    "derive",
    [
        lambda source: source.map(_fail_on_one),
        lambda source: source.filter(lambda value: _fail_on_one(value) >= 0, initial=0),
        lambda source: source.scan(lambda total, value: total + _fail_on_one(value), initial=0),
    ],
    ids=["map", "filter", "scan"],
)
def test_a_raising_derivation_reaches_the_test(derive: Callable[[State[int]], Any]) -> None:
    source = State(0)
    derived = derive(source)
    subscription = derived.subscribe(lambda _value: None)
    try:
        with mount(Widget()) as host:
            host.layout(100, 100)
            _raises_at_settle(host, lambda: setattr(source, "value", 1))
    finally:
        subscription.dispose()


def test_a_raising_subscriber_reaches_the_test() -> None:
    source = State(0)
    subscription = source.subscribe(_fail)
    try:
        with mount(Widget()) as host:
            host.layout(100, 100)
            _raises_at_settle(host, lambda: setattr(source, "value", 1))
    finally:
        subscription.dispose()


def test_a_raising_switch_map_thread_function_reaches_the_test() -> None:
    source = State(0)
    results = source.switch_map(lambda value, _cancel: _fail_on_one(value), initial=0)
    subscription = results.subscribe(lambda _value: None)
    try:
        with mount(Widget()) as host:
            host.layout(100, 100)

            def change_and_wait() -> None:
                source.value = 1
                for thread in threading.enumerate():
                    if thread.name.startswith("switch_map:"):
                        thread.join(5.0)

            _raises_at_settle(host, change_and_wait)
    finally:
        subscription.dispose()


async def test_a_raising_switch_map_coroutine_reaches_the_test() -> None:
    async def fetch(value: int) -> int:
        return _fail_on_one(value)

    source = State(0)
    results = source.switch_map(fetch, initial=0)
    subscription = results.subscribe(lambda _value: None)
    try:
        with mount(Widget()) as host:
            host.layout(100, 100)
            source.value = 1
            with pytest.raises(ValueError, match="app code blew up"):
                await host.idle()
    finally:
        subscription.dispose()


async def test_a_raising_on_pop_blocked_on_a_screen_reaches_the_test() -> None:
    nav = Navigator(Widget())
    with mount(nav) as host:
        host.layout(100, 100)
        nav.push(Widget().modifier(pop_guard(False, on_pop_blocked=_fail)))
        host.settle()
        assert await nav.request_back() is True
        with pytest.raises(ValueError, match="app code blew up"):
            host.settle()
        assert len(nav.stack) == 2


async def test_a_raising_on_pop_blocked_in_an_overlay_entry_reaches_the_test() -> None:
    app = App(Window(content=Container()))
    app._build_windows()
    overlay = app._main_window.overlay
    overlay.show(Widget().modifier(pop_guard(False, on_pop_blocked=_fail)), backdrop=True)
    with mount(Widget()) as host:
        host.layout(100, 100)
        assert overlay.request_close_topmost() is True
        assert overlay.has_entries() is True
        with pytest.raises(ValueError, match="app code blew up"):
            host.settle()


class _Builds(ComposableWidget):
    def __init__(self, child: Widget) -> None:
        super().__init__()
        self._child = child

    def build(self) -> Widget:
        return self._child


class _UnchainedOnMount(ComposableWidget):
    def on_mount(self) -> None:
        pass

    def build(self) -> Widget:
        return Widget()


class _UnchainedOnUnmount(Widget):
    def on_unmount(self) -> None:
        pass


@pytest.mark.parametrize("child_type", [_UnchainedOnMount, _UnchainedOnUnmount], ids=["on_mount", "on_unmount"])
def test_an_unchained_hook_in_a_built_subtree_reaches_the_test(child_type: Callable[[], Widget]) -> None:
    with pytest.raises(RuntimeError, match=r"did not call super\(\)"):
        with mount(_Builds(child_type())) as host:
            host.layout(100, 100)


class _ScopedHost(ComposableWidget):
    """A host with one scope, whose ``invalidate()`` raises once when armed."""

    def __init__(self) -> None:
        super().__init__()
        self.armed = False
        self.scope_id = ""

    def build(self) -> Widget:
        with self.scope("body") as handle:
            self.scope_id = handle.id
            return self.render_scope_with_handle(handle, Widget)

    def invalidate(self, immediate: bool = False) -> None:
        if self.armed:
            self.armed = False
            raise ValueError("app code blew up")
        super().invalidate(immediate)


@pytest.mark.parametrize("named", [True, False], ids=["its scope", "no scope of it"])
def test_a_raising_invalidate_for_a_scope_reaches_the_test(named: bool) -> None:
    widget = _ScopedHost()
    with mount(widget) as host:
        host.layout(100, 100)

        def invalidate_scope() -> None:
            widget.armed = True
            widget.invalidate_scope_id(widget.scope_id if named else "no such scope")

        _raises_at_settle(host, invalidate_scope)


class _Observing(Widget):
    """A widget whose ``invalidate()`` raises once when armed."""

    def __init__(self) -> None:
        super().__init__()
        self.armed = False

    def invalidate(self, immediate: bool = False) -> None:
        if self.armed:
            self.armed = False
            raise ValueError("app code blew up")
        super().invalidate(immediate)


def test_a_raising_observe_callback_reaches_the_test() -> None:
    source = State(0)
    widget = _Observing()
    with mount(widget) as host:
        host.layout(100, 100)
        widget._observe(source, _fail_on_one)
        _raises_at_settle(host, lambda: setattr(source, "value", 1))


def test_a_raising_first_observe_callback_reaches_the_test() -> None:
    widget = _Observing()
    with mount(widget) as host:
        host.layout(100, 100)
        _raises_at_settle(host, lambda: widget._observe(State(1), _fail_on_one))


def test_a_raising_invalidate_after_a_binding_change_reaches_the_test() -> None:
    """The first ``invalidate()`` after the change raises; the flush's own call succeeds."""
    source = State(0)
    widget = _Observing()
    with mount(widget) as host:
        host.layout(100, 100)
        widget._observe(source, lambda _value: None, dependency="text")

        def change() -> None:
            widget.armed = True
            source.value = 1

        _raises_at_settle(host, change)


class _RaisingDisposable:
    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    def dispose(self) -> None:
        raise self._exc


def test_a_raising_bound_dispose_reaches_the_test() -> None:
    """Disposed at unmount, so the only boundary left is the teardown report."""
    widget = Widget()
    with pytest.raises(ValueError, match="app code blew up"):
        with mount(widget) as host:
            host.layout(100, 100)
            widget.bind(_RaisingDisposable(ValueError("app code blew up")))


def test_a_raising_draw_function_reaches_the_test() -> None:
    surface = RasterSurface.draw(State(0), _fail, width=80, height=40)
    with pytest.raises(ValueError, match="app code blew up"):
        with mount(surface) as host:
            host.layout(80, 40)


class _RaisingData(State[int]):
    """Data the app's own subclass fails to read once it is broken."""

    broken = False

    @property  # type: ignore[override, misc]
    def value(self) -> int:
        if self.broken:
            raise ValueError("app code blew up")
        return 0


def test_a_raising_data_read_of_a_raster_surface_reaches_the_test() -> None:
    data = _RaisingData(0)
    surface = RasterSurface.draw(data, lambda *_args: None, width=80, height=40)
    with mount(surface) as host:
        host.layout(80, 40)
        data.broken = True
        surface.request_render()
        with pytest.raises(ValueError, match="app code blew up"):
            host.settle()


async def test_a_raising_coroutine_draw_function_reaches_the_test() -> None:
    async def draw(*_args: Any) -> Any:
        _fail()

    with mount(RasterSurface.draw(State(0), draw, width=80, height=40)) as host:
        host.layout(80, 40)
        with pytest.raises(ValueError, match="app code blew up"):
            await host.idle()


def test_a_raising_thread_draw_function_reaches_the_test() -> None:
    release = threading.Event()

    def draw(*_args: Any) -> Any:
        release.wait(5.0)
        _fail()

    with mount(RasterSurface.draw_in_thread(State(0), draw, width=80, height=40)) as host:

        def finish_the_run() -> None:
            release.set()
            for thread in threading.enumerate():
                if thread.name == "RasterSurface.draw_in_thread":
                    thread.join(5.0)

        host.layout(80, 40)
        _raises_at_settle(host, finish_the_run)


def _join_threads(prefix: str) -> None:
    for thread in threading.enumerate():
        if thread.name.startswith(prefix):
            thread.join(5.0)


@pytest.mark.nuiitivet(callback_errors="off")
def test_a_failing_switch_map_thread_run_arms_nothing_when_no_harness_listens() -> None:
    """A report nobody hears is not armed: it would be left due and unfired at teardown.

    The marker takes the plugin's own sink away too, leaving production's empty set.
    """
    from nuiitivet.observable import runtime
    from nuiitivet.testing.clock import HarnessClock

    clock = runtime.get_clock()
    assert isinstance(clock, HarnessClock)
    source = State(0)
    results = source.switch_map(lambda value, _cancel: _fail_on_one(value), initial=0)
    subscription = results.subscribe(lambda _value: None)
    try:
        source.value = 1
        _join_threads("switch_map:")
        assert clock.pending() == []
    finally:
        subscription.dispose()


@pytest.mark.nuiitivet(callback_errors="off")
def test_a_failing_draw_in_thread_run_arms_only_its_hand_back_when_no_harness_listens() -> None:
    release = threading.Event()

    def draw(*_args: Any) -> Any:
        release.wait(5.0)
        _fail()

    surface = RasterSurface.draw_in_thread(State(0), draw, width=80, height=40)
    with mount(surface, callback_errors="off") as host:
        host.layout(80, 40)
        release.set()
        _join_threads("RasterSurface.draw_in_thread")
        assert [pending.fn for pending in host.clock.pending()] == [surface._hand_back]


@pytest.mark.parametrize(
    "for_each",
    [
        lambda: ForEach([0, 1], lambda value, _index: Widget(), key_fn=_fail_on_one),
        lambda: ForEach([0, 1], lambda value, _index: Widget() if _fail_on_one(value) == 0 else Widget()),
    ],
    ids=["key function", "builder"],
)
def test_a_raising_for_each_function_reaches_the_test(for_each: Callable[[], ForEach]) -> None:
    with pytest.raises(ValueError, match="app code blew up"):
        with mount(Column(children=[for_each()])) as host:
            host.layout(100, 100)


def test_a_for_each_builder_that_returns_no_widget_reaches_the_test() -> None:
    with pytest.raises(TypeError, match="must return a Widget, got NoneType"):
        with mount(Column(children=[ForEach([0], lambda _value, _index: None)])) as host:
            host.layout(100, 100)


class _RaisingIterable:
    def __iter__(self) -> Any:
        raise ValueError("app code blew up")


# Each layout pass reads the items again: a second report would be warned.
@pytest.mark.filterwarnings("error::nuiitivet.testing.ContainedCallbackWarning")
def test_raising_for_each_items_reach_the_test_once() -> None:
    with pytest.raises(ValueError, match="app code blew up"):
        with mount(Column(children=[ForEach(_RaisingIterable(), lambda _value, _index: Widget())])) as host:
            host.layout(100, 100)


def _run_on_thread_clock(clock: _ThreadClock, fn: Callable[[float], None]) -> None:
    """Arm ``fn`` and return once the servicing thread is past it."""
    done = threading.Event()
    clock.schedule_once(fn, 0)
    clock.schedule_once(lambda _dt: done.set(), 0.01)
    assert done.wait(5.0)


def test_a_raising_fallback_clock_callback_reaches_the_test() -> None:
    clock = _ThreadClock()
    try:
        with mount(Widget()) as host:
            host.layout(100, 100)
            _raises_at_settle(host, lambda: _run_on_thread_clock(clock, _fail))
    finally:
        clock.cancel_all()


def test_a_fallback_clock_callback_running_across_a_test_boundary_reaches_no_harness() -> None:
    """A callback still running when the next test starts reports to no harness."""
    clock = _ThreadClock()
    started = threading.Event()
    release = threading.Event()

    def slow_failure(_dt: float) -> None:
        started.set()
        release.wait(5.0)
        _fail()

    try:
        with mount(Widget()) as host:
            host.layout(100, 100)
            clock.schedule_once(slow_failure, 0)
            assert started.wait(5.0)
            _report.mark_boundary()
            release.set()
            _run_on_thread_clock(clock, lambda _dt: None)
            host.settle()
    finally:
        clock.cancel_all()


def test_a_raising_browser_clock_callback_reaches_the_test() -> None:
    clock = BrowserClock(lambda: None, lambda _ms: None, lambda _handle: None, now=lambda: 0.0)
    with mount(Widget()) as host:
        host.layout(100, 100)
        clock.schedule_once(_fail, 0)
        _raises_at_settle(host, clock.tick)


@pytest.mark.nuiitivet(callback_errors="off")
def test_a_thread_run_that_outlives_its_test_reaches_no_later_harness() -> None:
    """The run reports through the clock it started under, which the next test does not pump.

    The marker takes the plugin's sink away, so the later harness is the only listener.
    """
    from nuiitivet.observable import runtime
    from nuiitivet.testing.clock import HarnessClock

    release = threading.Event()

    def fetch(value: int, _cancel: Any) -> int:
        release.wait(5.0)
        return _fail_on_one(value)

    source = State(0)
    results = source.switch_map(fetch, initial=0)
    subscription = results.subscribe(lambda _value: None)
    first_clock = runtime.clock
    assert isinstance(first_clock, HarnessClock)
    try:
        source.value = 1
        runtime.set_clock(HarnessClock())
        with mount(Widget(), callback_errors="error") as later:
            later.layout(100, 100)
            release.set()
            for thread in threading.enumerate():
                if thread.name.startswith("switch_map:"):
                    thread.join(5.0)
            later.settle()
    finally:
        runtime.set_clock(first_clock)
        subscription.dispose()

    # The report waits on the clock the run started under, with no harness left to hear it.
    assert first_clock.pending()
    first_clock.pump_immediate()


@pytest.mark.nuiitivet(clock="real")
def test_a_thread_run_that_outlives_a_real_clock_test_reaches_no_later_harness() -> None:
    """The fallback clock the run reports through keeps firing into the next test."""
    from nuiitivet.observable import runtime
    from nuiitivet.testing import _support
    from nuiitivet.testing.clock import HarnessClock

    fallback = runtime.get_clock()
    assert isinstance(fallback, _ThreadClock)
    release = threading.Event()

    def fetch(value: int, _cancel: Any) -> int:
        release.wait(5.0)
        return _fail_on_one(value)

    source = State(0)
    results = source.switch_map(fetch, initial=0)
    subscription = results.subscribe(lambda _value: None)
    try:
        source.value = 1
        # What the plugin does as the next test, on the harness clock, starts.
        _report.mark_boundary()
        _support._set_clock_opted_out(False)
        runtime.set_clock(HarnessClock())
        with mount(Widget()) as later:
            later.layout(100, 100)
            release.set()
            for thread in threading.enumerate():
                if thread.name.startswith("switch_map:"):
                    thread.join(5.0)
            _run_on_thread_clock(fallback, lambda _dt: None)
            later.settle()
    finally:
        runtime.set_clock(fallback)
        subscription.dispose()


async def test_an_off_harness_does_not_take_a_task_failure_from_another() -> None:
    quiet = AppHarness(_Screen(lambda: None), size=SIZE, callback_errors="off")
    loud = AppHarness(_Screen(lambda: None), size=SIZE)

    async def handler() -> None:
        raise ValueError("async handler blew up")

    # Recorded by hand, the "off" harness first, so it hears of the task's end first.
    task = asyncio.get_running_loop().create_task(handler())
    quiet._tasks.record(task)
    loud._tasks.record(task)
    for _ in range(5):
        await asyncio.sleep(0)

    quiet.close()
    with pytest.raises(ValueError, match="async handler blew up"):
        loud.close()


async def test_a_closed_harness_does_not_take_a_task_failure_from_an_open_one() -> None:
    closed = AppHarness(_Screen(lambda: None), size=SIZE)
    still_open = AppHarness(_Screen(lambda: None), size=SIZE)
    release = asyncio.Event()

    async def handler() -> None:
        await release.wait()
        raise ValueError("async handler blew up")

    # Recorded by hand, the closed harness first, so it hears of the task's end first.
    task = asyncio.get_running_loop().create_task(handler())
    closed._tasks.record(task)
    still_open._tasks.record(task)
    closed.close()
    release.set()
    for _ in range(5):
        await asyncio.sleep(0)

    with pytest.raises(ValueError, match="async handler blew up"):
        still_open.close()


def test_a_raising_overlay_entry_on_dispose_reaches_the_test() -> None:
    entry = OverlayEntry(Widget, on_dispose=_fail)
    with mount(Widget()) as host:
        host.layout(100, 100)
        _raises_at_settle(host, entry.dispose)


async def test_two_harnesses_do_not_both_raise_one_async_handler_failure() -> None:
    """Both registries record the task; the first to hear of its end claims the failure."""

    async def handler() -> None:
        raise ValueError("async handler blew up")

    harnesses = [AppHarness(_Screen(lambda: None), size=SIZE) for _ in range(2)]
    _callbacks.invoke_event_handler(handler, error_key="test_click", error_msg="Exception in click handler")
    for _ in range(5):
        await asyncio.sleep(0)

    raised = 0
    for harness in harnesses:
        try:
            harness.close()
        except ValueError:
            raised += 1

    assert raised == 1


# -- the log ----------------------------------------------------------------


class _RaisingOnMountWith(Widget):
    def __init__(self, exc: Exception) -> None:
        super().__init__()
        self._exc = exc

    def on_mount(self) -> None:
        super().on_mount()
        raise self._exc


class _RaisingBuildWith(ComposableWidget):
    def __init__(self, exc: Exception) -> None:
        super().__init__()
        self._exc = exc

    def build(self) -> Widget:
        raise self._exc


class _BindsRaisingDisposable(Widget):
    def __init__(self, exc: Exception) -> None:
        super().__init__()
        self.bind(_RaisingDisposable(exc))


@pytest.mark.parametrize(
    "widget_type",
    [_RaisingOnMountWith, _RaisingBuildWith, _BindsRaisingDisposable],
    ids=["on_mount", "build", "bound dispose"],
)
def test_two_different_errors_at_one_site_are_both_logged(
    widget_type: Callable[[Exception], Widget], caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.ERROR, logger="nuiitivet"):
        for exc in (ValueError("first failure"), TypeError("second failure")):
            with mount(widget_type(exc), callback_errors="off") as host:
                host.layout(100, 100)
    logged = {str(record.exc_info[1]) for record in caplog.records if record.exc_info}

    assert {"first failure", "second failure"} <= logged


@pytest.mark.nuiitivet(callback_errors="off")
def test_one_failing_sink_is_logged_once_for_like_dispose_callbacks(caplog: pytest.LogCaptureFixture) -> None:
    """The report's site names the dispose callback, never its address: the sink's log key holds the site."""

    def _bad_sink(_error) -> None:
        raise RuntimeError("sink blew up")

    _report._error_sinks.add(_bad_sink)
    try:
        with caplog.at_level(logging.ERROR, logger="nuiitivet"):
            for _ in range(2):
                widget = Widget()
                widget.on_dispose(lambda: _boom())
                widget.mount(None)
                widget.unmount()
    finally:
        _report._error_sinks.discard(_bad_sink)
    sink_logs = [record for record in caplog.records if "contained-error sink raised" in record.getMessage()]

    assert len(sink_logs) == 1


# -- levels -----------------------------------------------------------------


def test_warn_reports_everything_once_at_teardown(nuiitivet_app) -> None:
    screen = _Screen(_boom)
    app = nuiitivet_app(screen, size=SIZE, callback_errors="warn")

    app.click(key="go")  # does not raise
    app.click(key="go")

    with pytest.warns(ContainedCallbackWarning, match="2 callback error"):
        app.close()


@pytest.mark.nuiitivet(callback_errors="off")
def test_off_installs_no_sink_at_all(nuiitivet_app) -> None:
    """Not merely quiet: under a test marked off, the framework must see production's empty set."""
    app = nuiitivet_app(_Screen(_boom), size=SIZE, callback_errors="off")

    assert not _report._error_sinks

    app.click(key="go")
    app.close()


def test_a_harness_at_off_excuses_its_failures_from_the_test_wide_check(nuiitivet_app) -> None:
    """The test passes at teardown: what the harness saw is not the plugin's to report."""
    app = nuiitivet_app(_Screen(_boom), size=SIZE, callback_errors="off")

    app.click(key="go")  # does not raise
    app.close()


def test_two_harnesses_at_off_each_excuse_until_their_own_close(nuiitivet_app) -> None:
    """One closing first must not take the other's excuse sink with it."""
    first = nuiitivet_app(_Screen(_boom), size=SIZE, callback_errors="off")
    second = nuiitivet_app(_Screen(_boom), size=SIZE, callback_errors="off")

    first.close()
    second.click(key="go")


def test_an_invalid_level_is_refused() -> None:
    with pytest.raises(ValueError, match="invalid callback_errors"):
        AppHarness(_Screen(_boom), size=SIZE, callback_errors="loud")


# -- teardown, and a test that already failed -------------------------------


def test_an_error_after_the_last_action_still_surfaces_at_close() -> None:
    """The last chance to notice: nothing settles after the failure."""
    app = AppHarness(_Screen(_boom), size=SIZE)
    _report.report_contained(ValueError("late failure"), owner="X", site="late")

    with pytest.raises(ValueError, match="late failure"):
        app.close()


def test_a_second_queued_error_is_warned_rather_than_dropped() -> None:
    """Only one exception can be raised; the rest must not vanish."""
    app = AppHarness(_Screen(_boom), size=SIZE)
    _report.report_contained(ValueError("first"), owner="X", site="a")
    _report.report_contained(ValueError("second"), owner="Y", site="b")

    with pytest.warns(ContainedCallbackWarning, match="second"):
        with pytest.raises(ValueError, match="first"):
            app.close()


def test_a_failing_test_gets_a_warning_rather_than_a_second_failure() -> None:
    """Inverse of the leak check: this is usually *why* the test failed.

    Suppressing it hides the answer, and raising it would replace the failure
    the author is already reading. So it is reported, as a warning.
    """
    from nuiitivet.testing import _support

    app = AppHarness(_Screen(_boom), size=SIZE)
    _report.report_contained(ValueError("the cause"), owner="X", site="a")
    _support._set_test_failed(True)
    try:
        with pytest.warns(ContainedCallbackWarning, match="the cause"):
            app.close()
    finally:
        _support._set_test_failed(False)


def test_two_harnesses_do_not_both_claim_one_failure() -> None:
    """One containment, one report, even though both sinks receive it.

    Which of the two claims it is set iteration order and deliberately not
    specified; that exactly one does is the guarantee.
    """
    harnesses = [AppHarness(_Screen(_boom), size=SIZE) for _ in range(2)]
    _report.report_contained(ValueError("once"), owner="X", site="a")

    raised = 0
    with warnings.catch_warnings():
        warnings.simplefilter("error", ContainedCallbackWarning)
        for harness in harnesses:
            try:
                harness.close()
            except ValueError:
                raised += 1

    assert raised == 1


# -- production behaviour is unchanged --------------------------------------


@pytest.mark.nuiitivet(callback_errors="off")
def test_the_framework_still_contains_when_nothing_is_listening() -> None:
    """No harness, no sink: a raising handler must not kill the frame.

    The regression that matters most here. If this ever fails, the containment
    the framework relies on in production has been turned into a crash by a
    test-only feature.
    """
    assert not _report._error_sinks

    calls: list = []
    _callbacks.invoke_event_handler(
        _boom,
        error_key="test_click",
        error_msg="Exception in click handler",
        owner_name="Button",
    )
    calls.append("survived")

    assert calls == ["survived"]


@pytest.mark.nuiitivet(callback_errors="off")
def test_a_sink_that_raises_cannot_break_the_containment() -> None:
    """A sink runs mid-containment; an exception there defeats the whole point."""

    def _bad_sink(_error) -> None:
        raise RuntimeError("sink blew up")

    _report._error_sinks.add(_bad_sink)
    try:
        _callbacks.invoke_event_handler(
            _boom,
            error_key="test_click",
            error_msg="Exception in click handler",
            owner_name="Button",
        )
    finally:
        _report._error_sinks.discard(_bad_sink)
