"""``is_open`` of a popup in a running app: it follows the overlay entry, and opens a popup from the start."""

from __future__ import annotations

import gc
import weakref
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Callable, Optional

import pytest

from nuiitivet.input.codes import BUTTON_RIGHT
from nuiitivet.layout.collapsible import Collapsible
from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.layout.deck import Deck
from nuiitivet.material.buttons import Button
from nuiitivet.material.dropdown_field import DropdownField, DropdownOption
from nuiitivet.material.search import DockedSearchBar
from nuiitivet.material.text import Text
from nuiitivet.material.transition_spec import MaterialTransitions
from nuiitivet.modifiers.context_menu import context_menu
from nuiitivet.modifiers.focus import focusable
from nuiitivet.modifiers.popup import PopupBox, popup
from nuiitivet.modifiers.tooltip import TooltipBox, tooltip
from nuiitivet.modifiers.visible import visible
from nuiitivet.observable import protocols
from nuiitivet.observable.value import State
from nuiitivet.overlay.overlay_aware import OverlayAware
from nuiitivet.overlay.result import OverlayDismissReason
from nuiitivet.widgeting.widget import ComposableWidget, Widget
from nuiitivet.widgets.interaction import FocusSource


class _Content(Container):
    """Popup content of a fixed size, with a hook at each end of its life."""

    def __init__(
        self,
        *,
        on_shown: Optional[Callable[[], None]] = None,
        on_gone: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(Text("content"), width=80, height=40, key="content")
        self._on_shown = on_shown
        self._on_gone = on_gone

    def on_mount(self) -> None:
        super().on_mount()
        if self._on_shown is not None:
            self._on_shown()

    def on_unmount(self) -> None:
        if self._on_gone is not None:
            self._on_gone()
        super().on_unmount()


class _AwareContent(Container, OverlayAware[str]):
    """Popup content that closes itself through its handle."""


def _anchor() -> Widget:
    return Container(Text("anchor"), width=100, height=60, key="anchor")


def _box(content: Widget, is_open: State[bool], **kwargs: Any) -> PopupBox:
    box = _anchor().modifier(popup(content, is_open=is_open, **kwargs))
    assert isinstance(box, PopupBox)
    return box


async def _escape(app: Any) -> None:
    app.key("escape")
    await app.idle()  # the window runs the back action as a task


def _back_action(app: Any) -> None:
    """What Escape runs, with no frame and no clock after it."""
    app.window.overlay.request_close_topmost()


def _tap_outside(app: Any) -> None:
    app.click(x=290, y=290)


async def _opened(app: Any, is_open: State[bool]) -> None:
    is_open.value = True
    await app.idle()
    assert len(app.open_overlays) == 1


# ---------------------------------------------------------------------------
# The entry ends
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("close", [_back_action, _tap_outside])
@pytest.mark.parametrize("transition", [None, MaterialTransitions.dialog()], ids=["at-once", "exit-motion"])
async def test_is_open_is_false_in_the_dispatch_that_closes_the_popup(
    nuiitivet_app: Any, close: Callable[[Any], None], transition: Any
) -> None:
    is_open = State(False)
    app = nuiitivet_app(Column([_box(_Content(), is_open, transition=transition)]), size=(300, 300))
    await _opened(app, is_open)

    close(app)

    assert is_open.value is False


async def test_a_toggle_right_after_the_dismissal_opens_the_popup(nuiitivet_app: Any) -> None:
    is_open = State(False)
    app = nuiitivet_app(Column([_box(_Content(), is_open)]), size=(300, 300))
    await _opened(app, is_open)
    await _escape(app)

    is_open.value = not is_open.value
    app.settle()

    assert is_open.value is True
    assert len(app.open_overlays) == 1


async def test_is_open_follows_content_that_closes_itself_and_a_cleared_overlay(nuiitivet_app: Any) -> None:
    is_open = State(False)
    content = _AwareContent(Text("content"), width=80, height=40)
    app = nuiitivet_app(Column([_box(content, is_open)]), size=(300, 300))
    await _opened(app, is_open)
    content.overlay_handle.close("done")
    assert is_open.value is False

    await _opened(app, is_open)
    app.window.overlay.clear()
    assert is_open.value is False


async def test_every_user_of_popup_follows_the_escape(nuiitivet_app: Any) -> None:
    search_open = State(False)
    menu_open = State(False)
    search = DockedSearchBar(State(""), suggestions=["apple"], is_open=search_open)
    dropdown = DropdownField([DropdownOption("a", "A")], label="Letter")
    menu = _anchor().modifier(context_menu(_Content(), is_open=menu_open))
    tip = _anchor().modifier(tooltip(_Content()))
    assert isinstance(tip, TooltipBox)
    app = nuiitivet_app(Column([search, dropdown, menu, tip]), size=(480, 600))

    for is_open in (search_open, dropdown._is_open, menu_open, tip.is_open):
        await _opened(app, is_open)
        await _escape(app)
        assert is_open.value is False
        await app.idle()
        assert app.open_overlays == ()


async def test_a_handler_that_opens_the_popup_again_as_it_closes_shows_it(nuiitivet_app: Any) -> None:
    """The content is off the overlay by the time ``is_open`` turns False, so it can be shown again."""
    is_open = State(False)
    content = _Content()
    app = nuiitivet_app(Column([_box(content, is_open)]), size=(300, 300))
    await _opened(app, is_open)
    closes: list[bool] = []

    def open_again(opened: bool) -> None:
        if not opened and not closes:
            closes.append(True)
            is_open.value = True

    is_open.subscribe(open_again)
    await _escape(app)

    assert closes == [True]
    assert is_open.value is True
    assert app.open_overlays == (content,)
    assert content._mounted

    await _escape(app)
    assert is_open.value is False
    assert app.open_overlays == ()


async def test_a_popup_opened_again_during_its_exit_motion_keeps_its_content(nuiitivet_app: Any) -> None:
    is_open = State(False)
    content = _Content()
    app = nuiitivet_app(
        Column([_box(content, is_open, transition=MaterialTransitions.dialog())]), size=(300, 300)
    )
    await _opened(app, is_open)
    await _escape(app)
    assert len(app.open_overlays) == 1, "the exit motion still shows it"

    is_open.value = True
    app.settle()
    layer = app.window.overlay._layer_stack.layers[-1]
    assert app.open_overlays == (content,)
    await app.wait_for(lambda: layer.transition_progress_obs.value == 1.0, timeout=10.0)

    assert app.open_overlays == (content,)
    assert content._mounted


async def test_content_that_writes_is_open_as_it_unmounts_can_be_opened_during_its_exit_motion(
    nuiitivet_app: Any,
) -> None:
    """Opening it again unmounts the content first; that write ends the last showing, not the new one."""
    is_open = State(False)
    content = _Content(on_gone=lambda: setattr(is_open, "value", False))
    app = nuiitivet_app(
        Column([_box(content, is_open, transition=MaterialTransitions.dialog())]), size=(300, 300)
    )
    await _opened(app, is_open)
    await _escape(app)
    assert app.open_overlays == (content,), "the exit motion still shows it"

    is_open.value = True
    app.settle()

    assert is_open.value is True
    assert app.open_overlays == (content,)
    assert content._mounted
    await _escape(app)
    assert is_open.value is False
    await app.wait_for(lambda: not app.open_overlays, timeout=10.0)


async def test_an_is_open_write_while_the_overlay_removes_the_entry(nuiitivet_app: Any) -> None:
    """The content writes ``is_open`` as it unmounts, in the middle of the removal."""
    is_open = State(False)
    seen: list[bool] = []
    content = _Content(on_gone=lambda: setattr(is_open, "value", False))
    app = nuiitivet_app(Column([_box(content, is_open)]), size=(300, 300))
    await _opened(app, is_open)
    is_open.subscribe(seen.append)

    await _escape(app)

    assert seen == [False]
    assert app.open_overlays == ()
    await _opened(app, is_open)


async def test_content_that_closes_the_popup_as_it_mounts_leaves_it_closed(nuiitivet_app: Any) -> None:
    is_open = State(False)
    content = _Content(on_shown=lambda: setattr(is_open, "value", False))
    app = nuiitivet_app(Column([_box(content, is_open)]), size=(300, 300))

    is_open.value = True
    await app.idle()

    assert is_open.value is False
    assert app.open_overlays == ()


@pytest.mark.parametrize("close", [_back_action, _tap_outside])
async def test_a_popup_its_anchor_opens_on_focus_stays_dismissed(
    nuiitivet_app: Any, close: Callable[[Any], None]
) -> None:
    """The dismissal gives the focus back to the anchor, which is no new request to open."""
    is_open = State(False)
    focused: list[bool] = []

    def open_on_focus(has_focus: bool, source: FocusSource) -> None:
        del source
        focused.append(has_focus)
        if has_focus:
            is_open.value = True

    anchor = _anchor().modifier(focusable(on_focus_change=open_on_focus))
    app = nuiitivet_app(
        Column([anchor.modifier(popup(Button("inside", on_click=lambda: None), is_open=is_open))]), size=(300, 300)
    )
    app.key("tab")
    await app.idle()
    assert is_open.value is True
    assert focused == [True, False], "the popup took the focus"

    close(app)
    await app.idle()

    assert focused == [True, False, True]
    assert is_open.value is False
    assert app.open_overlays == ()


def _dismiss_by_timeout(app: Any, content: Widget) -> None:
    overlay = app.window.overlay
    entry = next(entry for entry in overlay.open_entries if entry.content is content)
    overlay._dismiss_entry(entry, reason=OverlayDismissReason.TIMEOUT)


def _clear(app: Any, content: Widget) -> None:
    del content
    app.window.overlay.clear()


class _FocusedPopup:
    """An anchor with the focus, and its open popup that took the focus from it."""

    def __init__(self, app_factory: Any, *, transition: Any = None) -> None:
        self.is_open = State(False)
        self.anchor_focused = False
        self.content = Container(Button("inside", on_click=lambda: None))
        anchor = _anchor().modifier(focusable(on_focus_change=self._on_anchor_focus))
        self.box = anchor.modifier(popup(self.content, is_open=self.is_open, transition=transition))
        self.app = app_factory(Column([self.box]), size=(300, 300))

    def _on_anchor_focus(self, has_focus: bool, source: FocusSource) -> None:
        del source
        self.anchor_focused = has_focus

    async def open(self) -> None:
        self.app.key("tab")
        assert self.anchor_focused
        await _opened(self.app, self.is_open)
        assert not self.anchor_focused


class _Dialog:
    """Modal content whose button notes, at each focus change, whether it had a layout by then."""

    def __init__(self) -> None:
        self.focus_changes: list[tuple[bool, bool]] = []
        self.stop = Container(Text("stop"), width=60, height=30)
        self.content = Container(self.stop.modifier(focusable(on_focus_change=self._on_focus)))

    def _on_focus(self, has_focus: bool, source: FocusSource) -> None:
        del source
        self.focus_changes.append((has_focus, self.stop.global_layout_rect is not None))


@pytest.mark.parametrize("transition", [None, MaterialTransitions.dialog()], ids=["at-once", "exit-motion"])
@pytest.mark.parametrize("end", [_dismiss_by_timeout, _clear])
async def test_an_entry_the_overlay_ends_gives_the_focus_back_to_the_anchor(
    nuiitivet_app: Any, end: Callable[[Any, Widget], None], transition: Any
) -> None:
    popped = _FocusedPopup(nuiitivet_app, transition=transition)
    await popped.open()

    end(popped.app, popped.content)
    assert popped.is_open.value is False
    await popped.app.wait_for(lambda: not popped.app.open_overlays, timeout=10.0)
    await popped.app.idle()

    assert popped.anchor_focused


async def test_a_popup_that_ends_under_a_dialog_leaves_the_focus_in_the_dialog(nuiitivet_app: Any) -> None:
    popped = _FocusedPopup(nuiitivet_app)
    await popped.open()
    dialog = _Dialog()
    popped.app.window.overlay.show(dialog.content)
    await popped.app.idle()

    _dismiss_by_timeout(popped.app, popped.content)
    await popped.app.idle()
    assert dialog.focus_changes == [(True, True)]
    assert not popped.anchor_focused

    await _escape(popped.app)
    assert popped.anchor_focused


async def test_a_dialog_shown_just_before_the_popup_ends_takes_the_focus_after_its_layout(nuiitivet_app: Any) -> None:
    popped = _FocusedPopup(nuiitivet_app)
    await popped.open()
    dialog = _Dialog()

    popped.app.window.overlay.show(dialog.content)
    _dismiss_by_timeout(popped.app, popped.content)
    assert dialog.focus_changes == []
    await popped.app.idle()

    assert dialog.focus_changes == [(True, True)]
    await _escape(popped.app)
    assert popped.anchor_focused


async def test_a_popup_over_a_dialog_gives_the_focus_back_inside_the_dialog(nuiitivet_app: Any) -> None:
    is_open = State(False)
    focused: list[bool] = []
    anchor = _anchor().modifier(focusable(on_focus_change=lambda has_focus, _source: focused.append(has_focus)))
    content = Container(Button("inside", on_click=lambda: None))
    app = nuiitivet_app(Column([Text("page")]), size=(300, 300))
    app.window.overlay.show(Container(anchor.modifier(popup(content, is_open=is_open))))
    await app.idle()
    assert focused == [True]
    is_open.value = True
    await app.idle()
    assert focused == [True, False]

    _dismiss_by_timeout(app, content)

    assert focused == [True, False, True]
    assert len(app.open_overlays) == 1


async def test_a_dismissed_tooltip_stays_away_while_the_pointer_stays(nuiitivet_app: Any) -> None:
    """The tooltip hears of the Escape while ``is_open`` is still True."""
    heard: list[bool] = []

    class _Tip(TooltipBox):
        def _on_closed_externally(self) -> None:
            heard.append(self.is_open.value)
            super()._on_closed_externally()

    region = _anchor().modifier(tooltip(_Content())).children[0]
    assert isinstance(region, Widget)
    region._parent = None
    tip = _Tip(region, _Content(), show_delay=0.0)
    app = nuiitivet_app(Column([tip]), size=(300, 300))
    app.hover(x=50, y=30)
    await app.idle()
    assert tip.is_open.value is True

    await _escape(app)
    assert heard == [True]
    assert tip.is_open.value is False

    app.hover(x=52, y=32)
    await app.idle()
    assert tip.is_open.value is False


# ---------------------------------------------------------------------------
# The anchor leaves the tree
# ---------------------------------------------------------------------------


async def test_an_anchor_removed_while_open_keeps_is_open_for_its_next_mount(nuiitivet_app: Any) -> None:
    is_open = State(False)
    box = _box(_Content(), is_open)
    column = Column([box])
    app = nuiitivet_app(column, size=(300, 300))
    await _opened(app, is_open)

    column.remove_child(box)
    await app.idle()
    assert app.open_overlays == ()
    assert is_open.value is True

    column.add_child(box)
    await app.idle()
    assert len(app.open_overlays) == 1
    await _escape(app)
    assert is_open.value is False


async def test_an_is_open_write_while_the_anchor_unmounts(nuiitivet_app: Any) -> None:
    """The app closes the popup in the anchor's unmount callback, after the box has closed the entry."""
    is_open = State(False)
    box = _box(_Content(), is_open)
    box.add_unmount_callback(lambda: setattr(is_open, "value", False))
    column = Column([box])
    app = nuiitivet_app(column, size=(300, 300))
    await _opened(app, is_open)

    column.remove_child(box)
    await app.idle()
    assert app.open_overlays == ()
    assert is_open.value is False

    column.add_child(box)
    await app.idle()
    assert app.open_overlays == ()


class _LaysOutLater(Widget):
    """A parent that gives its child no layout until told."""

    def __init__(self, child: Widget) -> None:
        super().__init__(width=200, height=200)
        self._ready = False
        self.add_child(child)

    def make_ready(self) -> None:
        self._ready = True
        self.mark_needs_layout()

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)
        if self._ready:
            child = self.children[0]
            assert isinstance(child, Widget)
            child.layout(100, 60)
            child.set_layout_rect(20, 10, 100, 60)


