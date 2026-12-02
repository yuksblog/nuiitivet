from __future__ import annotations

from typing import Callable

import pytest

from nuiitivet.layout.column import Column
from nuiitivet.layout.row import Row
from nuiitivet.material.buttons import Button, Fab, IconButton, IconToggleButton
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.material.toolbar import (
    DockedToolbar,
    HorizontalFloatingToolbar,
    VerticalFloatingToolbar,
)
from nuiitivet.material.styles.button_style import IconButtonStyle
from nuiitivet.material.styles.fab_style import FabStyle
from nuiitivet.material.styles.toolbar_style import ToolbarStyle
from nuiitivet.material.text import Text
from nuiitivet.material.theme.theme_data import MaterialThemeData
from nuiitivet.modifiers.tooltip import TooltipBox, tooltip
from nuiitivet.theme.theme import Theme
from nuiitivet.widgets.box import Box


def test_toolbar_style_from_theme_returns_the_theme_slot() -> None:
    custom = ToolbarStyle.vibrant().copy_with(item_gap=12)
    theme = Theme(mode="light", extensions=[MaterialThemeData(roles={}, _toolbar_style=custom)])

    assert ToolbarStyle.from_theme(theme) is custom


def test_toolbar_style_from_theme_falls_back_to_standard_without_material_theme() -> None:
    assert ToolbarStyle.from_theme(Theme(mode="light", extensions=[])) == ToolbarStyle.standard()


def test_icon_button_vibrant_style_factories() -> None:
    vibrant = IconButtonStyle.vibrant()
    filled_vibrant = IconButtonStyle.filled_vibrant()
    outlined_vibrant = IconButtonStyle.outlined_vibrant()
    tonal_vibrant = IconButtonStyle.tonal_vibrant()

    assert vibrant.foreground == ColorRole.ON_PRIMARY_CONTAINER
    assert vibrant.overlay_color == ColorRole.ON_PRIMARY_CONTAINER

    assert filled_vibrant.background == ColorRole.PRIMARY
    assert filled_vibrant.foreground == ColorRole.ON_PRIMARY

    assert outlined_vibrant.border_color == ColorRole.ON_PRIMARY_CONTAINER
    assert outlined_vibrant.border_width == 1.0

    assert tonal_vibrant.background == ColorRole.SURFACE_CONTAINER_HIGHEST
    assert tonal_vibrant.foreground == ColorRole.ON_SURFACE


def test_docked_toolbar_has_no_outer_padding() -> None:
    toolbar = DockedToolbar([IconButton("add")])
    content = toolbar.children[0]

    assert toolbar.padding == (0, 0, 0, 0)
    assert len(toolbar.children) == 1
    assert isinstance(content, Row)
    assert content.width_sizing.kind == "weight"


def test_floating_toolbar_accepts_outer_padding() -> None:
    toolbar = HorizontalFloatingToolbar([IconButton("add")], padding=(12, 8, 12, 8))

    assert toolbar.padding == (12, 8, 12, 8)
    assert len(toolbar.children) == 1
    assert isinstance(toolbar.children[0], Box)
    assert toolbar.children[0].corner_radius == 9999


def test_floating_toolbar_vertical_orientation_uses_column() -> None:
    buttons = [IconButton("add"), IconButton("close")]
    toolbar = VerticalFloatingToolbar(buttons)
    # The edge inset is measured from the buttons, which is only possible once
    # they are attached -- so it lands on the first measure, not at construction
    # time. Measuring is also where the toolbar reads its style from the theme.
    toolbar.mount(None)
    toolbar.preferred_size()
    inner = toolbar.children[0]

    assert isinstance(inner, Box)
    assert len(inner.children) == 1
    assert isinstance(inner.children[0], Column)
    assert inner.children[0].padding == (16, 12, 16, 12)


def test_floating_toolbar_padding_rule_is_shared_across_orientations() -> None:
    buttons_h = [IconButton("add"), IconButton("close")]
    buttons_v = [IconButton("add"), IconButton("close")]

    horizontal = HorizontalFloatingToolbar(buttons_h)
    vertical = VerticalFloatingToolbar(buttons_v)
    horizontal.mount(None)
    vertical.mount(None)
    horizontal.preferred_size()
    vertical.preferred_size()

    horizontal_content = horizontal.children[0].children[0]
    vertical_content = vertical.children[0].children[0]

    assert isinstance(horizontal_content, Row)
    assert isinstance(vertical_content, Column)
    assert horizontal_content.padding == vertical_content.padding


def test_toolbar_accepts_tooltip_wrapped_button() -> None:
    wrapped = IconButton("add").modifier(tooltip(Text("Add")))
    toolbar = HorizontalFloatingToolbar([wrapped])

    row = toolbar.children[0].children[0]

    assert isinstance(row, Row)
    assert len(row.children) == 1
    assert isinstance(row.children[0], TooltipBox)


def test_horizontal_floating_toolbar_places_the_fab_to_the_right() -> None:
    fab = Fab("edit")
    toolbar = HorizontalFloatingToolbar([IconButton("add")], fab=fab)

    pair = toolbar.children[0]

    assert isinstance(pair, Row)
    assert pair.gap == ToolbarStyle.standard().fab_gap
    assert isinstance(pair.children[0], Box)
    assert pair.children[0].corner_radius == 9999
    assert pair.children[1] is fab


