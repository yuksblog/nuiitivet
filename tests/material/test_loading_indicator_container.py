"""The contained LoadingIndicator paints its container behind the shape."""

from __future__ import annotations

from typing import Any

import numpy as np
import numpy.typing as npt
import skia

from nuiitivet.material.loading_indicator import LoadingIndicator
from nuiitivet.material.styles.loading_indicator_style import LoadingIndicatorStyle
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.material.theme.material_theme import MaterialThemeFactory
from nuiitivet.testing import mount
from nuiitivet.theme.resolver import resolve_color_to_rgba
from nuiitivet.theme.types import ColorSpec
from nuiitivet.widgets.box import Box

SIZE = 120
PARENT = (255, 0, 255)
THEME = MaterialThemeFactory.light("#6750A4")


def _render(
    style: LoadingIndicatorStyle, size: int = 48
) -> tuple[npt.NDArray[np.uint8], tuple[int, int, int, int]]:
    """Paint an indicator on a ``PARENT`` box; return the RGB pixels and the indicator's rect."""
    indicator = LoadingIndicator(size=size, style=style)
    root = Box(child=indicator, background_color=PARENT, width=SIZE, height=SIZE)
    with mount(root, theme=THEME) as host:
        host.layout(SIZE, SIZE)
        make_surface: Any = skia.Surface  # the local stub declares no constructor
        surface = make_surface(SIZE, SIZE)
        root.paint(surface.getCanvas(), 0, 0, SIZE, SIZE)
        rect = indicator.global_layout_rect
        assert rect is not None
        pixels: npt.NDArray[np.uint8] = surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)
        x, y, width, height = rect
        return pixels[:, :, :3], (int(x), int(y), int(width), int(height))


def _rgb(color: ColorSpec) -> tuple[int, int, int]:
    r, g, b, _a = resolve_color_to_rgba(color, theme=THEME)
    return (r, g, b)


def test_contained_paints_the_container_in_primary_container() -> None:
    pixels, (x, y, width, height) = _render(LoadingIndicatorStyle.contained())

    # Inside the 48dp container, outside the 38dp shape.
    edge = pixels[y + height // 2, x + 2]

    assert tuple(edge) == _rgb(ColorRole.PRIMARY_CONTAINER)


def test_contained_paints_the_shape_in_on_primary_container() -> None:
    pixels, (x, y, width, height) = _render(LoadingIndicatorStyle.contained())

    centre = pixels[y + height // 2, x + width // 2]

    assert tuple(centre) == _rgb(ColorRole.ON_PRIMARY_CONTAINER)


def test_default_paints_no_container() -> None:
    pixels, (x, y, width, height) = _render(LoadingIndicatorStyle.default())

    edge = pixels[y + height // 2, x + 2]

    assert tuple(edge) == PARENT


def test_container_is_fully_rounded_at_any_size() -> None:
    pixels, (x, y, width, height) = _render(LoadingIndicatorStyle.contained(), size=96)

    # A fixed 24dp radius would fill this pixel at 96dp; a circle leaves it bare.
    inside_a_24_radius_square = pixels[y + 10, x + 10]
    edge = pixels[y + height // 2, x + 2]

    assert tuple(inside_a_24_radius_square) == PARENT
    assert tuple(edge) == _rgb(ColorRole.PRIMARY_CONTAINER)
