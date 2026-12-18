"""Tests for SearchBar, DockedSearchBar and their styles.

The assertions here pin the settled API decisions: ``width`` names the
box rather than the bar, the outer margin animates on focus, neither widget
carries an elevation, and the docked container clamps to the MD3 height range.
"""

from __future__ import annotations

import dataclasses
from typing import Any

from nuiitivet.layout.column import Column
from nuiitivet.material.buttons import Button
from nuiitivet.material.interactive_widget import InteractiveWidget
from nuiitivet.material.search import (
    DockedSearchBar,
    SearchBar,
    _DockedContainer,
    _SearchBarCore,
    _SearchPane,
    _Suggestion,
)
from nuiitivet.material.styles.search_bar_style import DockedSearchBarStyle, SearchBarStyle
from nuiitivet.observable import State
from nuiitivet.widgets.interaction import FocusNode, FocusSource
from nuiitivet.widgets.semantics import SemanticsRole
from nuiitivet.widgets.box import Box
import pytest

# The assertions below are the MD3 baseline geometry.
pytestmark = pytest.mark.usefixtures("mobile_form_factor")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class _FakeApp:
    def invalidate(self) -> None:
        pass

    def request_focus(self, node, source=None) -> None:
        pass


def _mount(widget):
    widget.mount(_FakeApp())
    return widget


def _pane_of(widget) -> _SearchPane:
    """Return the mounted pane a SearchBar / DockedSearchBar built."""
    built = widget.build()
    _mount(built)
    return built


def _settle(pane: _SearchPane) -> None:
    """Snap the margin animation to its target, without running a clock."""
    pane._margin._value.value = pane._margin.target


def _announce_focus(docked: DockedSearchBar, focused: bool, source: FocusSource = FocusSource.KEYBOARD) -> None:
    """Deliver a focus announcement the way the editable's FocusNode does.

    Announcements are the trigger, not ``core.focused`` transitions: a pointer
    press on the already-focused bar re-announces ``focused=True``, which a
    transition-based trigger would deduplicate away.
    """
    docked._core._editable._handle_focus_change(focused, source)


# ===========================================================================
# Styles
# ===========================================================================


class TestSearchBarStyle:
    def test_no_elevation_field(self):
        """Elevation belongs to the Divided variant, which is not implemented."""
        names = {f.name for f in dataclasses.fields(SearchBarStyle)}
        assert not [n for n in names if "elevation" in n or "shadow" in n or "tint" in n]

    def test_margin_endpoints_match_md3(self):
        style = SearchBarStyle()
        assert style.margin == 24.0
        assert style.focused_margin == 12.0

    def test_container_geometry(self):
        style = SearchBarStyle()
        assert style.container_height == 56.0
        assert (style.min_width, style.max_width) == (360.0, 720.0)


class TestDockedSearchBarStyle:
    def test_no_elevation_or_divider(self):
        names = {f.name for f in dataclasses.fields(DockedSearchBarStyle)}
        assert not [n for n in names if "elevation" in n or "divider" in n or "tint" in n]

    def test_gap_and_height_range(self):
        style = DockedSearchBarStyle()
        assert style.gap == 2.0
        assert style.min_height == 240.0
        assert style.max_height_ratio == 2.0 / 3.0


# ===========================================================================
# The bar itself
# ===========================================================================


class TestSearchBarCore:
    def test_fully_rounded(self):
        core = _SearchBarCore()
        assert core.corner_radii_pixels(400, 56) == (28.0, 28.0, 28.0, 28.0)

    def test_text_starts_after_the_icon_target(self):
        """4dp outer space + 48dp target + 4dp gap puts the glyph edge at 16dp."""
        core = _SearchBarCore(leading_icon="search")
        left, _ = core._slot_bounds(400)
        assert left == 4.0 + 48.0 + 4.0

    def test_no_actions_uses_the_16dp_space(self):
        core = _SearchBarCore(leading_icon=None, trailing_icon=None)
        left, right = core._slot_bounds(400)
        assert left == 16.0
        assert right == 400 - 16.0

    def test_focus_is_published(self):
        core = _mount(_SearchBarCore())
        assert core.focused.value is False
        core._handle_editable_focus_change(True, None)
        assert core.focused.value is True

    def test_on_tap_without_icon_is_rejected(self):
        try:
            _SearchBarCore(on_tap_trailing_icon=lambda: None)
        except ValueError as exc:
            assert "trailing_icon" in str(exc)
        else:
            raise AssertionError("expected ValueError")


# ===========================================================================
# The pane: width names the box
# ===========================================================================


