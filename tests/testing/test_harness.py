"""``AppHarness``: a whole screen, driven in-process, with no window."""

from __future__ import annotations

import threading
import time
from typing import Optional

import pytest

from nuiitivet.layout.column import Column
from nuiitivet.layout.deck import Deck
from nuiitivet.layout.for_each import ForEach
from nuiitivet.layout.scrollable import VerticalScrollable
from nuiitivet.layout.stack import Stack
from nuiitivet.material.text import Text
from nuiitivet.material.text_fields import TextField
from nuiitivet.material.tooltip_widgets import Tooltip
from nuiitivet.modifiers.hover import hoverable
from nuiitivet.modifiers.size_changed import on_size_changed
from nuiitivet.modifiers.tooltip import tooltip
from nuiitivet.observable import State
from nuiitivet.observable.runtime import get_clock, set_clock
from nuiitivet.testing import (
    ActionNotHandledError,
    AppHarness,
    HarnessClock,
    StaleNodeError,
    TargetNotFoundError,
    TargetNotVisibleError,
)
from nuiitivet.testing._support import _has_immediate_work
from nuiitivet.widgeting.widget import ComposableWidget, Widget


ROW_HEIGHT = 40
VIEWPORT = 100


def _text(value: object, key: str) -> Widget:
    """A keyed Text."""
    return Text(value, key=key)  # type: ignore[arg-type]


class _Counter(ComposableWidget):
    """A screen with state, a keyed readout and a keyed button."""

    def __init__(self) -> None:
        super().__init__()
        self.count = State(0)

    def build(self) -> Widget:
        from nuiitivet.material.buttons import Button

        return Column(
            children=[
                _text(self.count.map(lambda c: f"Count: {c}"), "count"),
                Button("increment", on_click=self._increment, key="increment"),
            ]
        )

    def _increment(self) -> None:
        self.count.value = self.count.value + 1


class _Cell(Widget):
    """A fixed-size hit-testable cell, so a region's content is reachable."""

    def __init__(self, key: str, *, height: int = ROW_HEIGHT) -> None:
        super().__init__(width=VIEWPORT, height=height, key=key)
        self._size = (VIEWPORT, height)

    def preferred_size(
        self, max_width: Optional[int] = None, max_height: Optional[int] = None
    ):
        return self._size


# -- the flagship ----------------------------------------------------------


def test_click_drives_state_and_tree(nuiitivet_app) -> None:
    screen = _Counter()
    app = nuiitivet_app(screen, size=(800, 600))

    app.click(key="increment")

    assert screen.count.value == 1
    assert app.get(key="count").text == "Count: 1"


def test_context_manager_closes_and_unmounts() -> None:
    screen = _Counter()
    with AppHarness(screen, size=(800, 600)) as app:
        assert app.get(key="count").text == "Count: 0"
    assert screen._unmounted is True


def test_size_is_required() -> None:
    with pytest.raises(TypeError):
        AppHarness(_Counter())  # type: ignore[call-arg]


def test_size_is_what_the_tree_is_laid_out_at() -> None:
    with AppHarness(_Counter(), size=(640, 480)) as app:
        assert app.size == (640, 480)


# -- queries ---------------------------------------------------------------


def test_get_lists_available_identities_on_a_miss() -> None:
    with AppHarness(_Counter(), size=(800, 600)) as app:
        with pytest.raises(TargetNotFoundError) as excinfo:
            app.get(key="nope")
        assert "key='count'" in str(excinfo.value)


def test_get_refuses_two_matches_and_names_the_divergence() -> None:
    def screen() -> Widget:
        return Column(children=[_text("Delete", "row-1"), _text("Delete", "row-2")])

    with AppHarness(screen, size=(800, 600)) as app:
        with pytest.raises(TargetNotFoundError) as excinfo:
            app.get(label="Delete")
        message = str(excinfo.value)
        assert "matched 2 widgets" in message
        assert "dev bridge would have taken the first" in message


# -- what is not on screen -------------------------------------------------


class _DeckScreen(ComposableWidget):
    """Two pages that share a label; the second holds a counting button."""

    def __init__(self) -> None:
        super().__init__()
        self.page = State(0)
        self.clicks = 0

    def build(self) -> Widget:
        from nuiitivet.material.buttons import Button

        return Deck(
            children=[
                Text("Save"),
                Column(
                    children=[
                        Text("Save"),
                        Text("Only on page 2"),
                        Button("Go", on_click=self._go, key="go"),
                    ]
                ),
            ],
            index=self.page,
        )

    def _go(self) -> None:
        self.clicks += 1


