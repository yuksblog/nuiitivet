"""An opacity layer covers what the faded subtree paints, not the whole clip.

Each case paints twice on a raster surface: once as shipped, once with the
layer's bounds removed. The pixels must match, so the bounds cut nothing the
widget or its descendants draw: a shadow, a focus ring, a child past the
container's edge. A spy canvas records which bounds each paint passed.
"""

from __future__ import annotations

import contextlib
import dataclasses
import importlib
from typing import Any, Callable, Iterator, List, Optional, Tuple
from unittest.mock import MagicMock

import numpy as np
import pytest
import skia as _skia_stubbed

from nuiitivet.animation.motion import LinearMotion
from nuiitivet.animation.transition_definition import TransitionDefinition
from nuiitivet.animation.transition_pattern import FadePattern, ScalePattern
from nuiitivet.layout.column import Column
from nuiitivet.material import navigation_visual_state
from nuiitivet.material.buttons import Button, Fab
from nuiitivet.material.search import SearchBar
from nuiitivet.material.slider import HorizontalSlider
from nuiitivet.material.styles.text_field_style import TextFieldStyle
from nuiitivet.material.text import Text
from nuiitivet.material.text_fields import TextField
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.material.theme.elevation import elevation_shadows
from nuiitivet.modifiers.transform import TransformBox
from nuiitivet.modifiers.visible import _AnimatedVisibleBox
from nuiitivet.rendering.sizing import Sizing
from nuiitivet.testing import mount
from nuiitivet.testing.clock import HarnessClock
from nuiitivet.widgeting.paint_reach import DrawnReach, drawn_outsets, subtree_paint_bounds
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.box import Box

# The local stub declares a fraction of skia-python.
skia: Any = _skia_stubbed

# ``nuiitivet.modifiers`` re-exports functions under both module names.
transform = importlib.import_module("nuiitivet.modifiers.transform")
child_transition = importlib.import_module("nuiitivet.layout.child_transition")


@pytest.fixture(autouse=True)
def _drop_running_animations(nuiitivet_clock: HarnessClock) -> Iterator[None]:
    yield
    # The colour fades a Material widget starts on mount are not what these tests watch.
    nuiitivet_clock.cancel_all()


_SIZE = 420
_ORIGIN = (70, 70)
_RING = 3


class _SpyCanvas:
    """A raster canvas that records the bounds each ``saveLayer`` received."""

    def __init__(self, canvas: Any) -> None:
        self._canvas = canvas
        self.layer_bounds: List[Optional[Tuple[float, float, float, float]]] = []

    def saveLayer(self, bounds: Any = None, paint: Any = None) -> int:
        self.layer_bounds.append(
            None if bounds is None else (bounds.fLeft, bounds.fTop, bounds.fRight, bounds.fBottom)
        )
        return self._canvas.saveLayer(bounds, paint)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._canvas, name)


class _Ringed(Box):
    """A box that draws a ring outside its rect and reports it, as a focused control does."""

    def paint(self, canvas: Any, x: int, y: int, width: int, height: int) -> None:
        super().paint(canvas, x, y, width, height)
        paint = skia.Paint(Color=skia.ColorRED, Style=skia.Paint.kStroke_Style, StrokeWidth=_RING)
        half = _RING / 2
        canvas.drawRect(skia.Rect.MakeLTRB(x - half, y - half, x + width + half, y + height + half), paint)

    def paint_outsets(self) -> Tuple[int, int, int, int]:
        return (_RING, _RING, _RING, _RING)


def _shadowed() -> Box:
    """A box with the deepest MD3 shadow, its colour role baked to the Material black."""
    shadows = tuple(
        dataclasses.replace(layer, color=("#000000", layer.color[1]))
        if isinstance(layer.color, tuple) and layer.color[0] is ColorRole.SHADOW
        else layer
        for layer in elevation_shadows(5)
    )
    return Box(
        width=Sizing.fixed(80),
        height=Sizing.fixed(60),
        background_color="#3366CC",
        corner_radius=12,
        shadows=shadows,
    )


def _render(widget: Widget, paint: Callable[[Any], None]) -> Tuple[np.ndarray, _SpyCanvas]:
    surface: Any = skia.Surface(_SIZE, _SIZE)
    canvas = _SpyCanvas(surface.getCanvas())
    canvas.clear(skia.ColorWHITE)
    paint(canvas)
    return surface.makeImageSnapshot().toarray(), canvas