class TestSearchPane:
    def _pane(self, **style_changes) -> _SearchPane:
        style = SearchBarStyle().copy_with(**style_changes) if style_changes else SearchBarStyle()
        core = _SearchBarCore(style=style)
        return _SearchPane(core, core=core)

    def test_bar_is_the_box_minus_both_margins(self):
        pane = self._pane()
        x, _, w, _ = pane._bar_rect(600, 56)
        assert w == 600 - 2 * 24
        assert x == 24

    def test_bar_is_capped_at_max_width_and_centred(self):
        pane = self._pane()
        x, _, w, _ = pane._bar_rect(1200, 56)
        assert w == 720
        assert x == (1200 - 720) // 2

    def test_narrow_box_wins_over_the_360dp_minimum(self):
        """A sub-spec bar beats overflowing the box a resizable window gave us."""
        pane = self._pane()
        x, _, w, _ = pane._bar_rect(300, 56)
        assert w == 300 - 2 * 24
        assert x + w <= 300

    def test_focus_retargets_the_margin(self):
        pane = self._pane()
        _mount(pane)
        assert pane._margin.target == 24.0

        pane._on_focus_changed(True)
        assert pane._margin.target == 12.0
        _settle(pane)
        _, _, focused_w, _ = pane._bar_rect(600, 56)

        pane._on_focus_changed(False)
        assert pane._margin.target == 24.0
        _settle(pane)
        _, _, blurred_w, _ = pane._bar_rect(600, 56)

        # The bar grows by 12dp on each side while focused; the box does not move.
        assert focused_w - blurred_w == 24

    def test_preferred_size_is_the_box(self):
        pane = self._pane()
        assert pane.preferred_size(800, 600) == (800, 56)


# ===========================================================================
# The docked container
# ===========================================================================


class TestDockedContainer:
    def _container(self, bar_rect, content_height=100, viewport=900) -> _DockedContainer:
        content = Box(width=200, height=content_height)
        return _DockedContainer(
            content,
            style=DockedSearchBarStyle(),
            bar_rect=lambda: bar_rect,
            viewport_height=lambda: viewport,
        )

    def test_width_matches_the_bar(self):
        node = self._container((24, 0, 500, 56))
        w, _ = node.preferred_size()
        assert w == 500

    def test_short_content_is_raised_to_the_240dp_minimum(self):
        node = self._container((24, 0, 500, 56), content_height=50)
        _, h = node.preferred_size()
        assert h == 240

    def test_height_is_capped_at_two_thirds_of_the_window(self):
        node = self._container((24, 0, 500, 56), content_height=5000)
        _, h = node.preferred_size()
        assert h == int(900 * (2.0 / 3.0))

    def test_the_minimum_is_a_floor_that_beats_the_two_thirds_cap(self):
        """In a window short enough for the two to disagree, the floor wins."""
        node = self._container((24, 0, 500, 56), content_height=5000, viewport=300)
        _, h = node.preferred_size()
        assert int(300 * (2.0 / 3.0)) < 240  # the two really do disagree here
        assert h == 240

    def test_the_container_overflows_rather_than_shrinking_below_the_minimum(self):
        """A bar low in a short window: the container runs off the bottom.

        Deliberate. A search bar does not belong where its container cannot
        open, so the minimum is honoured and the overflow is left visible
        rather than shrinking the container into a useless sliver. It stays
        harmless because the panel is never slid upwards — see
        ``TestDockedContainerNeverCoversTheBar``.
        """
        node = self._container((24, 180, 416, 56), content_height=5000, viewport=360)
        _, h = node.preferred_size()  # measured unbounded, exactly as the overlay does
        assert h == 240
        assert 180 + 56 + 2 + h > 360  # runs past the bottom edge, by design

    def test_viewport_falls_back_to_max_height_when_unresolved(self):
        content = Box(width=200, height=5000)
        node = _DockedContainer(
            content,
            style=DockedSearchBarStyle(),
            bar_rect=lambda: None,
            viewport_height=lambda: None,
        )
        _, h = node.preferred_size(1000, 900)
        assert h == int(900 * (2.0 / 3.0))


# ===========================================================================
# Public widgets
# ===========================================================================