def test_queries_match_only_the_deck_page_on_screen(nuiitivet_app) -> None:
    screen = _DeckScreen()
    app = nuiitivet_app(screen, size=(400, 300))

    assert app.query(label="Only on page 2") is None
    assert app.get(label="Save").widget.parent is screen.built_child
    assert len(app.get_all(label="Save")) == 1


def test_include_hidden_reaches_a_hidden_page_that_is_not_reachable(nuiitivet_app) -> None:
    app = nuiitivet_app(_DeckScreen(), size=(400, 300))

    assert app.get(key="go", include_hidden=True).is_reachable is False
    assert app.query(label="Only on page 2", include_hidden=True) is not None
    assert len(app.get_all(label="Save", include_hidden=True)) == 2


def test_get_names_include_hidden_when_only_a_hidden_page_matches(nuiitivet_app) -> None:
    app = nuiitivet_app(_DeckScreen(), size=(400, 300))

    with pytest.raises(TargetNotFoundError, match="include_hidden=True"):
        app.get(key="go")


def test_a_miss_with_include_hidden_lists_the_hidden_pages_too(nuiitivet_app) -> None:
    app = nuiitivet_app(_DeckScreen(), size=(400, 300))

    with pytest.raises(TargetNotFoundError, match="Available in the tree: .*key='go'"):
        app.get(key="nope", include_hidden=True)


@pytest.mark.parametrize("verb", ["click", "hover", "scroll_into_view"])
def test_a_targeted_verb_on_a_hidden_page_raises(nuiitivet_app, verb: str) -> None:
    screen = _DeckScreen()
    app = nuiitivet_app(screen, size=(400, 300))

    with pytest.raises(TargetNotVisibleError, match="not on screen"):
        getattr(app, verb)(key="go")

    assert screen.clicks == 0


class _HiddenButtonScreen(ComposableWidget):
    """A button under ``visible(False)``, beside a readout."""

    def __init__(self) -> None:
        super().__init__()
        self.shown = State(False)
        self.clicks = 0

    def build(self) -> Widget:
        from nuiitivet.material.buttons import Button
        from nuiitivet.modifiers.visible import visible

        return Column(
            children=[
                _text("readout", "readout"),
                Button("Go", on_click=self._go, key="go").modifier(visible(self.shown)),
            ]
        )

    def _go(self) -> None:
        self.clicks += 1


def test_a_widget_visible_false_hides_is_not_on_screen(nuiitivet_app) -> None:
    screen = _HiddenButtonScreen()
    app = nuiitivet_app(screen, size=(400, 300))

    with pytest.raises(TargetNotFoundError, match="visible\\(False\\).*include_hidden=True"):
        app.get(key="go")
    assert app.get(key="go", include_hidden=True).is_reachable is False
    with pytest.raises(TargetNotVisibleError, match="not on screen"):
        app.click(key="go")
    assert screen.clicks == 0

    screen.shown.value = True
    app.settle()

    app.click(key="go")
    assert screen.clicks == 1


def test_selecting_the_page_brings_its_widgets_on_screen(nuiitivet_app) -> None:
    screen = _DeckScreen()
    app = nuiitivet_app(screen, size=(400, 300))

    screen.page.value = 1
    app.settle()

    assert app.get(key="go").is_reachable is True
    app.click(key="go")
    assert screen.clicks == 1


async def test_wait_for_counts_only_the_deck_page_on_screen(nuiitivet_app) -> None:
    screen = _DeckScreen()
    app = nuiitivet_app(screen, size=(400, 300))

    await app.wait_for(label="Only on page 2", present=False, timeout=0.5)

    screen.page.value = 1
    await app.wait_for(label="Only on page 2", timeout=0.5)


def test_queries_skip_a_covered_route(nuiitivet_app) -> None:
    from nuiitivet.transition.spec import Transitions

    app = nuiitivet_app(_text("Home", "home"), size=(400, 300))

    app.window.navigator.push(_text("Detail", "detail"), transition=Transitions.empty())
    app.settle()

    assert app.query(key="home") is None
    assert app.get(key="home", include_hidden=True).is_reachable is False
    assert app.get(key="detail").is_reachable is True


# -- Node staleness --------------------------------------------------------


def _list_screen(rows: State) -> Widget:
    """A list whose rows are genuinely rebuilt when the source changes."""
    return Column(children=[ForEach(rows, lambda item, _index: _text(item, item))])


