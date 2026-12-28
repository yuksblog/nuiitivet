"""Each color of a slider's or a selection control's style is drawn in the state it names."""

from dataclasses import dataclass, fields
from typing import Any, Callable, Optional
from unittest.mock import MagicMock

import pytest

from nuiitivet.material.selection_controls import Checkbox, RadioButton, Switch
from nuiitivet.material.slider import (
    HorizontalCenteredSlider,
    HorizontalRangeSlider,
    HorizontalSlider,
    VerticalCenteredSlider,
    VerticalRangeSlider,
    VerticalSlider,
)
from nuiitivet.material.styles.checkbox_style import CheckboxStyle
from nuiitivet.material.styles.radio_button_style import RadioButtonStyle
from nuiitivet.material.styles.slider_style import SliderStyle
from nuiitivet.material.styles.switch_style import SwitchStyle
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.material.theme.material_theme import MaterialThemeFactory
from nuiitivet.material.theme.theme_data import MaterialThemeData
from nuiitivet.observable import State
from nuiitivet.testing import mount
from nuiitivet.theme.resolver import resolve_color_to_rgba
from nuiitivet.theme.theme import Theme

skia = pytest.importorskip("skia", reason="reading the painted colors needs skia-python")

LIGHT = MaterialThemeFactory.light("#6750A4")
DARK = MaterialThemeFactory.dark("#6750A4")
GREEN = (0, 255, 0)


def _paints(widget: Any, size: tuple[int, int]) -> list[tuple[int, int, int, int]]:
    """Return the RGBA of every paint the widget draws with, in order."""
    canvas = MagicMock()
    widget.paint(canvas, 0, 0, *size)
    for name in ("_state_layer_anim", "_handle_width_anim", "_selection_anim"):
        anim = getattr(widget, name, None)
        if anim is not None:
            anim.snap_to(anim.target)
    canvas = MagicMock()
    widget.paint(canvas, 0, 0, *size)
    drawn = []
    for call in canvas.mock_calls:
        for arg in call.args:
            if isinstance(arg, skia.Paint):
                color = arg.getColor()
                drawn.append(((color >> 16) & 255, (color >> 8) & 255, color & 255, color >> 24))
    return drawn


@dataclass(frozen=True)
class _Case:
    """A control in one state, and the colors of its style that the state draws."""

    name: str
    make: Callable[[Any], Any]
    style: type
    colors: frozenset[str]
    flag: Optional[str] = None
    size: tuple[int, int] = (48, 48)

    def draw(self, style: Any, theme: Theme = LIGHT) -> list[tuple[int, int, int, int]]:
        widget = self.make(style)
        with mount(widget, theme=theme) as host:
            host.layout(*self.size)
            if self.flag is not None:
                setattr(widget.state, self.flag, True)
            return _paints(widget, self.size)


def _slider_cases() -> list[_Case]:
    makers: dict[str, tuple[Callable[..., Any], tuple[int, int]]] = {
        "horizontal": (lambda **k: HorizontalSlider(0.5, **k), (220, 60)),
        "vertical": (lambda **k: VerticalSlider(0.5, **k), (60, 220)),
        "horizontal centered": (lambda **k: HorizontalCenteredSlider(0.5, **k), (220, 60)),
        "vertical centered": (lambda **k: VerticalCenteredSlider(0.5, **k), (60, 220)),
        "horizontal range": (lambda **k: HorizontalRangeSlider(0.3, 0.7, **k), (220, 60)),
        "vertical range": (lambda **k: VerticalRangeSlider(0.3, 0.7, **k), (60, 220)),
    }
    enabled = frozenset(
        {
            "active_track_color",
            "inactive_track_color",
            "handle_color",
            "active_stop_indicator_color",
            "inactive_stop_indicator_color",
        }
    )
    disabled = frozenset({"disabled_active_track_color", "disabled_inactive_track_color", "disabled_handle_color"})
    bubble = {"value_indicator_color", "value_indicator_text_color"}
    cases = []
    for name, (make, size) in makers.items():

        def build(style: Any, make: Callable[..., Any] = make, disabled: bool = False) -> Any:
            return make(style=style, stops=9, show_value_indicator=True, disabled=disabled)

        def build_disabled(style: Any, build: Callable[..., Any] = build) -> Any:
            return build(style, disabled=True)

        cases += [
            _Case(name, build, SliderStyle, enabled, None, size),
            _Case(f"{name} hovered", build, SliderStyle, enabled, "hovered", size),
            _Case(f"{name} pressed", build, SliderStyle, enabled, "pressed", size),
            _Case(f"{name} focused", build, SliderStyle, enabled | {"focus_color"}, "focused", size),
            _Case(f"{name} dragged", build, SliderStyle, enabled | bubble, "dragging", size),
            _Case(f"{name} disabled", build_disabled, SliderStyle, disabled, None, size),
        ]
    return cases