class TestSearchBar:
    def test_value_state_is_written_back(self):
        query: State[str] = State("")
        bar = SearchBar(query)
        _mount(bar)
        bar._core._editable.value = "kiwi"
        assert query.value == "kiwi"

    def test_state_value_is_displayed(self):
        query: State[str] = State("apricot")
        bar = SearchBar(query)
        _mount(bar)
        assert bar.value == "apricot"

    def test_build_returns_a_pane_wrapping_the_same_core(self):
        bar = SearchBar()
        _mount(bar)
        pane = _pane_of(bar)
        assert isinstance(pane, _SearchPane)
        assert pane._core is bar._core

    def test_core_survives_a_rebuild(self):
        """Focus and cursor position depend on the core outliving recomposition."""
        bar = SearchBar()
        _mount(bar)
        assert bar.build()._core is bar.build()._core

    def test_on_user_edit_reports_typing_and_not_a_write_by_the_app(self):
        query: State[str] = State("")
        edits: list[str] = []
        bar = _mount(SearchBar(query, on_user_edit=edits.append))
        try:
            bar._core._editable._handle_text("k")
            query.value = "kiwi"
        finally:
            bar.unmount()

        assert edits == ["k"]


class TestDockedSearchBar:
    def _docked(self) -> DockedSearchBar:
        return DockedSearchBar(content=Box(width=200, height=100))

    def test_opens_on_focus_even_with_an_empty_query(self):
        docked = _mount(self._docked())
        try:
            assert docked.is_open.value is False

            _announce_focus(docked, True)
            assert docked.is_open.value is True
        finally:
            docked.unmount()

    def test_closes_on_blur(self):
        docked = _mount(self._docked())
        try:
            _announce_focus(docked, True)
            _announce_focus(docked, False)
            assert docked.is_open.value is False
        finally:
            docked.unmount()

    def test_an_app_supplied_is_open_is_the_one_that_is_driven(self):
        panel: State[bool] = State(False)
        docked = _mount(DockedSearchBar(content=Box(width=200, height=100), is_open=panel))
        try:
            assert docked.is_open is panel
            _announce_focus(docked, True)
            assert panel.value is True
        finally:
            docked.unmount()

    def test_typing_reopens_a_container_the_app_closed(self):
        """The gap that made "Enter closes it, results on the page" unusable.

        Focus never changes across the close, so without a user-edit trigger
        the container could never come back.
        """
        docked = _mount(self._docked())
        try:
            _announce_focus(docked, True)
            docked.is_open.value = False  # the app closes it

            docked._core._editable._handle_text("a")
            assert docked.is_open.value is True
        finally:
            docked.unmount()

    def test_a_write_by_the_app_does_not_reopen_it(self):
        """Filling the bar in after a pick must not bring the container back."""
        docked = _mount(self._docked())
        try:
            _announce_focus(docked, True)
            docked.is_open.value = False

            docked._core.value = "apricot"
            assert docked.is_open.value is False
            assert docked.value == "apricot"
        finally:
            docked.unmount()

    def test_on_user_edit_reports_typing_and_the_container_still_reopens(self):
        query: State[str] = State("")
        edits: list[str] = []
        docked = _mount(DockedSearchBar(query, content=Box(width=200, height=100), on_user_edit=edits.append))
        try:
            _announce_focus(docked, True)
            docked.is_open.value = False

            docked._core._editable._handle_text("k")
            assert docked.is_open.value is True

            query.value = "kiwi"
        finally:
            docked.unmount()

        assert edits == ["k"]

    def test_a_write_through_the_bound_state_does_not_reopen_it(self):
        query: State[str] = State("")
        docked = _mount(DockedSearchBar(query, content=Box(width=200, height=100)))
        try:
            _announce_focus(docked, True)
            docked.is_open.value = False

            query.value = "apricot"
            assert docked.is_open.value is False
            assert docked.value == "apricot"
        finally:
            docked.unmount()

    def test_enter_closes_the_container_and_still_reports_the_query(self):
        seen: list[str] = []
        docked = _mount(DockedSearchBar(content=Box(width=200, height=100), on_submit=seen.append))
        try:
            _announce_focus(docked, True)
            for ch in "kiwi":
                docked._core._editable._handle_text(ch)
            docked._core._editable._handle_key("enter", 0)

            assert seen == ["kiwi"]
            assert docked.is_open.value is False
        finally:
            docked.unmount()

    def test_close_on_enter_false_keeps_the_container_up(self):
        seen: list[str] = []
        docked = _mount(
            DockedSearchBar(
                content=Box(width=200, height=100),
                on_submit=seen.append,
                close_on_enter=False,
            )
        )
        try:
            _announce_focus(docked, True)
            docked._core._editable._handle_text("k")
            docked._core._editable._handle_key("enter", 0)

            assert seen == ["k"]
            assert docked.is_open.value is True
        finally:
            docked.unmount()

    def test_enter_closes_the_container_even_without_an_on_submit(self):
        docked = _mount(self._docked())
        try:
            _announce_focus(docked, True)
            docked._core._editable._handle_key("enter", 0)
            assert docked.is_open.value is False
        finally:
            docked.unmount()

    def test_a_repeat_enter_on_an_unchanged_query_searches_and_closes_again(self):
        """Searching, reopening the container and pressing Enter again."""
        seen: list[str] = []
        docked = _mount(DockedSearchBar(content=Box(width=200, height=100), on_submit=seen.append))
        try:
            _announce_focus(docked, True)
            docked._core._editable._handle_text("k")
            docked._core._editable._handle_key("enter", 0)
            assert seen == ["k"]

            docked.is_open.value = True  # the user comes back to the bar
            docked._core._editable._handle_key("enter", 0)

            assert seen == ["k", "k"]  # the query is run again, as asked
            assert docked.is_open.value is False

        finally:
            docked.unmount()

    def test_focus_loss_does_not_search(self):
        """Clicking away must not run the query the user never submitted."""
        seen: list[str] = []
        docked = _mount(DockedSearchBar(content=Box(width=200, height=100), on_submit=seen.append))
        try:
            _announce_focus(docked, True)
            docked._core._editable._handle_text("k")
            docked._core._editable._handle_focus_change(False, FocusSource.POINTER)

            assert seen == []
        finally:
            docked.unmount()

    def test_a_tap_on_the_focused_bar_reopens_a_closed_container(self):
        """The pointer half of the reopen gap.

        Enter closed the container and focus never left the bar, so the tap's
        only trace is a re-announced ``focused=True`` — focus itself cannot
        change. That announcement must reopen the container.
        """
        docked = _mount(self._docked())
        try:
            _announce_focus(docked, True)
            docked._core._editable._handle_key("enter", 0)
            assert docked.is_open.value is False

            _announce_focus(docked, True, FocusSource.POINTER)
            assert docked.is_open.value is True
        finally:
            docked.unmount()

    def test_the_application_still_sees_focus_changes(self):
        """The container trigger wraps, not replaces, the app's callback."""
        seen: list[tuple[bool, FocusSource]] = []
        docked = _mount(
            DockedSearchBar(
                content=Box(width=200, height=100),
                on_focus_change=lambda f, s: seen.append((f, s)),
            )
        )
        try:
            _announce_focus(docked, True, FocusSource.POINTER)
            assert seen == [(True, FocusSource.POINTER)]
            assert docked.is_open.value is True
        finally:
            docked.unmount()

    def test_the_anchor_bar_is_not_an_outside_tap(self):
        """A click into the open bar moves the caret; it must not dismiss."""
        docked = self._docked()
        popup_box = docked.build()._child
        assert popup_box._anchor_passthrough is True

    def test_enter_is_left_alone_when_it_would_do_nothing(self):
        """No submit handler and no close: the key stays free for a shortcut."""
        docked = DockedSearchBar(content=Box(width=200, height=100), close_on_enter=False)
        assert docked._core._editable._on_submit is None
        assert docked._core._editable._handle_key("enter", 0) is False

    def test_popup_is_anchored_to_the_bar_not_the_pane(self):
        """The popup follows its anchor, so anchoring to the bar tracks the margin."""
        docked = self._docked()
        pane = docked.build()
        # The pane's child is the popup wrapper, and PopupBox is coextensive
        # with the widget it wraps -- the bar, not the pane. That is what makes
        # a constant 2dp offset track the margin animation.
        assert pane._child is not docked._core
        assert pane._child._child is docked._core