def test_vertical_floating_toolbar_places_the_fab_below() -> None:
    fab = Fab("edit")
    toolbar = VerticalFloatingToolbar([IconButton("add")], fab=fab)

    pair = toolbar.children[0]

    assert isinstance(pair, Column)
    assert pair.gap == ToolbarStyle.standard().fab_gap
    assert isinstance(pair.children[0], Box)
    assert pair.children[1] is fab


def test_floating_toolbar_padding_wraps_the_fab_too() -> None:
    toolbar = HorizontalFloatingToolbar([IconButton("add")], fab=Fab("edit"), padding=(12, 8, 12, 8))

    assert toolbar.padding == (12, 8, 12, 8)
    assert len(toolbar.children) == 1
    assert isinstance(toolbar.children[0], Row)


def test_toolbar_fab_style_follows_the_colour_scheme() -> None:
    standard = ToolbarStyle.standard().fab_style()
    vibrant = ToolbarStyle.vibrant().fab_style()

    assert standard.background == ColorRole.SECONDARY_CONTAINER
    assert standard.foreground == ColorRole.ON_SECONDARY_CONTAINER
    assert vibrant.background == ColorRole.TERTIARY_CONTAINER
    assert vibrant.foreground == ColorRole.ON_TERTIARY_CONTAINER


def test_toolbar_fab_style_elevation_follows_the_size() -> None:
    small = ToolbarStyle.standard().fab_style("s")
    medium = ToolbarStyle.standard().fab_style("m")

    assert (small.elevation, small.hovered_elevation) == (1, 2)
    assert small.container_height == FabStyle.secondary("s").container_height
    assert (medium.elevation, medium.hovered_elevation) == (2, 3)
    assert medium.container_height == FabStyle.secondary("m").container_height


def test_toolbar_button_styles_follow_the_colour_scheme() -> None:
    standard = ToolbarStyle.standard()
    vibrant = ToolbarStyle.vibrant()

    assert standard.icon_button_style().foreground == ColorRole.ON_SURFACE_VARIANT
    assert standard.icon_button_style().background is None
    assert standard.icon_toggle_button_style().selected.background == ColorRole.SECONDARY_CONTAINER
    assert vibrant.icon_button_style().foreground == ColorRole.ON_PRIMARY_CONTAINER
    assert vibrant.icon_toggle_button_style().selected.background == ColorRole.SURFACE_CONTAINER
    assert vibrant.icon_toggle_button_style().selected.foreground == ColorRole.ON_SURFACE
    assert vibrant.button_style().foreground == ColorRole.ON_PRIMARY_CONTAINER
    assert vibrant.toggle_button_style().selected_foreground == ColorRole.ON_SURFACE


_TOOLBARS: list[tuple[str, Callable[..., Box]]] = [
    ("DockedToolbar", lambda buttons, style: DockedToolbar(buttons, style=style)),
    ("HorizontalFloatingToolbar", lambda buttons, style: HorizontalFloatingToolbar(buttons, style=style)),
    ("VerticalFloatingToolbar", lambda buttons, style: VerticalFloatingToolbar(buttons, style=style)),
]


@pytest.mark.parametrize("name,factory", _TOOLBARS, ids=[name for name, _ in _TOOLBARS])
def test_toolbar_pushes_its_scheme_onto_an_unstyled_icon_button(name, factory) -> None:
    button = IconButton("add")
    toolbar = factory([button], ToolbarStyle.vibrant())
    toolbar.mount(None)
    toolbar.preferred_size()

    assert button.style == ToolbarStyle.vibrant().icon_button_style()
    assert button.state_layer_color == ColorRole.ON_PRIMARY_CONTAINER


def test_toolbar_leaves_an_explicitly_styled_button_alone() -> None:
    explicit = IconButtonStyle.filled()
    button = IconButton("add", style=explicit)
    toolbar = DockedToolbar([button], style=ToolbarStyle.vibrant())
    toolbar.mount(None)
    toolbar.preferred_size()

    assert button.style == explicit


def test_toolbar_pushes_selected_and_unselected_colours_onto_an_icon_toggle() -> None:
    off = IconToggleButton("star")
    on = IconToggleButton("star", selected=True)
    toolbar = DockedToolbar([off, on], style=ToolbarStyle.vibrant())
    toolbar.mount(None)
    toolbar.preferred_size()

    assert off.style == ToolbarStyle.vibrant().icon_toggle_button_style().unselected
    assert on.style == ToolbarStyle.vibrant().icon_toggle_button_style().selected
    assert on.state_layer_color == ColorRole.ON_SURFACE


def test_toolbar_pushes_its_scheme_onto_a_text_button() -> None:
    button = Button("Undo")
    toolbar = DockedToolbar([button], style=ToolbarStyle.standard())
    toolbar.mount(None)
    toolbar.preferred_size()

    assert button.style == ToolbarStyle.standard().button_style()


def test_toolbar_reaches_a_button_through_its_tooltip() -> None:
    button = IconButton("add")
    toolbar = HorizontalFloatingToolbar([button.modifier(tooltip(Text("Add")))], style=ToolbarStyle.vibrant())
    toolbar.mount(None)
    toolbar.preferred_size()

    assert button.style == ToolbarStyle.vibrant().icon_button_style()


def test_toolbar_leaves_a_non_button_child_alone() -> None:
    text = Text("Title")
    toolbar = DockedToolbar([text, IconButton("add")], style=ToolbarStyle.vibrant())
    toolbar.mount(None)
    toolbar.preferred_size()

    assert not hasattr(text, "_host_style")