@pytest.fixture
def collector_off() -> Iterator[None]:
    """Only reference counting frees anything during the test."""
    gc.collect()
    gc.disable()
    yield
    gc.enable()
    gc.collect()


@contextmanager
def _untracked() -> Iterator[None]:
    """Pause the harness's subscription registry, which keeps an unmounted widget alive until the test ends."""
    saved = protocols._subscription_tracker
    protocols._set_subscription_tracker(None)
    try:
        yield
    finally:
        protocols._set_subscription_tracker(saved)


@pytest.mark.parametrize("closed_by", ["escape", "unmount"])
async def test_a_closed_popup_is_released_with_its_anchor(nuiitivet_app: Any, closed_by: str) -> None:
    with _untracked():
        content = _Content()
        box = _box(content, State(True))
        column = Column([box])
        app = nuiitivet_app(column, size=(300, 300))
        assert box._handle is not None
        outcome = box._handle._outcome
        assert app.open_overlays == (content,)
        if closed_by == "escape":
            await _escape(app)
        column.remove_child(box)
        await app.idle()
        ref = weakref.ref(box)
        del box
        gc.collect()

    assert outcome.result is not None
    assert ref() is None, "neither the overlay nor the outcome of its entry keeps the box"


async def test_an_anchor_removed_before_its_popup_opened_is_freed_at_once(
    nuiitivet_app: Any, collector_off: None
) -> None:
    with _untracked():
        box = _box(_Content(), State(True))
        parent = _LaysOutLater(box)
        column = Column([parent])
        app = nuiitivet_app(column, size=(300, 300))
        assert box._size_callbacks, "it waits for the rect"
        column.remove_child(parent)
        await app.idle()
        ref = weakref.ref(box)
        del box, parent

    assert ref() is None, "the callback that waits for the rect left no cycle behind"


