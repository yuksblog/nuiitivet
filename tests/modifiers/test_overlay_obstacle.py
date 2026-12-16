"""overlay_obstacle() sets whether a widget is an overlay obstacle, in place."""

from __future__ import annotations

from nuiitivet.material.buttons import Fab
from nuiitivet.modifiers.overlay_obstacle import overlay_obstacle
from nuiitivet.overlay.obstacles import is_overlay_obstacle
from nuiitivet.widgets.box import Box


def test_marks_the_widget_in_place() -> None:
    box = Box()
    assert not is_overlay_obstacle(box)
    assert box.modifier(overlay_obstacle()) is box
    assert is_overlay_obstacle(box)


def test_turns_a_stock_obstacle_off() -> None:
    fab = Fab("add")
    assert fab.modifier(overlay_obstacle(False)) is fab
    assert not is_overlay_obstacle(fab)


def test_the_last_application_wins() -> None:
    box = Box().modifier(overlay_obstacle()).modifier(overlay_obstacle(False))
    assert not is_overlay_obstacle(box)
    box.modifier(overlay_obstacle())
    assert is_overlay_obstacle(box)
