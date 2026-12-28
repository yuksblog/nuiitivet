"""A widget holds the States it follows: called while mounted, followed again after a remount."""

from __future__ import annotations

import gc
from typing import Any, Callable, List, cast

import pytest

from nuiitivet.animation.animatable import Animatable
from nuiitivet.layout.column import Column
from nuiitivet.layout.row import Row
from nuiitivet.layout.scrollable import VerticalScrollable
from nuiitivet.material.buttons import Button, ExtendedFab, Fab
from nuiitivet.material.selection_controls import Checkbox, RadioButton, Switch
from nuiitivet.material.slider import HorizontalSlider
from nuiitivet.modifiers.transform import TransformBox
from nuiitivet.observable.value import State
from nuiitivet.rendering.shadow import Shadow
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.box import Box


def _remount(widget: Widget) -> None:
    widget.mount(None)
    widget.unmount()
    widget.mount(None)


# -- the State sites ----------------------------------------------------------


_SHADOW = Shadow(color=(0, 0, 0, 255), blur_radius=4.0)


@pytest.mark.parametrize(
    ("name", "first", "second", "read"),
    [
        pytest.param("bgcolor", (255, 0, 0, 255), (0, 0, 255, 255), lambda box: box.bgcolor, id="bgcolor"),
        pytest.param(
            "border_color", (255, 0, 0, 255), (0, 0, 255, 255), lambda box: box.border_color, id="border_color"
        ),
        pytest.param("shadows", None, _SHADOW, lambda box: box.shadows, id="shadows"),
        pytest.param("corner_radius", 2.0, 8.0, lambda box: box.corner_radius, id="corner_radius"),
        pytest.param("border_width", 1.0, 3.0, lambda box: box.border_width, id="border_width"),
        pytest.param("width_sizing", 10, 20, lambda box: box.width_sizing.value, id="width_sizing"),
        pytest.param("height_sizing", 10, 20, lambda box: box.height_sizing.value, id="height_sizing"),
        pytest.param("padding", 1, 5, lambda box: box.padding, id="padding"),
    ],
)
def test_a_box_property_follows_its_state_after_a_remount(
    name: str, first: Any, second: Any, read: Callable[[Box], Any]
) -> None:
    state: State[Any] = State(first)
    box = Box()
    setattr(box, name, state)
    _remount(box)

    state.value = second

    expected = Box()
    setattr(expected, name, second)
    assert read(box) == read(expected)


@pytest.mark.parametrize("layout", [Column, Row])
def test_a_gap_follows_its_state_after_a_remount(layout: type) -> None:
    gap = State(4)
    widget = layout([], gap=gap)
    _remount(widget)

    gap.value = 20

    assert widget.gap == 20


@pytest.mark.parametrize(
    ("make", "first", "second", "read"),
    [
        pytest.param(
            lambda value: TransformBox(Box(), rotation=value), 0.0, 90.0, lambda box: box._rotation, id="rotation"
        ),
        pytest.param(
            lambda value: TransformBox(Box(), scale=value),
            1.0,
            2.0,
            lambda box: (box._scale_x, box._scale_y),
            id="scale",
        ),
        pytest.param(
            lambda value: TransformBox(Box(), translation=value),
            (0.0, 0.0),
            (4.0, 6.0),
            lambda box: (box._translate_x, box._translate_y),
            id="translation",
        ),
        pytest.param(
            lambda value: TransformBox(Box(), translation_fraction=value),
            (0.0, 0.0),
            (0.5, 1.0),
            lambda box: box._offset(100, 100),
            id="translation_fraction",
        ),
        pytest.param(
            lambda value: TransformBox(Box(), opacity=value), 1.0, 0.5, lambda box: box._opacity, id="opacity"
        ),
    ],
)
def test_a_transform_follows_its_state_after_a_remount(
    make: Callable[[Any], TransformBox], first: Any, second: Any, read: Callable[[TransformBox], Any]
) -> None:
    state: State[Any] = State(first)
    box = make(state)
    _remount(box)

    state.value = second

    assert read(box) == read(make(second))


def test_a_value_changed_while_unmounted_is_shown_at_the_mount() -> None:
    color = State((255, 0, 0, 255))
    box = Box()
    box.bgcolor = color
    box.mount(None)
    box.unmount()

    color.value = (0, 0, 255, 255)
    assert box.bgcolor == (255, 0, 0, 255)

    box.mount(None)
    assert box.bgcolor == (0, 0, 255, 255)


def test_an_unmounted_widget_holds_no_subscription_on_its_state() -> None:
    color = State((255, 0, 0, 255))
    box = Box()
    box.bgcolor = color
    assert color._subs == [], "not yet mounted"

    box.mount(None)
    assert len(color._subs) == 1
    box.unmount()

    assert color._subs == []


# -- a property set again -----------------------------------------------------