def _control_cases() -> list[_Case]:
    def radio(option: str, disabled: bool) -> Callable[[Any], Any]:
        return lambda style: RadioButton(option, group=State("a"), style=style, disabled=disabled)

    def switch(checked: bool, disabled: bool) -> Callable[[Any], Any]:
        return lambda style: Switch(checked, style=style, disabled=disabled)

    def checkbox(checked: Optional[bool], disabled: bool) -> Callable[[Any], Any]:
        return lambda style: Checkbox(
            bool(checked), indeterminate=checked is None, style=style, disabled=disabled
        )

    enabled: list[tuple[str, Callable[[Any], Any], type, set[str]]] = [
        ("radio selected", radio("a", False), RadioButtonStyle, {"selected_stroke", "selected_dot"}),
        ("radio unselected", radio("b", False), RadioButtonStyle, {"unselected_stroke"}),
        ("switch on", switch(True, False), SwitchStyle, {"checked_track", "checked_thumb"}),
        (
            "switch off",
            switch(False, False),
            SwitchStyle,
            {"unchecked_track", "unchecked_track_outline", "unchecked_thumb"},
        ),
        (
            "checkbox checked",
            checkbox(True, False),
            CheckboxStyle,
            {"stroke_color", "checked_background", "checked_foreground"},
        ),
        ("checkbox unchecked", checkbox(False, False), CheckboxStyle, {"stroke_color"}),
        (
            "checkbox indeterminate",
            checkbox(None, False),
            CheckboxStyle,
            {"stroke_color", "checked_background", "checked_foreground"},
        ),
    ]
    disabled: list[tuple[str, Callable[[Any], Any], type, set[str]]] = [
        ("radio selected disabled", radio("a", True), RadioButtonStyle, {"disabled_stroke"}),
        ("radio unselected disabled", radio("b", True), RadioButtonStyle, {"disabled_stroke"}),
        ("switch on disabled", switch(True, True), SwitchStyle, {"disabled_checked_track", "disabled_checked_thumb"}),
        (
            "switch off disabled",
            switch(False, True),
            SwitchStyle,
            {"disabled_unchecked_track", "disabled_unchecked_track_outline", "disabled_unchecked_thumb"},
        ),
        ("checkbox checked disabled", checkbox(True, True), CheckboxStyle, {"disabled_color", "disabled_mark"}),
        ("checkbox unchecked disabled", checkbox(False, True), CheckboxStyle, {"disabled_color"}),
    ]
    cases = [
        _Case(f"{name} {flag or ''}".strip(), make, style, frozenset(colors), flag)
        for name, make, style, colors in enabled
        for flag in (None, "hovered", "pressed", "focused")
    ]
    return cases + [_Case(name, make, style, frozenset(colors)) for name, make, style, colors in disabled]


CASES = _slider_cases() + _control_cases()


def _color_fields(style: type) -> set[str]:
    return {field.name for field in fields(style) if isinstance(field.default, ColorRole)}


@pytest.mark.parametrize("style", [SliderStyle, RadioButtonStyle, SwitchStyle, CheckboxStyle])
def test_every_color_of_the_style_is_covered_below(style: type) -> None:
    assert set().union(*(case.colors for case in CASES if case.style is style)) == _color_fields(style)


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_a_color_is_drawn_in_its_state_and_in_no_other(case: _Case) -> None:
    default = case.draw(case.style())
    assert GREEN not in {rgba[:3] for rgba in default}
    for name in _color_fields(case.style):
        drawn = case.draw(case.style(**{name: "#00FF00"}))
        if name in case.colors:
            assert GREEN in {rgba[:3] for rgba in drawn}, name
            # The alpha the state gives the color stays.
            assert [rgba[3] for rgba in drawn] == [rgba[3] for rgba in default], name
        else:
            assert drawn == default, name


# What each control draws with no style: (role, alpha) of each paint, in order.
DEFAULT_LOOKS: dict[str, list[tuple[ColorRole, float]]] = {
    "radio selected": [(ColorRole.PRIMARY, 1.0), (ColorRole.PRIMARY, 1.0)],
    "radio unselected": [(ColorRole.ON_SURFACE_VARIANT, 1.0)],
    "radio selected disabled": [(ColorRole.ON_SURFACE, 0.38), (ColorRole.ON_SURFACE, 0.38)],
    "radio unselected disabled": [(ColorRole.ON_SURFACE, 0.38)],
    "switch on": [(ColorRole.PRIMARY, 1.0), (ColorRole.ON_PRIMARY, 1.0)],
    "switch off": [(ColorRole.SURFACE_CONTAINER_HIGHEST, 1.0), (ColorRole.OUTLINE, 1.0), (ColorRole.OUTLINE, 1.0)],
    "switch on disabled": [(ColorRole.ON_SURFACE, 0.12), (ColorRole.SURFACE, 1.0)],
    "switch off disabled": [
        (ColorRole.SURFACE_CONTAINER_HIGHEST, 0.12),
        (ColorRole.ON_SURFACE, 0.12),
        (ColorRole.ON_SURFACE, 0.38),
    ],
    # The two tracks, four stops on each, the handle.
    "horizontal": [
        (ColorRole.PRIMARY, 1.0),
        (ColorRole.SECONDARY_CONTAINER, 1.0),
        *[(ColorRole.ON_PRIMARY, 1.0)] * 4,
        *[(ColorRole.ON_SECONDARY_CONTAINER, 1.0)] * 4,
        (ColorRole.PRIMARY, 1.0),
    ],
    "horizontal disabled": [
        (ColorRole.ON_SURFACE, 0.38),
        (ColorRole.ON_SURFACE, 0.12),
        *[(ColorRole.ON_SURFACE, 0.12)] * 8,
        (ColorRole.ON_SURFACE, 0.38),
    ],
}