def test_node_from_before_a_rebuild_raises(nuiitivet_app) -> None:
    rows = State(["alpha", "beta"])
    app = nuiitivet_app(lambda: _list_screen(rows), size=(800, 600))
    node = app.get(key="alpha")
    assert node.text == "alpha"

    rows.value = ["beta"]
    app.settle()

    with pytest.raises(StaleNodeError, match="re-query"):
        _ = node.text
    # Re-querying is the habit the error is teaching.
    assert app.query(key="alpha") is None
    assert app.get(key="beta").text == "beta"


def test_stale_message_names_the_action_that_invalidated_it(nuiitivet_app) -> None:
    rows = State(["alpha", "beta"])
    app = nuiitivet_app(lambda: _list_screen(rows), size=(800, 600))
    node = app.get(key="alpha")

    rows.value = ["beta"]
    app.resize(400, 300)

    with pytest.raises(StaleNodeError, match=r"resize\(400, 300\)"):
        _ = node.text


# -- the verbs -------------------------------------------------------------


def test_type_with_nothing_focused_raises(nuiitivet_app) -> None:
    app = nuiitivet_app(_Counter(), size=(800, 600))

    with pytest.raises(ActionNotHandledError, match="click the field first"):
        app.type("hello")


def test_type_can_assert_the_negative_deliberately(nuiitivet_app) -> None:
    app = nuiitivet_app(_Counter(), size=(800, 600))

    result = app.type("hello", require_handled=False)

    assert result["handled"] is False


def test_type_focuses_its_target_first(nuiitivet_app) -> None:
    value = State("")

    def screen() -> Widget:
        return Column(children=[TextField(value, key="field")])

    app = nuiitivet_app(screen, size=(800, 600))
    app.type("hi", key="field")

    assert value.value == "hi"


def test_key_edits_the_focused_text_field(nuiitivet_app) -> None:
    value = State("")

    def screen() -> Widget:
        return Column(children=[TextField(value, key="field")])

    app = nuiitivet_app(screen, size=(800, 600))
    app.type("abc", key="field")

    app.key("backspace")
    assert value.value == "ab"

    app.key("home")
    app.type("X")
    assert value.value == "Xab"

    app.key("delete")
    assert value.value == "Xb"


def test_key_with_shift_extends_the_text_selection(nuiitivet_app) -> None:
    value = State("")

    def screen() -> Widget:
        return Column(children=[TextField(value, key="field")])

    app = nuiitivet_app(screen, size=(800, 600))
    app.type("abc", key="field")
    app.key("home")

    app.key("right", ["shift"])
    app.type("Z")

    # Shift+Right selected "a", so the next character replaced it.
    assert value.value == "Zbc"


def test_key_still_reaches_a_widget_that_reads_arrows_as_key_presses(nuiitivet_app) -> None:
    """The arrow keys carry a text motion *and* stay key presses (a slider steps)."""
    from nuiitivet.material.slider import HorizontalSlider

    slider = HorizontalSlider(value=0.5, min_value=0.0, max_value=1.0, stops=5, key="slider")

    def screen() -> Widget:
        return Column(children=[slider])

    app = nuiitivet_app(screen, size=(800, 600))
    app.click(key="slider")

    app.key("left")

    assert abs(slider.value - 0.25) <= 1e-9


def test_key_with_nothing_bound_raises(nuiitivet_app) -> None:
    app = nuiitivet_app(_Counter(), size=(800, 600))

    with pytest.raises(ActionNotHandledError):
        app.key("f7")


def test_resize_reflows_and_runs_size_callbacks(nuiitivet_app) -> None:
    seen: list[tuple[int, int]] = []

    def screen() -> Widget:
        return Column(
            children=[
                Column(width="wt", height="wt").modifier(
                    on_size_changed(lambda s: seen.append((s.width, s.height)))
                )
            ]
        )

    app = nuiitivet_app(screen, size=(800, 600))
    seen.clear()

    app.resize(400, 300)

    assert seen and seen[-1] == (400, 300)


# -- scrolling and reachability -------------------------------------------


def _scroll_screen() -> Widget:
    rows = [_Cell(f"row-{i}") for i in range(10)]
    return VerticalScrollable(
        Column(children=rows),
        height=VIEWPORT,
        key="list",
    )


def test_scroll_into_view_flips_is_reachable(nuiitivet_app) -> None:
    app = nuiitivet_app(_scroll_screen, size=(VIEWPORT, VIEWPORT))

    assert app.get(key="row-9").is_reachable is False

    app.scroll_into_view(key="row-9")

    assert app.get(key="row-9").is_reachable is True


def test_scroll_refuses_a_row_and_names_the_region(nuiitivet_app) -> None:
    app = nuiitivet_app(_scroll_screen, size=(VIEWPORT, VIEWPORT))

    with pytest.raises(ValueError, match="scroll_into_view"):
        app.scroll(key="row-1", dy=1)


