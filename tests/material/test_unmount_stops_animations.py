"""A Material widget that leaves the tree leaves nothing running on the clock.

A running ``Animatable`` stays on the clock's frame ticker until it reaches its
target. A widget unmounted mid-animation snaps each of its animations to the
target in ``on_unmount``, so the ticker's interval is unscheduled with it and a
harness closed right after a change reports nothing due at teardown.
"""

from __future__ import annotations

import datetime
from typing import Any, Callable, Iterator, List, Tuple

import pytest

import nuiitivet.material as nv
from nuiitivet.animation import Animatable
from nuiitivet.material.button_group import _GroupButtonBase
from nuiitivet.material.buttons import MaterialButtonBase
from nuiitivet.material.date_picker import DatePicker
from nuiitivet.material.navigation_rail import NavigationRail
from nuiitivet.material.search import _SearchPane
from nuiitivet.material.selection_controls import Checkbox, RadioButton, Switch
from nuiitivet.material.slider import _SliderBase
from nuiitivet.material.split_button import _SplitLeadingButton, _SplitTrailingButton
from nuiitivet.testing import AppHarness
from nuiitivet.testing.clock import HarnessClock
from nuiitivet.widgeting.widget import Widget


def _intervals(clock: HarnessClock) -> list[str]:
    return [cb.site for cb in clock.pending() if cb.is_interval]


async def test_a_text_field_closed_mid_label_float_leaves_no_ticker() -> None:
    """The issue's reproduction, checked on the clock instead of with a sleep."""
    value = nv.State("")
    style = nv.TextFieldStyle.outlined()
    root = nv.Container(nv.TextField(value, label="Name", key="name", width=200, style=style))
    with AppHarness(root, size=(300, 100)) as app:
        harness_clock = app.clock
        await app.idle()
        value.value = "abc"
        app.settle()
        assert _intervals(harness_clock), "the label float should be running when the harness closes"

    assert _intervals(harness_clock) == []


async def test_a_focused_text_field_removed_leaves_no_ticker() -> None:
    """The focus the field loses on its way out does not start the label back down."""
    field = nv.TextField("", label="Name", key="name", width=200)
    column = nv.Column([field])
    with AppHarness(column, size=(300, 100)) as app:
        await app.idle()
        app.click(key="name")
        app.settle()
        assert field._editable.state.focused
        assert _intervals(app.clock), "the focus animations should be running when the field leaves"

        column.remove_child(field)
        app.settle()

        assert _intervals(app.clock) == []
        assert field._label_progress.value == 0.0


async def test_a_text_field_added_back_animates_its_label_again() -> None:
    """Back at the same size, the field is not laid out again, and a focus still floats the label smoothly."""
    field = nv.TextField("", label="Name", key="name", width=200, style=nv.TextFieldStyle.outlined())
    column = nv.Column([field])
    with AppHarness(column, size=(300, 100)) as app:
        await app.idle()
        column.remove_child(field)
        app.settle()
        column.add_child(field)
        app.settle()

        app.click(key="name")

        assert field._label_progress.target == 1.0
        assert field._label_progress.value < 1.0
        assert _intervals(app.clock)


# --- Every Material widget that owns an Animatable ---------------------------------


def _walk(widget: Widget) -> Iterator[Widget]:
    yield widget
    for child in widget.children_snapshot():
        if isinstance(child, Widget):
            yield from _walk(child)
    built = getattr(widget, "_built", None)
    if isinstance(built, Widget) and built is not widget and built not in widget.children_snapshot():
        yield from _walk(built)


def _animations(owner: Widget) -> List[Animatable[Any]]:
    return [value for value in vars(owner).values() if isinstance(value, Animatable)]


def _nudge(value: Any) -> Any:
    if isinstance(value, tuple):
        return tuple(part + 1 for part in value)
    return value + 1.0


# Each case: the widget, and the class of the part of it that owns the animations.
_CASES: List[Tuple[str, Callable[[], Widget], type]] = [
    ("slider", lambda: nv.HorizontalSlider(0.5, width=200), _SliderBase),
    ("checkbox", lambda: nv.Checkbox(False), Checkbox),
    ("radio button", lambda: nv.RadioButton("a", group=nv.State("a")), RadioButton),
    ("switch", lambda: nv.Switch(False), Switch),
    (
        "navigation rail",
        lambda: NavigationRail([nv.RailItem("home", "Home"), nv.RailItem("search", "Search")], height=300),
        NavigationRail,
    ),
    ("date picker", lambda: DatePicker(nv.State(datetime.date(2026, 12, 20))), DatePicker),
    ("split button leading", lambda: nv.SplitButton("Send"), _SplitLeadingButton),
    ("split button trailing", lambda: nv.SplitButton("Send"), _SplitTrailingButton),
    (
        "button group",
        lambda: nv.StandardButtonGroup([nv.GroupButton("One"), nv.GroupButton("Two")]),
        _GroupButtonBase,
    ),
    ("button", lambda: nv.Button("Save"), MaterialButtonBase),
    ("fab", lambda: nv.Fab("add"), MaterialButtonBase),
    ("extended fab", lambda: nv.ExtendedFab("Compose", icon="edit"), MaterialButtonBase),
    ("fab menu", lambda: nv.FabMenu("add", [nv.FabMenuItem("edit", "Edit")]), MaterialButtonBase),
    ("search bar", lambda: nv.SearchBar(placeholder="Search", width=300), _SearchPane),
]


@pytest.mark.parametrize("make, owner_type", [case[1:] for case in _CASES], ids=[case[0] for case in _CASES])
async def test_a_widget_removed_mid_animation_leaves_no_ticker(make: Callable[[], Widget], owner_type: type) -> None:
    """Each time it leaves: the second removal, after it came back, too."""
    widget = make()
    column = nv.Column([widget])
    with AppHarness(column, size=(600, 600)) as app:
        await app.idle()
        for _visit in range(2):
            owners = [w for w in _walk(widget) if isinstance(w, owner_type)]
            assert owners, f"no {owner_type.__name__} in the tree"
            running = [anim for owner in owners for anim in _animations(owner)]
            assert running, f"{owner_type.__name__} holds no animation"
            for anim in running:
                anim.target = _nudge(anim.value)
            assert _intervals(app.clock), "the animations should be running when the widget leaves"

            column.remove_child(widget)
            app.settle()

            assert _intervals(app.clock) == []
            assert [anim.value for anim in running] == [anim.target for anim in running]
            column.add_child(widget)
            app.settle()
