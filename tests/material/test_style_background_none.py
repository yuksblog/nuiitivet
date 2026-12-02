"""A style's ``background=None`` paints nothing behind the widget's content."""

from __future__ import annotations

from typing import Any, Callable, Optional

import numpy as np
import numpy.typing as npt
import pytest
import skia

from nuiitivet.layout.stack import Stack
from nuiitivet.material.button_group import GroupButton, GroupToggleButton
from nuiitivet.material.buttons import Button
from nuiitivet.material.card import Card
from nuiitivet.material.loading_indicator import LoadingIndicator
from nuiitivet.material.navigation_rail import NavigationRail, RailItem
from nuiitivet.material.snackbar import Snackbar
from nuiitivet.material.split_button import SplitButton
from nuiitivet.material.styles.button_group_style import ConnectedButtonGroupStyle, StandardButtonGroupStyle
from nuiitivet.material.styles.button_style import ButtonStyle
from nuiitivet.material.styles.card_style import CardStyle
from nuiitivet.material.styles.loading_indicator_style import LoadingIndicatorStyle
from nuiitivet.material.styles.navigation_rail_style import NavigationRailStyle
from nuiitivet.material.styles.snackbar_style import SnackbarStyle
from nuiitivet.material.styles.split_button_style import SplitButtonStyle
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.material.theme.material_theme import MaterialThemeFactory
from nuiitivet.testing import mount
from nuiitivet.theme.resolver import resolve_color_to_rgba
from nuiitivet.theme.types import ColorSpec
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.box import Box

SIZE = 240
PARENT = (255, 0, 255)
MARKER = (0, 255, 0)
THEME = MaterialThemeFactory.light("#6750A4")

Build = Callable[[Optional[ColorSpec]], Widget]


def _rail(background: Optional[ColorSpec]) -> Widget:
    return NavigationRail([RailItem("home", "Home")], style=NavigationRailStyle(background=background))


def _card(background: Optional[ColorSpec]) -> Widget:
    return Card(Box(width=80, height=80), style=CardStyle.filled().copy_with(background=background))


def _button(background: Optional[ColorSpec]) -> Widget:
    return Button("OK", style=ButtonStyle.filled().copy_with(background=background))


def _group_button(background: Optional[ColorSpec]) -> Widget:
    return GroupButton("A", style=StandardButtonGroupStyle.filled().copy_with(background=background))


def _group_toggle_button(background: Optional[ColorSpec]) -> Widget:
    return GroupToggleButton("A", style=ConnectedButtonGroupStyle.filled().copy_with(background=background))


def _split_button(background: Optional[ColorSpec]) -> Widget:
    return SplitButton("Go", style=SplitButtonStyle.filled().copy_with(background=background))


def _snackbar(background: Optional[ColorSpec]) -> Widget:
    return Snackbar("Saved", style=SnackbarStyle(background=background))


def _loading_indicator(background: Optional[ColorSpec]) -> Widget:
    return LoadingIndicator(style=LoadingIndicatorStyle.contained().copy_with(background=background))


BUILDS: dict[str, Build] = {
    "NavigationRailStyle": _rail,
    "CardStyle": _card,
    "ButtonStyle": _button,
    "StandardButtonGroupStyle": _group_button,
    "ConnectedButtonGroupStyle": _group_toggle_button,
    "SplitButtonStyle": _split_button,
    "SnackbarStyle": _snackbar,
    "LoadingIndicatorStyle": _loading_indicator,
}


def _render(widget: Widget) -> npt.NDArray[np.uint8]:
    """Paint ``widget`` on a ``PARENT`` coloured box and return the RGB pixels."""
    root = Box(child=widget, background_color=PARENT, width=SIZE, height=SIZE)
    with mount(root, theme=THEME) as host:
        host.layout(SIZE, SIZE)
        make_surface: Any = skia.Surface  # the local stub declares no constructor
        surface = make_surface(SIZE, SIZE)
        root.paint(surface.getCanvas(), 0, 0, SIZE, SIZE)
        # The surface's own channel order differs between platforms.
        pixels: npt.NDArray[np.uint8] = surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)
        return pixels[:, :, :3]


def _filled_by_background(build: Build) -> npt.NDArray[np.bool_]:
    """Return the mask of the pixels the style's background fills."""
    filled: npt.NDArray[np.bool_] = (_render(build(MARKER)) == MARKER).all(axis=2)
    assert filled.any(), "the background fills no pixel, so the mask proves nothing"
    return filled


@pytest.mark.parametrize("name", BUILDS)
def test_background_none_leaves_the_parent_showing(name: str) -> None:
    build = BUILDS[name]
    filled = _filled_by_background(build)

    pixels = _render(build(None))

    assert (pixels[filled] == PARENT).all()


def test_navigation_rail_default_background_is_surface() -> None:
    filled = _filled_by_background(_rail)
    surface = resolve_color_to_rgba(ColorRole.SURFACE, theme=THEME)[:3]

    pixels = _render(NavigationRail([RailItem("home", "Home")]))

    assert NavigationRailStyle().background == ColorRole.SURFACE
    assert (pixels[filled] == surface).all()


def test_navigation_rail_without_background_still_catches_its_rect() -> None:
    behind = Box(background_color=PARENT, width=SIZE, height=SIZE)
    rail = NavigationRail([RailItem("home", "Home")], height=SIZE, style=NavigationRailStyle(background=None))
    root = Stack([behind, rail], width=SIZE, height=SIZE)

    with mount(root, theme=THEME) as host:
        host.layout(SIZE, SIZE)
        rect = rail.global_layout_rect
        assert rect is not None
        x, y, _width, height = rect

        # The rail's bottom-left corner, below its only item.
        assert root.hit_test(x + 1, y + height - 1) is rail
