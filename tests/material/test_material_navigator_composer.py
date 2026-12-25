"""Regression tests: MaterialNavigator must render Material page transitions.

``MaterialNavigator`` created directly via ``intents`` / ``routes``
(not only the implicit navigator that ``MaterialApp`` wires up) fell back to the
core ``_DefaultNavigationLayerComposer``, which composites both routes at full
opacity. The transition therefore never animated — every frame painted the same
pixels regardless of progress.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import pytest

import nuiitivet.material as nv
from nuiitivet.material.navigation_visual_state import MaterialNavigationLayerComposer
from nuiitivet.material.navigator import MaterialNavigator
from nuiitivet.rendering.skia import skia_module

_HAS_SKIA = skia_module.get_skia(raise_if_missing=False) is not None


@dataclass(frozen=True)
class _ScreenIntent:
    depth: int


class _Screen(nv.ComposableWidget):
    def __init__(self, depth: int) -> None:
        super().__init__()
        self.depth = depth

    def build(self) -> nv.Widget:
        color = "#FF0000" if self.depth == 0 else "#0000FF"
        return nv.Box(
            background_color=color,
            width=nv.Sizing.weight(1),
            height=nv.Sizing.weight(1),
            child=nv.Text(f"depth {self.depth}"),
        )


class _DummyApp:
    def invalidate(self, immediate: bool = False, content: bool = True) -> None:
        del immediate, content


def _material_intents_nav() -> MaterialNavigator:
    nav = nv.Navigator.intents(
        initial=_ScreenIntent(depth=0),
        routes={_ScreenIntent: lambda intent: _Screen(depth=intent.depth)},
    )
    assert isinstance(nav, MaterialNavigator)
    return nav


def test_intents_navigator_defaults_to_material_composer() -> None:
    nav = _material_intents_nav()
    assert isinstance(nav._layer_composer, MaterialNavigationLayerComposer)  # type: ignore[attr-defined]


def test_widget_navigator_defaults_to_material_composer() -> None:
    nav = MaterialNavigator(_Screen(depth=0))
    assert isinstance(nav._layer_composer, MaterialNavigationLayerComposer)  # type: ignore[attr-defined]


def test_explicit_composer_is_respected() -> None:
    composer = MaterialNavigationLayerComposer()
    nav = MaterialNavigator(_Screen(depth=0), layer_composer=composer)
    assert nav._layer_composer is composer  # type: ignore[attr-defined]


@pytest.mark.skipif(not _HAS_SKIA, reason="skia backend not available")
def test_push_transition_pixels_vary_with_progress() -> None:
    from nuiitivet.rendering.skia import make_raster_surface

    width, height = 200, 160
    nav = _material_intents_nav()
    nav.mount(_DummyApp())
    nav.layout(width, height)
    nav.push(_ScreenIntent(depth=1))
    nav.layout(width, height)

    assert nav._transition is not None  # type: ignore[attr-defined]

    def _pixel_hash(progress: float) -> str:
        nav._transition.progress = progress  # type: ignore[union-attr]
        surface = make_raster_surface(width, height)
        canvas = surface.getCanvas()
        canvas.clear(0xFFFFFFFF)
        nav.paint(canvas, 0, 0, width, height)
        data = surface.makeImageSnapshot().encodeToData()
        return hashlib.sha1(bytes(data)).hexdigest()

    hashes = {p: _pixel_hash(p) for p in (0.0, 0.5, 1.0)}
    # A rendered fade means each progress step produces distinct pixels.
    assert len(set(hashes.values())) == 3, f"transition did not animate: {hashes}"


@pytest.mark.skipif(not _HAS_SKIA, reason="skia backend not available")
def test_a_fractional_slide_moves_the_page_by_a_fraction_of_its_size() -> None:
    import skia

    from nuiitivet.animation.transition_definition import TransitionDefinition
    from nuiitivet.animation.transition_pattern import FractionalSlidePattern
    from nuiitivet.material.motion import EXPRESSIVE_DEFAULT_SPATIAL
    from nuiitivet.material.transition_spec import MaterialTransitions
    from nuiitivet.rendering.skia import make_raster_surface

    width, height = 200, 160
    nav = MaterialNavigator(_Screen(depth=0))
    nav.mount(_DummyApp())
    nav.layout(width, height)
    slide_in = TransitionDefinition(
        motion=EXPRESSIVE_DEFAULT_SPATIAL, pattern=FractionalSlidePattern(start_x=1.0, end_x=0.0)
    )
    stay = TransitionDefinition(motion=EXPRESSIVE_DEFAULT_SPATIAL, pattern=FractionalSlidePattern())
    nav.push(_Screen(depth=1), transition=MaterialTransitions.page(enter=slide_in, exit_=stay))
    nav.layout(width, height)
    assert nav._transition is not None  # type: ignore[attr-defined]

    nav._transition.progress = 0.5  # type: ignore[attr-defined]
    surface = make_raster_surface(width, height)
    canvas = surface.getCanvas()
    canvas.clear(0xFFFFFFFF)
    nav.paint(canvas, 0, 0, width, height)
    pixels = surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)

    def rgb(x: int, y: int) -> tuple[int, int, int]:
        r, g, b = (int(v) for v in pixels[y, x, :3])
        return (r, g, b)

    # Half-way in, the pushed blue page covers only the right half.
    assert rgb(width // 4, height - 10) != (0, 0, 255)
    assert rgb(width * 3 // 4, height - 10) == (0, 0, 255)


class _CountingPage(nv.Widget):
    """A page that counts its paints and can fail during one."""

    def __init__(self, fail: bool) -> None:
        super().__init__()
        self.paints = 0
        self._fail = fail

    def paint(self, canvas, x, y, width, height) -> None:
        self.paints += 1
        if self._fail:
            raise RuntimeError("page paint failed")


@pytest.mark.nuiitivet(callback_errors="off")
def test_a_page_whose_paint_fails_during_a_fade_is_not_painted_twice() -> None:
    from unittest.mock import MagicMock

    from nuiitivet.material.navigation_visual_state import _paint_widget_with_visual_params

    page = _CountingPage(fail=True)
    _paint_widget_with_visual_params(
        MagicMock(), page, 0, 0, 100, 100, opacity=0.5, scale=(1.0, 1.0), translation=(0.0, 0.0)
    )

    assert page.paints == 1


@pytest.mark.nuiitivet(callback_errors="off")
def test_a_page_whose_transform_fails_is_painted_once_untransformed() -> None:
    from unittest.mock import MagicMock

    from nuiitivet.material.navigation_visual_state import _paint_widget_with_visual_params

    canvas = MagicMock()
    canvas.translate.side_effect = RuntimeError("no transform")
    page = _CountingPage(fail=False)
    _paint_widget_with_visual_params(
        canvas, page, 0, 0, 100, 100, opacity=1.0, scale=(1.0, 1.0), translation=(5.0, 0.0)
    )

    assert page.paints == 1
    assert canvas.save.call_count == canvas.restore.call_count
