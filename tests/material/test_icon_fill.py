"""An icon's fill sets the Material Symbols ``FILL`` axis; a selected IconToggleButton draws its icon filled."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Iterator

import pytest

from nuiitivet.layout.column import Column
from nuiitivet.material import icon as icon_module
from nuiitivet.material.buttons import IconButton, IconToggleButton
from nuiitivet.material.icon import Icon
from nuiitivet.material.styles.button_style import ButtonStyle, IconButtonStyle, IconToggleButtonStyle
from nuiitivet.material.styles.icon_style import IconStyle
from nuiitivet.material.styles.toolbar_style import ToolbarStyle
from nuiitivet.material.theme.material_theme import MaterialThemeFactory
from nuiitivet.material.toolbar import HorizontalFloatingToolbar
from nuiitivet.observable.value import State
from nuiitivet.rendering.fonts import Fonts
from nuiitivet.rendering.skia import typeface_from_file, typeface_with_variations
from nuiitivet.testing import WidgetHost
from nuiitivet.widgeting.widget import Widget

skia = pytest.importorskip("skia", reason="reading painted pixels needs skia-python")

SYMBOLS = Path(icon_module.__file__).parent / "symbols"
SIZE = 48

Mount = Callable[..., WidgetHost]


@pytest.fixture
def mounted(nuiitivet_mount: Mount) -> Iterator[Callable[[Widget], WidgetHost]]:
    """Mount a widget under the Material light theme and lay it out at its own size."""

    def factory(widget: Widget) -> WidgetHost:
        host = nuiitivet_mount(widget, theme=MaterialThemeFactory.light("#6750A4"))
        w, h = widget.preferred_size()
        host.layout(max(w, SIZE), max(h, SIZE))
        return host

    yield factory


def _paint(widget: Widget, size: int = SIZE) -> Any:
    """Paint ``widget`` alone on a transparent square; return unpremultiplied RGBA pixels."""
    surface = skia.Surface(size, size)
    canvas = surface.getCanvas()
    canvas.clear(skia.ColorTRANSPARENT)
    widget.paint(canvas, 0, 0, size, size)
    return surface.makeImageSnapshot().toarray(
        colorType=skia.kRGBA_8888_ColorType, alphaType=skia.kUnpremul_AlphaType
    )


def _ink(widget: Widget) -> int:
    """How much the glyph covers: the summed alpha of every pixel."""
    return int(_paint(widget)[:, :, 3].astype(int).sum())


def _same_pixels(a: Widget, b: Widget) -> bool:
    return bool((_paint(a) == _paint(b)).all())


def _icon_of(button: Widget) -> Icon:
    pending = list(button.children_snapshot())
    while pending:
        widget = pending.pop()
        if isinstance(widget, Icon):
            return widget
        pending.extend(widget.children_snapshot())
    raise AssertionError(f"{button!r} holds no Icon")


# --- Icon -------------------------------------------------------------------


@pytest.mark.parametrize("family", ["outlined", "rounded", "sharp"])
def test_a_filled_icon_draws_other_pixels_than_the_outlined_one_in_each_bundled_family(
    mounted: Callable[[Widget], WidgetHost], family: str
) -> None:
    outlined = Icon("star", size=SIZE, style=IconStyle(family=family))
    filled = Icon("star", size=SIZE, fill=1.0, style=IconStyle(family=family))
    mounted(Column([outlined, filled]))

    assert not _same_pixels(outlined, filled)
    assert _ink(filled) > 1.2 * _ink(outlined)


def test_half_fill_lies_between_outlined_and_filled(mounted: Callable[[Widget], WidgetHost]) -> None:
    icons = [Icon("star", size=SIZE, fill=fill) for fill in (0.0, 0.5, 1.0)]
    mounted(Column(icons))

    outlined, half, filled = (_ink(icon) for icon in icons)
    assert outlined < half < filled


def test_the_style_fill_draws_as_the_fill_parameter(mounted: Callable[[Widget], WidgetHost]) -> None:
    by_parameter = Icon("star", size=SIZE, fill=1.0)
    by_style = Icon("star", size=SIZE, style=IconStyle(fill=1.0))
    mounted(Column([by_parameter, by_style]))

    assert by_style.fill == 1.0
    assert _same_pixels(by_parameter, by_style)


def test_the_fill_parameter_wins_over_the_style(mounted: Callable[[Widget], WidgetHost]) -> None:
    outlined = Icon("star", size=SIZE)
    overridden = Icon("star", size=SIZE, fill=0.0, style=IconStyle(fill=1.0))
    mounted(Column([outlined, overridden]))

    assert overridden.fill == 0.0
    assert _same_pixels(outlined, overridden)


def test_a_fill_outside_the_axis_range_is_clamped() -> None:
    assert Icon("star", fill=3.0).fill == 1.0
    assert Icon("star", fill=-1.0).fill == 0.0
    assert IconStyle(fill=1.5).fill == 1.0
    assert IconStyle(fill=-0.5).fill == 0.0
    assert ButtonStyle(icon_fill=2.0).icon_fill == 1.0
    assert IconButtonStyle.standard().copy_with(icon_fill=-1.0).icon_fill == 0.0


def test_a_registered_icon_font_draws_in_place_of_the_bundled_one(mounted: Callable[[Widget], WidgetHost]) -> None:
    Fonts.register(str(SYMBOLS / "MaterialIcons-Regular.ttf"), "Icons Without Fill")
    custom = Icon("star", size=SIZE, style=IconStyle(custom_font_family="Icons Without Fill"))
    bundled = Icon("star", size=SIZE)
    mounted(Column([custom, bundled]))

    assert not _same_pixels(custom, bundled)


def test_fill_does_nothing_on_a_font_without_the_axis(mounted: Callable[[Widget], WidgetHost]) -> None:
    Fonts.register(str(SYMBOLS / "MaterialIcons-Regular.ttf"), "Icons Without Fill")
    outlined = Icon("star", size=SIZE, style=IconStyle(custom_font_family="Icons Without Fill"))
    filled = Icon("star", size=SIZE, fill=1.0, style=IconStyle(custom_font_family="Icons Without Fill"))
    mounted(Column([outlined, filled]))

    assert _ink(outlined) > 0
    assert _same_pixels(outlined, filled)


def test_a_static_font_and_the_default_position_keep_the_typeface() -> None:
    static = typeface_from_file(str(SYMBOLS / "MaterialIcons-Regular.ttf"))
    variable = typeface_from_file(str(SYMBOLS / "MaterialSymbolsOutlined[FILL,GRAD,opsz,wght].ttf"))
    assert static is not None and variable is not None

    assert typeface_with_variations(static, {"FILL": 1.0}) is static
    assert typeface_with_variations(variable, {"FILL": 0.0}) is variable
    filled = typeface_with_variations(variable, {"FILL": 1.0})
    assert filled is not variable
    assert typeface_with_variations(variable, {"FILL": 1.0}) is filled


def test_an_icon_follows_a_family_change_after_its_first_paint(mounted: Callable[[Widget], WidgetHost]) -> None:
    icon = Icon("home", size=SIZE, style=IconStyle(family="outlined"))
    rounded = Icon("home", size=SIZE, style=IconStyle(family="rounded"))
    mounted(Column([icon, rounded]))
    before = _paint(icon)

    icon._style = IconStyle(family="rounded")
    icon.invalidate()

    assert not (before == _paint(icon)).all()
    assert _same_pixels(icon, rounded)


# --- IconToggleButton ---------------------------------------------------------


def test_the_icon_toggle_presets_fill_only_the_selected_icon() -> None:
    for preset in (
        IconToggleButtonStyle.standard,
        IconToggleButtonStyle.filled,
        IconToggleButtonStyle.outlined,
        IconToggleButtonStyle.tonal,
    ):
        style = preset("m")
        assert style.selected.icon_fill == 1.0, preset
        assert style.unselected.icon_fill == 0.0, preset


def test_a_selected_toggle_draws_its_icon_filled_and_follows_its_state(
    mounted: Callable[[Widget], WidgetHost],
) -> None:
    selected = State(True)
    toggle = IconToggleButton("star", selected=selected)
    mounted(toggle)
    icon = _icon_of(toggle)
    filled_ink = _ink(icon)

    assert icon.fill == 1.0

    selected.value = False
    assert icon.fill == 0.0
    assert _ink(icon) < filled_ink / 1.2

    selected.value = True
    assert icon.fill == 1.0
    assert _ink(icon) == filled_ink


def test_a_click_fills_the_icon(mounted: Callable[[Widget], WidgetHost]) -> None:
    toggle = IconToggleButton("star")
    mounted(toggle)
    icon = _icon_of(toggle)
    assert icon.fill == 0.0

    toggle._handle_toggle()

    assert toggle.selected
    assert icon.fill == 1.0


def test_the_toggle_follows_its_state_after_a_remount(nuiitivet_mount: Mount) -> None:
    selected = State(False)
    toggle = IconToggleButton("star", selected=selected)
    theme = MaterialThemeFactory.light("#6750A4")
    nuiitivet_mount(toggle, theme=theme).close()
    nuiitivet_mount(toggle, theme=theme).layout(SIZE, SIZE)

    selected.value = True

    assert _icon_of(toggle).fill == 1.0


def test_the_fill_of_a_custom_style_wins(mounted: Callable[[Widget], WidgetHost]) -> None:
    preset = IconToggleButtonStyle.standard()
    reversed_fill = IconToggleButtonStyle(
        selected=preset.selected.copy_with(icon_fill=0.0),
        unselected=preset.unselected.copy_with(icon_fill=1.0),
    )
    selected = State(True)
    toggle = IconToggleButton("star", selected=selected, style=reversed_fill)
    mounted(toggle)
    icon = _icon_of(toggle)

    assert icon.fill == 0.0
    selected.value = False
    assert icon.fill == 1.0


def test_a_style_built_without_icon_fill_draws_both_states_outlined(mounted: Callable[[Widget], WidgetHost]) -> None:
    plain = IconToggleButtonStyle(selected=ButtonStyle(background=None), unselected=ButtonStyle(background=None))
    selected = State(True)
    toggle = IconToggleButton("star", selected=selected, style=plain)
    mounted(toggle)
    icon = _icon_of(toggle)

    assert icon.fill == 0.0
    selected.value = False
    assert icon.fill == 0.0


def test_a_toggle_in_a_standard_toolbar_fills_its_selected_icon(mounted: Callable[[Widget], WidgetHost]) -> None:
    on = IconToggleButton("fact_check", selected=State(True))
    off = IconToggleButton("fact_check", selected=State(False))
    action = IconButton("play_arrow")
    mounted(HorizontalFloatingToolbar([on, off, action], style=ToolbarStyle.standard()))

    assert _icon_of(on).fill == 1.0
    assert _icon_of(off).fill == 0.0
    assert _icon_of(action).fill == 0.0