def test_a_property_given_a_second_state_follows_only_the_second() -> None:
    first = State((255, 0, 0, 255))
    second = State((0, 255, 0, 255))
    box = Box()
    box.bgcolor = first
    box.mount(None)

    box.bgcolor = second
    first.value = (0, 0, 255, 255)

    assert box.bgcolor == (0, 255, 0, 255)
    assert first._subs == []


def test_a_state_given_for_a_property_survives_the_widgets_own_writes() -> None:
    height: State[Any] = State(None)
    scrollable = VerticalScrollable(Box(), height=cast(Any, height))
    scrollable.mount(None)

    height.value = 120

    assert scrollable.height_sizing.kind == "fixed"
    assert scrollable.height_sizing.value == 120


# -- the animation sites ------------------------------------------------------


def _anim_subscribers(anim: Animatable[Any]) -> int:
    return len(anim._value._subs)


@pytest.mark.parametrize(
    ("make", "anims"),
    [
        pytest.param(lambda: Button("Go"), ("_state_layer_anim", "_corner_anim"), id="button"),
        pytest.param(
            lambda: Fab("add"), ("_state_layer_anim", "_press_scale_x_anim", "_press_scale_y_anim"), id="fab"
        ),
        pytest.param(lambda: ExtendedFab("Compose", icon="edit"), ("_morph_anim",), id="extended-fab"),
        pytest.param(Checkbox, ("_state_layer_anim", "_selection_anim"), id="checkbox"),
        pytest.param(
            lambda: RadioButton("a", group=State(None)), ("_state_layer_anim", "_selection_anim"), id="radio-button"
        ),
        pytest.param(Switch, ("_state_layer_anim", "_selection_anim"), id="switch"),
        pytest.param(
            lambda: HorizontalSlider(State(0.5)), ("_state_layer_anim", "_handle_width_anim"), id="slider"
        ),
    ],
)
def test_a_control_follows_its_animations_after_a_remount(make: Callable[[], Widget], anims: tuple) -> None:
    widget = make()
    widget.mount(None)
    widget.unmount()
    assert [_anim_subscribers(getattr(widget, name)) for name in anims] == [0] * len(anims)

    widget.mount(None)

    assert [_anim_subscribers(getattr(widget, name)) for name in anims] == [1] * len(anims)


# -- what the widget holds, and for how long ------------------------------------


class _Recorder(Widget):
    def __init__(self, source: State[int], *, on_mount_too: bool = False) -> None:
        super().__init__()
        self.seen: List[int] = []
        self._source = source
        self._on_mount_too = on_mount_too
        source.subscribe(self._record)

    def on_mount(self) -> None:
        super().on_mount()
        if self._on_mount_too:
            self._source.subscribe(self._record)

    def _record(self, value: int) -> None:
        self.seen.append(value)


def test_a_method_subscribed_in_on_mount_is_not_doubled_by_a_remount() -> None:
    source = State(0)
    widget = _Recorder(source, on_mount_too=True)
    _remount(widget)

    source.value = 1

    assert widget.seen == [1, 1], "one from __init__, one from the latest on_mount"


def test_a_widget_that_was_never_mounted_is_not_called() -> None:
    source = State(0)
    widget = _Recorder(source)

    source.value = 1

    assert widget.seen == []


def test_on_unmount_writing_a_state_does_not_reach_the_widget() -> None:
    source = State(0)

    class _Writer(_Recorder):
        def on_unmount(self) -> None:
            self._source.value = 1
            super().on_unmount()

    widget = _Writer(source)
    widget.mount(None)
    widget.unmount()

    assert widget.seen == []


def test_a_method_subscribed_while_unmounting_waits_for_the_next_mount() -> None:
    source = State(0)

    class _LateSubscriber(_Recorder):
        def on_unmount(self) -> None:
            self._source.subscribe(self._record)
            super().on_unmount()

    widget = _LateSubscriber(source)
    widget.mount(None)
    widget.unmount()

    source.value = 1

    assert widget.seen == []
    assert source._subs == []


def test_observe_with_a_lambda_ends_at_the_unmount() -> None:
    source = State(0)
    seen: List[int] = []
    widget = Box()
    widget._observe(source, lambda value: seen.append(value))
    _remount(widget)

    source.value = 1

    assert seen == [0]


def test_observe_with_a_method_returns_a_handle_that_ends_it() -> None:
    source = State(0)
    widget = _Recorder(State(0))
    handle = widget._observe(source, widget._record)
    widget.mount(None)

    handle.dispose()
    source.value = 1

    assert widget.seen == [0]
    assert source._subs == []


def test_a_method_subscribed_to_a_derived_state_keeps_the_chain() -> None:
    source = State(0)

    class _Filtered(Widget):
        def __init__(self) -> None:
            super().__init__()
            self.seen: List[int] = []
            source.filter(lambda value: value > 0, initial=0).subscribe(self._record)

        def _record(self, value: int) -> None:
            self.seen.append(value)

    widget = _Filtered()
    gc.collect()
    _remount(widget)
    gc.collect()

    source.value = 5

    assert widget.seen == [5]