# ---------------------------------------------------------------------------
# Open from the start
# ---------------------------------------------------------------------------


def test_the_harness_starts_with_a_popup_open_from_the_start(nuiitivet_app: Any) -> None:
    content = _Content()
    app = nuiitivet_app(Column([_box(content, State(True))]), size=(300, 300))

    assert app.open_overlays == (content,)
    assert content.global_layout_rect == (0, 60, 80, 40), "below the anchor the first layout placed"


def test_the_other_users_of_popup_open_from_the_start(nuiitivet_app: Any) -> None:
    menu = _Content()
    app = nuiitivet_app(
        Column(
            [
                DockedSearchBar(State(""), suggestions=["apple"], is_open=State(True)),
                _anchor().modifier(context_menu(menu, is_open=State(True))),
            ]
        ),
        size=(480, 600),
    )

    assert len(app.open_overlays) == 2
    assert menu in app.open_overlays


def test_a_popup_inside_a_popup_opens_from_the_start(nuiitivet_app: Any) -> None:
    inner = _Content()
    outer = Container(_box(inner, State(True)), width=120, height=80)
    app = nuiitivet_app(Column([_box(outer, State(True))]), size=(300, 400))

    assert app.open_overlays == (outer, inner)


@pytest.mark.parametrize("hidden_by", ["deck", "visible", "collapsible"])
def test_the_harness_starts_with_a_hidden_anchor_open_from_the_start(nuiitivet_app: Any, hidden_by: str) -> None:
    """A hidden anchor is laid out as a shown one is, so its popup opens as a write of ``is_open`` opens it."""
    content = _Content()
    box = _box(content, State(True))
    root: Widget
    if hidden_by == "deck":
        root = Deck([Text("page"), box], index=0)
    elif hidden_by == "visible":
        root = Column([box.modifier(visible(State(False)))])
    else:
        root = Column([Collapsible(box, opened=False)])

    app = nuiitivet_app(root, size=(300, 300))

    assert app.open_overlays == (content,)