class TestDockedContainerNeverCoversTheBar:
    """The bar stays visible; the container yields.

    ``popup`` only ever shifts content along the cross axis, so nothing can
    slide the container up over the bar. ``flip=False`` then keeps it below the
    bar rather than opening upwards, which is the settled behaviour: it
    overflows the window instead.
    """

    def test_the_panel_does_not_flip_above_the_bar(self):
        docked = DockedSearchBar(content=Box(width=200, height=100))
        popup_box = docked.build()._child
        assert popup_box._flip is False
        assert popup_box._shift is True

    def test_overflow_is_safe_because_the_panel_is_never_slid_upwards(self):
        """With no room left, the container keeps its size and overflows."""
        content = Box(width=200, height=5000)
        node = _DockedContainer(
            content,
            style=DockedSearchBarStyle(),
            bar_rect=lambda: (24, 300, 416, 56),
            viewport_height=lambda: 360,  # bar bottom is 356, 4px short of the edge
        )
        _, h = node.preferred_size()
        assert h == 240

        docked = DockedSearchBar(content=Box(width=200, height=100))
        assert docked.build()._child._flip is False


class TestBarRectRounding:
    """Sub-pixel motion must not become a whole-pixel twitch.

    The settling spring overshoots its target by ~5e-6 px. Truncating the
    resulting edge turns that into a 1px jump on exactly one frame, which is
    visible as a flick at the end of the animation. `button_group.py` already
    rounds boundaries rather than sizes for the same reason.
    """

    def _pane(self) -> _SearchPane:
        core = _SearchBarCore()
        return _SearchPane(core, core=core)

    def test_a_hair_of_overshoot_does_not_move_the_bar(self):
        pane = self._pane()
        pane._margin._value.value = 12.0
        settled = pane._bar_rect(440, 56)

        pane._margin._value.value = 11.999995  # the spring's real overshoot
        assert pane._bar_rect(440, 56) == settled

    def test_edges_stay_symmetric_at_fractional_margins(self):
        """Rounding x and w apart lets the two disagree; rounding edges cannot."""
        pane = self._pane()
        for margin in (12.4, 12.5, 12.6, 17.5, 23.5):
            pane._margin._value.value = margin
            x, _, w, _ = pane._bar_rect(440, 56)
            assert x == 440 - (x + w), f"asymmetric at margin={margin}: x={x} w={w}"