def test_scroll_moves_the_region(nuiitivet_app) -> None:
    app = nuiitivet_app(_scroll_screen, size=(VIEWPORT, VIEWPORT))

    result = app.scroll(key="list", dy=2)

    assert result.get("offset", 0) > 0


# -- hover -----------------------------------------------------------------


class _HoverScreen(ComposableWidget):
    """Two hoverable cells and a readout of which one the pointer is on."""

    def __init__(self) -> None:
        super().__init__()
        self.over = State("none")
        self.seen: list[tuple[str, bool]] = []

    def build(self) -> Widget:
        return Column(
            children=[
                _Cell("a").modifier(hoverable(lambda on: self._record("a", on))),
                _Cell("b").modifier(hoverable(lambda on: self._record("b", on))),
                _text(self.over, "over"),
            ]
        )

    def _record(self, name: str, on: bool) -> None:
        self.seen.append((name, on))
        if on:
            self.over.value = name
        elif self.over.value == name:
            self.over.value = "none"


def test_hover_enters_the_target_and_the_tree_settles(nuiitivet_app) -> None:
    screen = _HoverScreen()
    app = nuiitivet_app(screen, size=(400, 300))

    result = app.hover(key="a")

    assert screen.seen == [("a", True)]
    assert app.get(key="over").text == "a"
    assert result["hovered"]["key"] == "a"


def test_hover_to_a_point_moves_the_pointer_between_widgets(nuiitivet_app) -> None:
    screen = _HoverScreen()
    app = nuiitivet_app(screen, size=(400, 300))
    a_rect = app.get(key="a").rect
    b_rect = app.get(key="b").rect

    app.hover(x=a_rect[0] + 1, y=a_rect[1] + 1)
    app.hover(x=b_rect[0] + 1, y=b_rect[1] + 1)
    app.hover(x=399, y=299)

    assert screen.seen == [("a", True), ("a", False), ("b", True), ("b", False)]
    assert app.get(key="over").text == "none"


def test_hover_onto_a_row_scrolled_out_of_view_raises(nuiitivet_app) -> None:
    app = nuiitivet_app(_scroll_screen, size=(VIEWPORT, VIEWPORT))

    with pytest.raises(TargetNotVisibleError, match="scroll_into_view"):
        app.hover(key="row-9")


def test_hover_onto_a_covered_target_raises(nuiitivet_app) -> None:
    entered: list[bool] = []
    beneath = _Cell("beneath", height=VIEWPORT).modifier(hoverable(entered.append))
    cover = _Cell("cover", height=VIEWPORT).modifier(hoverable())
    app = nuiitivet_app(Stack(children=[beneath, cover]), size=(VIEWPORT, VIEWPORT))

    with pytest.raises(TargetNotVisibleError, match="covered by"):
        app.hover(key="beneath")

    assert entered == []


async def test_hover_opens_a_tooltip_and_moving_away_closes_it(nuiitivet_app) -> None:
    from nuiitivet.material.buttons import Button

    tip = tooltip(Tooltip("Save the file"), show_delay=0.05)
    screen = Column(children=[Button("Save", key="save").modifier(tip)], padding=100)
    app = nuiitivet_app(screen, size=(400, 300))

    app.hover(key="save")
    await app.wait_for(label="Save the file")

    app.hover(x=0, y=0)
    await app.wait_for(label="Save the file", present=False)


# -- settle: what is pumped and what is not -------------------------------


def test_settle_applies_a_write_from_a_worker_thread(
    nuiitivet_app,
) -> None:
    label = State("before")

    def screen() -> Widget:
        return Column(children=[_text(label, "greeting")])

    app = nuiitivet_app(screen, size=(800, 600))

    worker = threading.Thread(target=lambda: setattr(label, "value", "after"))
    worker.start()
    worker.join()

    # The write is queued on the clock, not applied: without the pump the test
    # would read "before" and pass on it.
    assert app.get(key="greeting").text == "before"

    app.settle()

    assert app.get(key="greeting").text == "after"


def test_settle_converges_while_a_worker_thread_keeps_writing(nuiitivet_app) -> None:
    """A live background thread is not a tree that will not stop moving.

    Every cross-thread write arms a zero-delay callback, so a worker writing in
    a loop keeps zero-delay work pending for as long as it runs. Counting that
    towards the convergence bound would turn any test with a background thread
    into ``LayoutNotConvergedError``.
    """
    label = State("before")

    def screen() -> Widget:
        return Column(children=[_text(label, "greeting")])

    app = nuiitivet_app(screen, size=(800, 600))

    stop = threading.Event()

    def worker() -> None:
        i = 0
        while not stop.is_set():
            i += 1
            label.value = f"tick-{i}"

    thread = threading.Thread(target=worker)
    thread.start()
    try:
        for _ in range(5):
            app.settle()  # must not raise
    finally:
        stop.set()
        thread.join()

    app.settle()
    assert app.get(key="greeting").text.startswith("tick-")