@pytest.mark.parametrize("theme", [LIGHT, DARK], ids=["light", "dark"])
@pytest.mark.parametrize("name", DEFAULT_LOOKS)
def test_the_default_look(name: str, theme: Theme) -> None:
    case = next(case for case in CASES if case.name == name)
    expected = [resolve_color_to_rgba(paint, theme=theme) for paint in DEFAULT_LOOKS[name]]
    assert case.draw(None, theme) == expected
    assert case.draw(case.style(), theme) == expected


@pytest.mark.parametrize("name", ["horizontal", "radio selected", "switch on", "checkbox checked"])
def test_a_role_follows_a_change_of_the_theme(name: str) -> None:
    case = next(case for case in CASES if case.name == name)
    widget = case.make(case.style(**{color: ColorRole.TERTIARY for color in case.colors}))
    with mount(widget, theme=LIGHT) as host:
        host.layout(*case.size)
        for theme in (LIGHT, DARK):
            host.push_theme(theme)
            data = theme.extension(MaterialThemeData)
            assert data is not None
            tertiary = resolve_color_to_rgba(data.roles[ColorRole.TERTIARY])
            assert {rgba[:3] for rgba in _paints(widget, case.size)} == {tertiary[:3]}


@pytest.mark.parametrize("name", ["horizontal", "radio selected", "switch on"])
def test_a_control_outside_a_material_theme_is_still_visible(name: str) -> None:
    case = next(case for case in CASES if case.name == name)
    assert all(rgba[3] == 255 for rgba in case.draw(None, Theme(mode="light", extensions=[])))


@pytest.mark.parametrize("flag, field", [("hovered", "hover_alpha"), ("pressed", "pressed_alpha")])
@pytest.mark.parametrize("name", ["radio selected", "switch on", "checkbox checked"])
def test_the_state_layer_takes_the_alpha_of_the_style(name: str, flag: str, field: str) -> None:
    case = next(case for case in CASES if case.name == f"{name} {flag}")
    assert 102 not in {rgba[3] for rgba in case.draw(case.style())}
    assert 102 in {rgba[3] for rgba in case.draw(case.style(**{field: 0.4}))}


def test_a_strong_state_layer_does_not_hide_the_color_of_the_box() -> None:
    case = next(case for case in CASES if case.name == "checkbox checked hovered")
    drawn = case.draw(CheckboxStyle(hover_alpha=0.4))
    white = [rgba[3] for rgba in drawn if rgba[:3] == (255, 255, 255) and rgba[3] < 255]
    assert white == [int(255 * 0.16)]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_a_color_of_none_draws_nothing(case: _Case) -> None:
    default = case.draw(case.style())
    for name in case.colors:
        green = case.draw(case.style(**{name: "#00FF00"}))
        # Its alpha of 0 stands where the color would be; every other paint stays.
        expected = [(0, 0, 0, 0) if rgba[:3] == GREEN else old for rgba, old in zip(green, default)]
        assert case.draw(case.style(**{name: None})) == expected, name


def _painted_run(slider: Any, size: tuple[int, int], *, ratio: float) -> int:
    """Return how many pixels the slider paints across its track at ``ratio`` of its length."""
    surface = skia.Surface(*size)
    slider.paint(surface.getCanvas(), 0, 0, *size)
    alpha = surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)[:, :, 3]
    if size[0] > size[1]:
        return int((alpha[:, int(size[0] * ratio)] > 0).sum())
    return int((alpha[int(size[1] * (1.0 - ratio)), :] > 0).sum())


@pytest.mark.parametrize("make, size", [(HorizontalSlider, (200, 60)), (VerticalSlider, (60, 200))])
@pytest.mark.parametrize("inactive", [8.0, 32.0])
def test_the_inactive_track_takes_its_own_height(make: Any, size: tuple[int, int], inactive: float) -> None:
    slider = make(0.5, style=SliderStyle(inactive_track_height=inactive))
    slider.set_layout_rect(0, 0, *size)

    assert _painted_run(slider, size, ratio=0.25) == 16
    assert _painted_run(slider, size, ratio=0.75) == inactive

    # A press on the edge of the thicker track moves the handle.
    middle = 30.0
    edge = middle + max(16.0, inactive) / 2.0
    across = (lambda offset: (150.0, offset)) if size[0] > size[1] else (lambda offset: (offset, 50.0))
    assert slider._hit_test_track(*across(edge - 1.0))
    assert not slider._hit_test_track(*across(edge + 1.0))