# ===========================================================================
# Suggestions: the focus stays in the bar, in a running app
# ===========================================================================


class _Suggestions:
    """A DockedSearchBar with suggestions, between two buttons."""

    def __init__(self, nuiitivet_app: Any, **kwargs: Any) -> None:
        self.picks: list[str] = []
        self.submits: list[str] = []
        self.query: State[str] = State("")
        self.is_open: State[bool] = State(False)
        self.bar = DockedSearchBar(
            self.query,
            suggestions=["apple", "banana", "cherry"],
            on_select=self.picks.append,
            on_submit=self.submits.append,
            is_open=self.is_open,
            key="docked",
            **kwargs,
        )
        self.app = nuiitivet_app(
            Column([Button("before", key="before"), self.bar, Button("after", key="after")]), size=(480, 600)
        )

    def focused_owner(self) -> Any:
        node = self.app.window._focused_node
        return node.owner if node is not None else None

    def bar_focused(self) -> bool:
        return self.focused_owner() is self.bar._core._editable

    def row(self, index: int) -> _Suggestion:
        assert self.bar._suggestions is not None
        row = self.bar._suggestions.row(index)
        assert row is not None
        return row

    async def open_from_the_bar(self) -> None:
        self.app.click(key="docked")
        await self.app.idle()
        assert self.is_open.value
        assert self.bar_focused()


async def test_down_marks_the_first_suggestion_active_while_the_bar_keeps_the_focus(nuiitivet_app) -> None:
    case = _Suggestions(nuiitivet_app)
    await case.open_from_the_bar()

    case.app.key("down")
    await case.app.idle()

    assert case.bar._active.value == 0
    assert case.bar_focused()
    assert case.is_open.value

    case.app.key("down")
    await case.app.idle()
    assert case.bar._active.value == 1


async def test_down_and_up_move_through_the_suggestions_and_back_to_none(nuiitivet_app) -> None:
    case = _Suggestions(nuiitivet_app)
    await case.open_from_the_bar()

    seen = []
    for _ in range(4):
        case.app.key("down")
        seen.append(case.bar._active.value)
    assert seen == [0, 1, 2, None]

    case.app.key("up")
    assert case.bar._active.value == 2


async def test_down_opens_a_closed_container_with_no_suggestion_active(nuiitivet_app) -> None:
    case = _Suggestions(nuiitivet_app)
    await case.open_from_the_bar()
    case.is_open.value = False
    await case.app.idle()

    case.app.key("down")
    await case.app.idle()

    assert case.is_open.value
    assert case.bar._active.value is None
    assert case.bar_focused()


async def test_typing_after_down_reaches_the_bar_and_leaves_no_suggestion_active(nuiitivet_app) -> None:
    case = _Suggestions(nuiitivet_app)
    await case.open_from_the_bar()
    case.app.key("down")

    case.app.type("ch")
    await case.app.idle()

    assert case.bar.value == "ch"
    assert case.query.value == "ch"
    assert case.bar._active.value is None
    assert case.bar_focused()


async def test_enter_picks_the_active_suggestion(nuiitivet_app) -> None:
    case = _Suggestions(nuiitivet_app)
    await case.open_from_the_bar()
    case.app.key("down")
    case.app.key("down")

    case.app.key("enter")
    await case.app.idle()

    assert case.picks == ["banana"]
    assert case.submits == []
    assert not case.is_open.value
    assert case.bar_focused()


async def test_enter_with_no_suggestion_active_submits_the_query(nuiitivet_app) -> None:
    case = _Suggestions(nuiitivet_app)
    await case.open_from_the_bar()
    case.app.type("kiwi")

    case.app.key("enter")
    await case.app.idle()

    assert case.submits == ["kiwi"]
    assert case.picks == []
    assert not case.is_open.value