def test_a_popup_waits_for_an_anchor_whose_rect_comes_later(nuiitivet_app: Any) -> None:
    content = _Content()
    parent = _LaysOutLater(_box(content, State(True)))
    app = nuiitivet_app(Column([parent]), size=(300, 300))
    assert app.open_overlays == ()

    parent.make_ready()
    app.settle()

    assert app.open_overlays == (content,)
    assert content.global_layout_rect == (20, 70, 80, 40)


@pytest.mark.parametrize("ended_by", ["is_open", "removal"])
def test_a_popup_closed_before_its_anchor_is_laid_out_stays_closed(nuiitivet_app: Any, ended_by: str) -> None:
    is_open = State(True)
    box = _box(_Content(), is_open)
    parent = _LaysOutLater(box)
    app = nuiitivet_app(Column([parent]), size=(300, 300))

    if ended_by == "is_open":
        is_open.value = False
        parent.make_ready()
    else:
        parent.remove_child(box)
    app.settle()

    assert app.open_overlays == ()


async def test_a_resize_of_the_anchor_does_not_bring_back_a_dismissed_popup(nuiitivet_app: Any) -> None:
    is_open = State(True)
    anchor = Container(Text("anchor"), width=100, height=60)
    app = nuiitivet_app(Column([anchor.modifier(popup(_Content(), is_open=is_open))]), size=(300, 300))
    await _escape(app)
    assert is_open.value is False

    app.resize(200, 50)

    assert app.open_overlays == ()