def _assert_same_pixels(
    monkeypatch: pytest.MonkeyPatch,
    module: Any,
    widget: Widget,
    paint: Callable[[Any], None],
    *,
    bounded: bool = True,
    size: Tuple[int, int] = (80, 60),
    mounted: bool = False,
) -> None:
    with contextlib.nullcontext() if mounted else mount(widget, leak_check="off"):
        # A text measures where its glyphs land on its first paint.
        _render(widget, paint)
        shipped, spy = _render(widget, paint)
        assert spy.layer_bounds and all((bounds is not None) is bounded for bounds in spy.layer_bounds)

        with monkeypatch.context() as patch:
            patch.setattr(module, "subtree_paint_bounds", lambda *_args: None)
            unbounded, spy = _render(widget, paint)
        assert spy.layer_bounds == [None]

    # The shadow, ring or overflow reaches past the rect, so the comparison covers it.
    outside = shipped.copy()
    left, top = _ORIGIN
    outside[top : top + size[1], left : left + size[0]] = 255
    assert (outside[..., :3] < 250).any()
    # A layer at another origin rounds an anti-aliased edge a level or two apart; a cut pixel differs far more.
    assert np.abs(shipped.astype(int) - unbounded.astype(int)).max() <= 2


def _paint_laid_out(widget: Widget, width: int, height: int) -> Callable[[Any], None]:
    widget.layout(width, height)
    return lambda canvas: widget.paint(canvas, *_ORIGIN, width, height)


def test_a_rotated_scaled_faded_box_keeps_its_shadow(monkeypatch: pytest.MonkeyPatch) -> None:
    box = TransformBox(_shadowed(), opacity=0.5, rotation=20, scale=1.2, translation=(10, -6))
    _assert_same_pixels(monkeypatch, transform, box, _paint_laid_out(box, 80, 60))


def test_a_faded_box_keeps_the_ring_its_child_draws_outside(monkeypatch: pytest.MonkeyPatch) -> None:
    ringed = _Ringed(width=Sizing.fixed(80), height=Sizing.fixed(60), background_color="#3366CC")
    box = TransformBox(ringed, opacity=0.5)
    _assert_same_pixels(monkeypatch, transform, box, _paint_laid_out(box, 80, 60))


def test_a_faded_column_keeps_the_shadow_of_a_child_at_its_edge(monkeypatch: pytest.MonkeyPatch) -> None:
    box = TransformBox(Column(children=[_shadowed()]), opacity=0.5)
    _assert_same_pixels(monkeypatch, transform, box, _paint_laid_out(box, 80, 60))


def test_a_faded_column_keeps_the_children_that_overflow_its_height(monkeypatch: pytest.MonkeyPatch) -> None:
    box = TransformBox(Column(children=[_shadowed() for _ in range(3)]), opacity=0.5)
    _assert_same_pixels(monkeypatch, transform, box, _paint_laid_out(box, 80, 60))


def test_a_faded_column_with_a_translated_child_keeps_an_unbounded_layer(monkeypatch: pytest.MonkeyPatch) -> None:
    moved = TransformBox(_shadowed(), translation=(100, 0))
    box = TransformBox(Column(children=[moved]), opacity=0.5)
    _assert_same_pixels(monkeypatch, transform, box, _paint_laid_out(box, 80, 60), bounded=False)