async def test_escape_clears_the_active_suggestion_then_closes(nuiitivet_app) -> None:
    case = _Suggestions(nuiitivet_app)
    await case.open_from_the_bar()
    case.app.key("down")

    case.app.key("escape")
    await case.app.idle()
    assert case.bar._active.value is None
    assert case.is_open.value

    case.app.key("escape")
    await case.app.wait_for(lambda: not case.is_open.value)
    assert case.bar_focused()


async def test_a_click_on_a_suggestion_picks_it_and_the_bar_keeps_the_focus(nuiitivet_app) -> None:
    case = _Suggestions(nuiitivet_app)
    await case.open_from_the_bar()
    case.app.type("an")
    await case.app.idle()

    rect = case.row(1).global_visual_rect
    assert rect is not None
    x, y, w, h = rect
    case.app.click(x=x + w / 2, y=y + h / 2)
    await case.app.idle()

    assert case.picks == ["banana"]
    assert not case.is_open.value
    assert case.bar_focused()


class _FillsTheQuery:
    """A DockedSearchBar whose app writes the pick into the query, in on_select or after it."""

    def __init__(self, nuiitivet_app: Any, *, in_on_select: bool) -> None:
        self.query: State[str] = State("")
        self.picks: list[str] = []
        self.in_on_select = in_on_select
        self.bar = DockedSearchBar(
            self.query, suggestions=["apple", "apricot"], on_select=self._on_select, key="docked"
        )
        self.app = nuiitivet_app(Column([self.bar]), size=(480, 600))

    def _on_select(self, text: str) -> None:
        self.picks.append(text)
        if self.in_on_select:
            self.query.value = text

    def fill(self) -> None:
        """Write the pick the way the app does, if on_select has not written it."""
        if not self.in_on_select:
            self.query.value = self.picks[-1]

    def caret(self) -> tuple[int, int]:
        selection = self.bar._core._editable._state_internal.value.selection
        return (selection.start, selection.end)

    async def type_app(self) -> None:
        self.app.click(key="docked")
        await self.app.idle()
        self.app.type("app")
        await self.app.idle()
        assert self.caret() == (3, 3)


@pytest.mark.parametrize("in_on_select", [True, False], ids=["in_on_select", "after_on_select"])
async def test_enter_on_a_suggestion_puts_the_caret_after_the_written_query(nuiitivet_app, in_on_select) -> None:
    case = _FillsTheQuery(nuiitivet_app, in_on_select=in_on_select)
    await case.type_app()

    case.app.key("down")
    case.app.key("enter")
    case.fill()
    await case.app.idle()

    assert case.picks == ["apple"]
    assert case.bar.value == "apple"
    assert case.caret() == (5, 5)


@pytest.mark.parametrize("in_on_select", [True, False], ids=["in_on_select", "after_on_select"])
async def test_a_click_on_a_suggestion_puts_the_caret_after_the_written_query(nuiitivet_app, in_on_select) -> None:
    case = _FillsTheQuery(nuiitivet_app, in_on_select=in_on_select)
    await case.type_app()

    assert case.bar._suggestions is not None
    row = case.bar._suggestions.row(0)
    assert row is not None and row.global_visual_rect is not None
    x, y, w, h = row.global_visual_rect
    case.app.click(x=x + w / 2, y=y + h / 2)
    case.fill()
    await case.app.idle()

    assert case.picks == ["apple"]
    assert case.bar.value == "apple"
    assert case.caret() == (5, 5)


async def test_a_caret_move_after_a_pick_keeps_the_caret_where_the_user_put_it(nuiitivet_app) -> None:
    case = _FillsTheQuery(nuiitivet_app, in_on_select=False)
    await case.type_app()
    case.app.key("down")
    case.app.key("enter")

    case.app.key("left")
    case.fill()
    await case.app.idle()

    assert case.bar.value == "apple"
    assert case.caret() == (2, 2)


async def test_a_press_on_the_container_surface_leaves_the_focus_in_the_bar(nuiitivet_app) -> None:
    case = _Suggestions(nuiitivet_app)
    await case.open_from_the_bar()

    # Below the last suggestion: the container's surface, off every row.
    rect = case.bar._container.global_visual_rect
    assert rect is not None
    x, y, w, h = rect
    case.app.click(x=x + w / 2, y=y + h - 4)
    await case.app.idle()

    assert case.picks == []
    assert case.is_open.value
    assert case.bar_focused()