def test_an_anchor_laid_out_before_it_joins_a_window_opens_its_popup(nuiitivet_app: Any) -> None:
    content = _Content()
    box = _box(content, State(True))
    box.layout(100, 60)
    box.set_layout_rect(0, 0, 100, 60)
    assert box.global_visual_rect is not None

    app = nuiitivet_app(Column([box]), size=(300, 300))

    assert app.open_overlays == (content,)


def test_an_anchor_moved_from_a_tree_with_no_window_opens_its_popup(nuiitivet_app: Any, nuiitivet_mount: Any) -> None:
    content = _Content()
    box = _box(content, State(True))
    column = Column([box])
    nuiitivet_mount(column).layout(300, 300)
    assert box.global_visual_rect is not None
    assert not content._mounted
    column.remove_child(box)

    app = nuiitivet_app(Column([box]), size=(300, 300))

    assert app.open_overlays == (content,)


def test_a_popup_in_a_tree_with_no_window_lets_the_host_settle(nuiitivet_mount: Any) -> None:
    host = nuiitivet_mount(Column([_box(_Content(), State(True))]))

    host.layout(300, 300)  # raised while the popup asked again on every pass


class _RebuildsItsAnchor(ComposableWidget):
    """Builds a new anchor at each rebuild, around the same content and State."""

    def __init__(self) -> None:
        super().__init__()
        self.is_open = State(False)
        self.content = _Content()

    def build(self) -> Widget:
        return _box(self.content, self.is_open, transition=MaterialTransitions.dialog())