def test_a_faded_text_keeps_a_line_wider_than_its_box(monkeypatch: pytest.MonkeyPatch) -> None:
    # A line that cannot wrap runs past a narrow box on every platform's fonts.
    text = Text("Wavy glyphs", soft_wrap=False)
    width, height = text.preferred_size()
    box = TransformBox(text, opacity=0.5)
    paint = _paint_laid_out(box, width // 2, height)
    _assert_same_pixels(monkeypatch, transform, box, paint, size=(width // 2, height))


def test_a_faded_text_keeps_the_lines_that_spill_past_its_height(monkeypatch: pytest.MonkeyPatch) -> None:
    text = Text("one two three four five six seven eight nine ten", width=Sizing.fixed(60), height=Sizing.fixed(20))
    box = TransformBox(text, opacity=0.5)
    _assert_same_pixels(monkeypatch, transform, box, _paint_laid_out(box, 60, 20), size=(60, 20))


def test_a_visible_transition_keeps_the_shadow(monkeypatch: pytest.MonkeyPatch) -> None:
    transition = TransitionDefinition(
        motion=LinearMotion(1.0),
        pattern=FadePattern(start_alpha=0.0, end_alpha=1.0) | ScalePattern(),
    )
    box = _AnimatedVisibleBox(_shadowed(), condition=False, transition=transition)
    box._progress = 0.5
    _assert_same_pixels(monkeypatch, child_transition, box, _paint_laid_out(box, 80, 60))


def test_a_navigation_page_fading_in_keeps_its_shadow(monkeypatch: pytest.MonkeyPatch) -> None:
    page = _shadowed()
    page.layout(80, 60)

    def paint(canvas: Any) -> None:
        navigation_visual_state._paint_widget_with_visual_params(
            canvas, page, *_ORIGIN, 80, 60, opacity=0.5, scale=(0.9, 0.9), translation=(0.0, 12.0)
        )

    _assert_same_pixels(monkeypatch, navigation_visual_state, page, paint)


def test_a_faded_leaf_layer_is_its_rect() -> None:
    leaf = Box(width=Sizing.fixed(20), height=Sizing.fixed(20), background_color="#3366CC")
    box = TransformBox(leaf, opacity=0.5, translation=(30, 0))
    box.layout(20, 20)
    canvas = _SpyCanvas(skia.Surface(_SIZE, _SIZE).getCanvas())

    box.paint(canvas, 10, 20, 20, 20)

    assert canvas.layer_bounds == [(10, 20, 30, 40)]


def test_a_disabled_button_layer_covers_its_subtree() -> None:
    button = Button("Save", disabled=True)
    button.layout(120, 48)
    canvas = MagicMock()

    # The label's first paint measures where its glyphs land; until then the layer covers the clip.
    button.paint(canvas, 10, 20, 120, 48)
    assert canvas.saveLayer.call_args_list[0].args[0] is None
    button.paint(canvas, 10, 20, 120, 48)

    expected = subtree_paint_bounds(button, 10, 20, 120, 48)
    assert expected is not None
    rect = canvas.saveLayer.call_args_list[1].args[0]
    assert (rect.fLeft, rect.fTop, rect.fRight, rect.fBottom) == expected


def test_a_subtree_past_the_walk_budget_has_no_bounds() -> None:
    leaves = [Box(width=Sizing.fixed(10), height=Sizing.fixed(10)) for _ in range(100)]
    column = Column(children=leaves)
    column.layout(10, 1000)

    assert subtree_paint_bounds(column, 0, 0, 10, 1000) is None


def test_unreadable_outsets_leave_the_layer_unbounded() -> None:
    class _Broken(Box):
        def paint_outsets(self) -> Tuple[int, int, int, int]:
            raise RuntimeError("no outsets")

    assert subtree_paint_bounds(_Broken(), 0, 0, 10, 10) is None


def _assert_material_same_pixels(
    monkeypatch: pytest.MonkeyPatch, nuiitivet_app: Any, widget: Widget, *, bounded: bool = True
) -> None:
    """Fade ``widget`` in a Material app, then paint the fade on its own surface."""
    box = TransformBox(widget, opacity=0.5)
    nuiitivet_app(Column([box], padding=40), size=(400, 240))
    assert box.layout_rect is not None
    _, _, width, height = box.layout_rect

    def paint(canvas: Any) -> None:
        box.paint(canvas, *_ORIGIN, width, height)

    _assert_same_pixels(
        monkeypatch, transform, box, paint, bounded=bounded, size=(width, height), mounted=True
    )


def test_a_faded_outlined_text_field_keeps_its_floating_label(
    monkeypatch: pytest.MonkeyPatch, nuiitivet_app: Any
) -> None:
    field = TextField("abc", label="Label", style=TextFieldStyle.outlined(), width=200, disabled=True)
    _assert_material_same_pixels(monkeypatch, nuiitivet_app, field)


def test_a_faded_text_field_keeps_supporting_text_wider_than_itself(
    monkeypatch: pytest.MonkeyPatch, nuiitivet_app: Any
) -> None:
    field = TextField("abc", supporting_text="A supporting line far wider than the field", width=120)
    _assert_material_same_pixels(monkeypatch, nuiitivet_app, field)


def test_a_faded_search_bar_keeps_a_placeholder_wider_than_itself(
    monkeypatch: pytest.MonkeyPatch, nuiitivet_app: Any
) -> None:
    bar = SearchBar(placeholder="Search every document, message and contact", width=160)
    _assert_material_same_pixels(monkeypatch, nuiitivet_app, bar)


def test_a_faded_slider_showing_its_value_bubble_keeps_an_unbounded_layer(
    monkeypatch: pytest.MonkeyPatch, nuiitivet_app: Any
) -> None:
    slider = HorizontalSlider(0.5, show_value_indicator=True, width=200)
    slider.state.dragging = True
    _assert_material_same_pixels(monkeypatch, nuiitivet_app, slider, bounded=False)


def test_a_fab_springing_past_full_size_cannot_say_its_reach() -> None:
    fab = Fab("add")
    assert fab._drawn_outsets() is not None
    fab._press_scale_x_anim.snap_to(1.02)
    assert fab._drawn_outsets() is None


def test_a_drawn_reach_rounds_what_passed_the_rect_outwards() -> None:
    widget = Box(width=Sizing.fixed(20), height=Sizing.fixed(20))
    reach = DrawnReach(widget, 10, 10, 20, 20)
    reach.add(8.5, 12, 30, 33.2)

    kept = reach.kept()
    assert kept[0] == (20, 20) and kept[2] == (2, 0, 0, 4)


def test_a_kept_reach_lapses_when_the_widget_invalidates() -> None:
    widget = Box(width=Sizing.fixed(20), height=Sizing.fixed(20))
    widget.layout(20, 20)
    widget.set_layout_rect(0, 0, 20, 20)
    kept = DrawnReach(widget, 0, 0, 20, 20).kept()
    assert drawn_outsets(widget, kept) == (0, 0, 0, 0)

    widget.invalidate()

    assert drawn_outsets(widget, kept) is None


def test_a_text_field_whose_label_moves_cannot_say_its_reach_until_it_paints(nuiitivet_app: Any) -> None:
    field = TextField("", label="Label", style=TextFieldStyle.outlined(), width=200)
    nuiitivet_app(Column([field], padding=40), size=(400, 240))
    assert field.layout_rect is not None
    _, _, width, height = field.layout_rect
    field.paint(MagicMock(), 0, 0, width, height)
    assert field._drawn_outsets() is not None

    field._label_progress.snap_to(1.0)

    assert field._drawn_outsets() is None


def test_a_rail_item_reaches_as_far_as_its_badge(nuiitivet_app: Any) -> None:
    from nuiitivet.material.navigation_rail import NavigationRail, RailItem
    from nuiitivet.observable.value import _StateValue

    rail = NavigationRail(children=[RailItem(icon="home", label="Home", large_badge=_StateValue("999+"))])
    nuiitivet_app(rail, size=(200, 400))
    button = rail._item_buttons[0]
    assert button._badge_widget is not None and button.layout_rect is not None
    width, height = button.layout_rect[2], button.layout_rect[3]
    # The badge's label measures its glyphs on its first paint.
    button.paint(MagicMock(), 0, 0, width, height)
    # Move the badge past the item's top right corner, as a wide badge on a narrow item lands.
    assert button._badge_rect is not None
    bx, by, bw, bh = button._badge_rect
    button._badge_rect = (width - bw // 2, -6, bw, bh)
    button._badge_widget.set_layout_rect(width - bw // 2, -6, bw, bh)

    bounds = subtree_paint_bounds(button, 0, 0, width, height)

    assert bounds is not None and bounds[1] <= -6 and bounds[2] >= width - bw // 2 + bw


def test_a_scrollbar_shorter_than_its_minimum_thumb_reaches_past_both_ends() -> None:
    from nuiitivet.scrolling import ScrollController
    from nuiitivet.widgets.scrollbar import VerticalScrollbar

    controller = ScrollController()
    controller._update_metrics(max_extent=200.0, viewport_size=200, content_size=400)
    bar = VerticalScrollbar(controller)
    bar.layout(8, 10)
    bar.set_layout_rect(0, 0, 8, 10)

    outsets = bar._drawn_outsets()

    assert outsets is not None
    spill = bar.min_thumb_length - 10
    assert outsets[1] >= spill and outsets[3] >= spill


def test_a_text_field_cannot_say_its_reach_after_its_text_changes(nuiitivet_app: Any) -> None:
    field = TextField("abc", label="Label", width=200)
    nuiitivet_app(Column([field], padding=40), size=(400, 240))
    assert field.layout_rect is not None
    _, _, width, height = field.layout_rect
    field.paint(MagicMock(), 0, 0, width, height)
    assert field._drawn_outsets() is not None

    field._editable.invalidate()

    assert field._drawn_outsets() is None