class _WithIconButtons:
    """A DockedSearchBar whose leading and trailing icons are buttons, the trailing one clearing the query."""

    def __init__(self, nuiitivet_app: Any) -> None:
        self.query: State[str] = State("")
        self.taps: list[str] = []
        self.bar = DockedSearchBar(
            self.query,
            suggestions=["apple", "banana"],
            leading_icon="menu",
            on_tap_leading_icon=lambda: self.taps.append("leading"),
            trailing_icon="close",
            on_tap_trailing_icon=self._clear,
            key="docked",
        )
        self.app = nuiitivet_app(
            Column(
                [
                    Button("before", on_click=lambda: None, key="before"),
                    self.bar,
                    Button("after", on_click=lambda: None, key="after"),
                ]
            ),
            size=(480, 600),
        )

    def _clear(self) -> None:
        self.taps.append("trailing")
        self.query.value = ""

    def focused_owner(self) -> Any:
        node = self.app.window._focused_node
        return node.owner if node is not None else None

    def click_icon(self, icon: Any) -> None:
        rect = icon.global_visual_rect
        assert rect is not None
        x, y, w, h = rect
        self.app.click(x=x + w / 2, y=y + h / 2)


@pytest.mark.parametrize("slot", ["leading", "trailing"])
async def test_a_click_on_an_icon_button_leaves_the_focus_in_the_bar(nuiitivet_app, slot) -> None:
    case = _WithIconButtons(nuiitivet_app)
    case.app.click(key="docked")
    case.app.type("an")
    await case.app.idle()
    assert case.bar.is_open.value

    case.click_icon(getattr(case.bar._core, f"{slot}_icon"))
    await case.app.idle()

    assert case.taps == [slot]
    assert case.focused_owner() is case.bar._core._editable
    assert case.bar.is_open.value
    case.app.type("b")
    await case.app.idle()
    assert case.query.value == ("b" if slot == "trailing" else "anb")


async def test_a_click_on_an_icon_button_of_an_unfocused_bar_focuses_its_text_without_a_ring(nuiitivet_app) -> None:
    case = _WithIconButtons(nuiitivet_app)
    case.app.click(key="before")
    await case.app.idle()
    before = case.focused_owner()
    assert before is not None and before.key == "before"

    case.click_icon(case.bar._core.trailing_icon)
    await case.app.idle()

    assert case.taps == ["trailing"]
    assert case.focused_owner() is case.bar._core._editable
    assert not case.bar._core.should_show_focus_ring
    assert case.bar.is_open.value
    case.app.type("b")
    await case.app.idle()
    assert case.query.value == "b"


async def test_a_click_reaches_the_part_of_the_bar_drawn_under_it(nuiitivet_app) -> None:
    """The pane hands its child the point in the child's own space, so the margin does not shift the hit."""
    case = _WithIconButtons(nuiitivet_app)
    icon = case.bar._core.trailing_icon
    assert icon is not None
    rect = icon.global_visual_rect
    assert rect is not None
    x, y, w, h = rect

    case.app.click(x=x + w - 4, y=y + h / 2)
    await case.app.idle()

    assert case.taps == ["trailing"]


async def test_a_click_on_an_icon_button_tab_focused_hides_its_ring(nuiitivet_app) -> None:
    case = _WithIconButtons(nuiitivet_app)
    case.app.click(key="before")
    case.app.key("tab")
    await case.app.idle()
    icon = case.bar._core.leading_icon
    assert isinstance(icon, InteractiveWidget)
    assert case.focused_owner() is icon
    assert icon.should_show_focus_ring

    case.click_icon(icon)
    await case.app.idle()

    assert case.focused_owner() is icon
    assert not icon.should_show_focus_ring


async def test_tab_still_reaches_the_icon_buttons(nuiitivet_app) -> None:
    case = _WithIconButtons(nuiitivet_app)
    case.app.click(key="before")
    await case.app.idle()

    reached = []
    for _ in range(4):
        case.app.key("tab")
        reached.append(case.focused_owner())
    assert case.bar._core.leading_icon in reached
    assert case.bar._core.trailing_icon in reached


async def test_the_container_follows_the_bar_through_its_focus_margin_animation(nuiitivet_app) -> None:
    case = _Suggestions(nuiitivet_app)
    core = case.bar._core
    pane = core.parent.parent if core.parent is not None else None
    assert isinstance(pane, _SearchPane)
    before = core.global_visual_rect

    case.app.click(key="docked")
    await case.app.wait_for(lambda: pane._margin.value == pane._margin.target)
    await case.app.idle()

    bar = core.global_visual_rect
    container = case.bar._container.global_visual_rect
    assert before is not None and bar is not None and container is not None
    assert bar[2] > before[2]
    assert (container[0], container[2]) == (bar[0], bar[2])
    assert container[1] == bar[1] + bar[3] + DockedSearchBarStyle().gap