async def test_a_rebuild_of_the_anchor_keeps_the_popup_open(nuiitivet_app: Any) -> None:
    screen = _RebuildsItsAnchor()
    app = nuiitivet_app(Column([screen]), size=(300, 300))
    await _opened(app, screen.is_open)

    screen.rebuild()
    app.settle()
    layer = app.window.overlay._layer_stack.layers[-1]
    await app.wait_for(lambda: layer.transition_progress_obs.value == 1.0, timeout=10.0)

    assert screen.is_open.value is True
    assert app.open_overlays == (screen.content,)
    assert screen.content._mounted


def test_a_popup_open_across_a_hot_reload_opens_again(nuiitivet_app: Any) -> None:
    """The reload unmounts the anchor before the overlay, so ``is_open`` stays True for the new anchor."""
    is_open = State(True)
    app = nuiitivet_app(lambda: Column([_box(_Content(), is_open)]), size=(300, 300))
    before = app.open_overlays

    app.window._commit_content_root(app.window._rebuild_content_root())
    app.settle()

    assert is_open.value is True
    assert len(app.open_overlays) == 1
    assert app.open_overlays != before


async def test_a_right_click_point_places_a_menu_opened_again(nuiitivet_app: Any) -> None:
    """A menu dismissed with Escape opens at the next right-click, with no frame in between."""
    is_open = State(False)
    menu = _Content()
    app = nuiitivet_app(Column([_anchor().modifier(context_menu(menu, is_open=is_open))]), size=(300, 300))
    app.click(x=10, y=10, button=BUTTON_RIGHT)
    assert menu.global_layout_rect == (10, 10, 80, 40)
    await _escape(app)

    app.click(x=40, y=30, button=BUTTON_RIGHT)

    assert is_open.value is True
    assert menu.global_layout_rect == (40, 30, 80, 40)