def test_immediate_work_counts_only_what_this_thread_armed() -> None:
    """The convergence question is "has the tree stopped", not "is the app idle".

    Zero-delay work armed here still counts -- that is the self-rescheduling
    the settle bound exists to catch. Identical work armed by another thread
    does not.
    """
    clock = HarnessClock()

    clock.schedule_once(lambda dt: None, 0)
    assert _has_immediate_work(clock) is True

    clock.cancel_all()
    thread = threading.Thread(target=lambda: clock.schedule_once(lambda dt: None, 0))
    thread.start()
    thread.join()

    assert clock.pending(), "the worker's callback is still armed and will be pumped"
    assert _has_immediate_work(clock) is False


def test_settle_leaves_a_debounce_armed(nuiitivet_app) -> None:
    source = State("")
    debounced = source.debounce(0.3)
    seen: list[str] = []
    debounced.subscribe(seen.append)

    app = nuiitivet_app(_Counter(), size=(800, 600))

    source.value = "hel"
    app.settle()

    # Delayed work stays frozen: making it fire requires real time to pass,
    # which is what the clock's own pump() is for.
    assert seen == []
    assert any(p.delay > 0 for p in app.clock.pending())


def test_a_delayed_effect_fires_once_time_really_passes(nuiitivet_app) -> None:
    source = State("")
    debounced = source.debounce(0.01)
    seen: list[str] = []
    debounced.subscribe(seen.append)

    app = nuiitivet_app(_Counter(), size=(800, 600))
    source.value = "hel"
    time.sleep(0.02)
    app.clock.pump()

    assert seen == ["hel"]


# -- clock resolution ------------------------------------------------------


def test_harness_installs_its_own_clock_when_none_is_installed() -> None:
    """The `with AppHarness(...)` outside pytest case, in miniature."""

    class _NotAHarnessClock:
        def schedule_once(self, fn, delay):  # pragma: no cover - never pumped
            pass

        def schedule_interval(self, fn, interval):  # pragma: no cover
            pass

        def unschedule(self, fn):  # pragma: no cover
            pass

    outsider = _NotAHarnessClock()
    previous = get_clock()
    set_clock(outsider)
    try:
        with AppHarness(_Counter(), size=(800, 600)) as app:
            assert isinstance(get_clock(), HarnessClock)
            app.click(key="increment")
        # Restored, so the harness leaves the process as it found it.
        assert get_clock() is outsider
    finally:
        set_clock(previous)


@pytest.mark.nuiitivet(clock="real")
def test_harness_refuses_a_test_that_opted_out_of_the_harness_clock() -> None:
    from nuiitivet.testing import _support

    with pytest.raises(RuntimeError, match='clock="real"'):
        AppHarness(_Counter(), size=(800, 600))
    # Refused before anything was built, so nothing is left registered to warn
    # about at teardown.
    assert _support.open_harnesses() == []


# -- teardown --------------------------------------------------------------


def test_teardown_hooks_run_on_close() -> None:
    ran: list[str] = []
    with AppHarness(_Counter(), size=(800, 600)) as app:
        app.add_teardown_hook(lambda: ran.append("first"))
        app.add_teardown_hook(lambda: ran.append("second"))
    assert ran == ["first", "second"]


def test_teardown_hooks_run_when_the_test_body_raised() -> None:
    ran: list[str] = []
    with pytest.raises(ValueError):
        with AppHarness(_Counter(), size=(800, 600)) as app:
            app.add_teardown_hook(lambda: ran.append("ran"))
            raise ValueError("the test failed")
    assert ran == ["ran"]


def test_a_closed_harness_refuses_further_use() -> None:
    app = AppHarness(_Counter(), size=(800, 600))
    app.close()
    with pytest.raises(RuntimeError, match="is closed"):
        app.click(key="increment")


def test_a_construction_that_failed_leaves_nothing_registered() -> None:
    """A half-built harness must not be reported as one the test forgot."""
    from nuiitivet.testing import _support

    before = len(_support.open_harnesses())
    with pytest.raises(ValueError):
        AppHarness(_Counter(), size=("wide", "tall"))  # type: ignore[arg-type]
    assert len(_support.open_harnesses()) == before