async def test_the_container_keeps_its_height_cap_when_the_window_is_resized(nuiitivet_app) -> None:
    bar = DockedSearchBar(suggestions=[f"fruit {i}" for i in range(20)], key="docked")
    app = nuiitivet_app(Column([bar]), size=(480, 600))
    app.click(key="docked")
    await app.idle()
    ratio = DockedSearchBarStyle().max_height_ratio
    rect = bar._container.global_layout_rect
    assert rect is not None and rect[3] == int(600 * ratio)

    app.resize(480, 450)
    await app.idle()

    rect = bar._container.global_layout_rect
    assert rect is not None and rect[3] == int(450 * ratio)


async def test_the_active_suggestion_shows_a_state_layer_and_no_focus_ring(nuiitivet_app) -> None:
    case = _Suggestions(nuiitivet_app)
    await case.open_from_the_bar()

    case.app.key("down")
    await case.app.idle()

    active, other = case.row(0), case.row(1)
    assert active._get_active_state_layer_opacity() > 0
    assert other._get_active_state_layer_opacity() == 0
    assert active.get_node(FocusNode) is None
    assert not active.should_show_focus_ring


async def test_tab_leaves_the_bar_and_closes_the_container(nuiitivet_app) -> None:
    case = _Suggestions(nuiitivet_app)
    await case.open_from_the_bar()
    case.app.key("down")

    case.app.key("tab")
    await case.app.idle()

    assert not case.is_open.value
    assert case.focused_owner().key == "after"
    assert case.bar._active.value is None


async def test_the_active_suggestion_is_the_combo_box_active_descendant(nuiitivet_app) -> None:
    case = _Suggestions(nuiitivet_app)
    await case.open_from_the_bar()
    tree = case.app.window.semantics_tree()
    bar = tree.entries[tree.focus].semantics
    assert bar.role is SemanticsRole.COMBO_BOX
    assert bar.expanded is True
    assert bar.active_descendant is None

    case.app.key("down")
    await case.app.idle()

    first, second = case.row(0).semantics_node, case.row(1).semantics_node
    assert first is not None and second is not None
    tree = case.app.window.semantics_tree()
    bar = tree.entries[tree.focus].semantics
    option = tree.entries[first.id].semantics
    assert bar.active_descendant == first.id
    assert option.role is SemanticsRole.LIST_BOX_OPTION
    assert option.label == "apple"
    assert option.selected is True
    assert tree.entries[second.id].semantics.selected is False


async def test_a_state_of_suggestions_rebuilds_the_rows_and_leaves_none_active(nuiitivet_app) -> None:
    suggestions: State[list[str]] = State(["apple", "banana"])
    picks: list[str] = []
    bar = DockedSearchBar(suggestions=suggestions, on_select=picks.append, key="docked")
    app = nuiitivet_app(Column([bar]), size=(480, 600))
    app.click(key="docked")
    await app.idle()
    app.key("down")
    assert bar._active.value == 0

    suggestions.value = ["cherry"]
    await app.idle()

    assert bar._active.value is None
    assert bar._suggestions is not None
    assert [row._index for row in bar._suggestions._rows] == [0]
    app.key("down")
    app.key("enter")
    await app.wait_for(lambda: not bar.is_open.value)
    assert picks == ["cherry"]


async def test_enter_with_nothing_to_do_is_left_for_a_shortcut(nuiitivet_app) -> None:
    from nuiitivet.modifiers.key_shortcut import key_shortcut

    hits: list[int] = []
    picks: list[str] = []
    bar = DockedSearchBar(suggestions=["apple"], on_select=picks.append, close_on_enter=False, key="docked")
    app = nuiitivet_app(
        Column([bar]).modifier(key_shortcut("enter", on_trigger=lambda: hits.append(1))), size=(480, 600)
    )
    app.click(key="docked")
    await app.idle()

    app.key("enter")
    await app.idle()
    assert hits == [1]

    app.key("down")
    app.key("enter")
    await app.idle()
    assert picks == ["apple"]
    assert hits == [1]


class TestDockedSearchBarArguments:
    def test_content_or_suggestions_is_required(self):
        with pytest.raises(ValueError):
            DockedSearchBar()

    def test_content_and_suggestions_are_not_both_taken(self):
        with pytest.raises(ValueError):
            DockedSearchBar(content=Box(width=10, height=10), suggestions=["a"])

    def test_on_select_requires_suggestions(self):
        with pytest.raises(ValueError):
            DockedSearchBar(content=Box(width=10, height=10), on_select=lambda _s: None)
