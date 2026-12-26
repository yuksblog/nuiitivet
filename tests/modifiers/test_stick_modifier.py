"""Tests for stick modifier behavior."""

from __future__ import annotations

import pytest

from nuiitivet.input.cursor import MouseCursor
from nuiitivet.layout.container import Container
from nuiitivet.layout.stack import Stack
from nuiitivet.material.badge import LargeBadge, SmallBadge
from nuiitivet.material.buttons import IconButton
from nuiitivet.modifiers import (
    absorb_pointer,
    background,
    block_pointer,
    clickable,
    cursor,
    hoverable,
    pointer_input,
    stick,
    tooltip,
)
from nuiitivet.widgeting.widget import Widget


class _FixedWidget(Widget):
    def __init__(self, pref_w: int, pref_h: int) -> None:
        super().__init__()
        self._pref_w = int(pref_w)
        self._pref_h = int(pref_h)

    def preferred_size(self, max_width=None, max_height=None):
        return (self._pref_w, self._pref_h)


def test_stick_default_places_badge_on_top_right() -> None:
    target = _FixedWidget(24, 24)
    badge = _FixedWidget(6, 6)

    wrapped = target.modifier(stick(badge))
    wrapped.layout(24, 24)

    assert target.layout_rect == (0, 0, 24, 24)
    assert badge.layout_rect == (21, -3, 6, 6)


def test_stick_with_anchors_and_offset() -> None:
    target = _FixedWidget(40, 20)
    badge = _FixedWidget(10, 8)

    wrapped = target.modifier(
        stick(
            badge,
            target_anchor="center",
            content_anchor="center",
            offset=(3.0, -2.0),
        )
    )
    wrapped.layout(40, 20)

    # Center(20,10) - anchor(5,4) + offset(3,-2) = (18,4)
    assert badge.layout_rect == (18, 4, 10, 8)


def _panel(log: list[str], name: str, size: int) -> Widget:
    return Container(width=size, height=size).modifier(
        background("#dddddd") | clickable(on_click=lambda: log.append(name))
    )


def _click(app, log: list[str], x: float, y: float) -> list[str]:
    log.clear()
    app.click(x=x, y=y)
    return list(log)


def test_a_badge_that_takes_input_is_clicked_where_it_is_painted(nuiitivet_app) -> None:
    log: list[str] = []
    # Painted at (90, -10) to (110, 10) of its base, whose corner is at (0, 0).
    base = _panel(log, "base", 100).modifier(stick(_panel(log, "badge", 20)))
    app = nuiitivet_app(Container(base, width="wt", height="wt"), size=(300, 200))

    assert _click(app, log, 95, 5) == ["badge"]
    assert _click(app, log, 5, 5) == ["base"]


def test_a_badge_leaves_the_other_corner_of_a_transparent_base_open(nuiitivet_app) -> None:
    log: list[str] = []
    behind = Container(width="wt", height="wt").modifier(clickable(on_click=lambda: log.append("behind")))
    base = Container(width=100, height=100).modifier(stick(_panel(log, "badge", 20)))
    app = nuiitivet_app(Stack([behind, base], width="wt", height="wt"), size=(300, 200))

    assert _click(app, log, 5, 5) == ["behind"]
    assert _click(app, log, 95, 5) == ["badge"]


@pytest.mark.parametrize("badge", [SmallBadge(), LargeBadge("12")], ids=["small", "large"])
def test_a_click_on_a_badge_that_only_displays_presses_the_button(nuiitivet_app, badge) -> None:
    log: list[str] = []
    button = IconButton("mail", on_click=lambda: log.append("mail")).modifier(badge.stick_modifier())
    app = nuiitivet_app(Container(button, width="wt", height="wt", padding=40), size=(300, 200))
    x, y, w, h = badge.global_visual_rect

    assert _click(app, log, x + w / 2, y + h / 2) == ["mail"]


@pytest.mark.parametrize(
    "watching",
    [
        lambda: tooltip(_FixedWidget(10, 10)),
        lambda: hoverable(on_hover_change=lambda hovered: None),
        lambda: cursor(MouseCursor.CROSSHAIR),
        lambda: pointer_input(on_enter=lambda event: None, on_leave=lambda event: None),
    ],
    ids=["tooltip", "hoverable", "cursor", "enter-and-leave"],
)
def test_a_badge_that_only_watches_the_pointer_leaves_the_click_to_its_base(nuiitivet_app, watching) -> None:
    log: list[str] = []
    badge = Container(width=20, height=20).modifier(background("#ff0000") | watching())
    base = _panel(log, "base", 100).modifier(stick(badge))
    app = nuiitivet_app(Container(base, width="wt", height="wt"), size=(300, 200))

    assert _click(app, log, 95, 5) == ["base"]


@pytest.mark.parametrize(
    "taking",
    [
        lambda: absorb_pointer(),
        lambda: block_pointer(),
        lambda: pointer_input(on_press=lambda event: None),
    ],
    ids=["absorb", "block", "press"],
)
def test_a_badge_that_takes_or_stops_a_press_keeps_the_click_from_its_base(nuiitivet_app, taking) -> None:
    log: list[str] = []
    badge = Container(width=20, height=20).modifier(background("#ff0000") | taking())
    base = _panel(log, "base", 100).modifier(stick(badge))
    app = nuiitivet_app(Container(base, width="wt", height="wt"), size=(300, 200))

    assert _click(app, log, 95, 5) == []
    assert _click(app, log, 50, 50) == ["base"]


def test_a_disabled_badge_button_keeps_the_click_from_its_base(nuiitivet_app) -> None:
    log: list[str] = []
    badge = IconButton("close", on_click=lambda: log.append("badge"), disabled=True)
    base = _panel(log, "base", 100).modifier(stick(badge, target_anchor="center"))
    app = nuiitivet_app(Container(base, width="wt", height="wt"), size=(300, 200))

    assert _click(app, log, 50, 50) == []
