"""The slide of an overlay entry by a fraction of its size: where each frame paints it, and what it logs."""

from __future__ import annotations

import logging
from typing import Any, Callable, List, Tuple

import pytest
import skia

from nuiitivet.common.logging_once import _clear_log_once_keys_for_tests
from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.material.buttons import Button
from nuiitivet.material.overlay import MaterialOverlay
from nuiitivet.material.sheet import BottomSheet, SideSheet
from nuiitivet.material.text import Text
from nuiitivet.material.transition_spec import MaterialTransitions
from nuiitivet.modifiers.key_shortcut import key_shortcut
from nuiitivet.modifiers.transform import opacity, scale, translate
from nuiitivet.observable import State
from nuiitivet.overlay.overlay_position import OverlayPosition
from nuiitivet.testing import AppHarness
from nuiitivet.widgeting.modifier import ModifierElement
from nuiitivet.widgeting.widget import ComposableWidget, Widget
from nuiitivet.widgets.box import Box

_WIDTH, _HEIGHT = 600, 400
_SIZE = (_WIDTH, _HEIGHT)

Show = Callable[[MaterialOverlay], object]


class _Form(ComposableWidget):
    """Content an app wrote: its button resolves its colours the first time it is measured."""

    def build(self) -> Widget:
        return Container(Column([Text("Name"), Button("Save")]), padding=20)


def _side(overlay: MaterialOverlay) -> object:
    return overlay.side_sheet(SideSheet(Text("text"), headline="Filters"))


def _bottom(overlay: MaterialOverlay) -> object:
    return overlay.bottom_sheet(BottomSheet(Text("text"), headline="Share"))


def _form(overlay: MaterialOverlay) -> object:
    return overlay.dialog(_Form(), transition=MaterialTransitions.bottom_sheet())


# --- The log ------------------------------------------------------------------------------


@pytest.mark.parametrize("opened_by", ["click", "state", "shortcut"])
@pytest.mark.parametrize("show", [_side, _bottom, _form])
async def test_content_that_slides_by_its_size_opens_without_a_warning(
    show: Show, opened_by: str, caplog: pytest.LogCaptureFixture
) -> None:
    _clear_log_once_keys_for_tests()

    def open_overlay() -> None:
        show(app.window.overlay)

    def ask() -> None:
        asked.value = True

    asked = State(False)
    page = Column(
        [Button("Open", on_click=open_overlay, key="click"), Button("Ask", on_click=ask, key="state")]
    ).modifier(key_shortcut("F2", on_trigger=open_overlay))
    subscription = asked.subscribe(lambda _: open_overlay())
    with caplog.at_level(logging.WARNING), AppHarness(page, size=_SIZE) as app:
        if opened_by == "shortcut":
            app.key("f2")
        else:
            app.click(key=opened_by)
        await app.idle()
        app.window._render_snapshot()
        assert len(app.open_overlays) == 1
    subscription.dispose()
    assert [record.getMessage() for record in caplog.records] == []


# --- Where a frame paints the content -------------------------------------------------------


class _RecordsPaint(Widget):
    """Records the window position and the size of each paint."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.painted: List[Tuple[float, float, int, int]] = []

    def paint(self, canvas: Any, x: int, y: int, width: int, height: int) -> None:
        matrix = canvas.getTotalMatrix()
        self.painted.append((matrix.getTranslateX() + x, matrix.getTranslateY() + y, width, height))
        super().paint(canvas, x, y, width, height)


class _SideSheet(_RecordsPaint, SideSheet):
    pass


class _BottomSheet(_RecordsPaint, BottomSheet):
    pass


class _Panel(_RecordsPaint, Container):
    pass


def _frame(app: AppHarness, content: _RecordsPaint) -> Tuple[float, float, int, int]:
    """Lay out and paint one frame; where ``content`` was painted in it."""
    app.window._render_snapshot(scale=1.0)
    return content.painted[-1]


@pytest.mark.parametrize("side, start", [("right", _WIDTH), ("left", -400)])
def test_the_first_frame_of_a_side_sheet_is_outside_its_edge(side: Any, start: int) -> None:
    sheet = _SideSheet(Text("text"), headline="Filters")
    with AppHarness(Column([]), size=_SIZE) as app:
        app.window.overlay.side_sheet(sheet, side=side)
        assert _frame(app, sheet) == (start, 0, 400, _HEIGHT)


@pytest.mark.parametrize("text", ["text", "word " * 150, "line\n" * 60], ids=["short", "wrapped", "taller-than-window"])
def test_the_first_frame_of_a_bottom_sheet_is_below_the_window(text: str) -> None:
    sheet = _BottomSheet(Text(text), headline="Share")
    with AppHarness(Column([]), size=_SIZE) as app:
        app.window.overlay.bottom_sheet(sheet)
        assert _frame(app, sheet)[1] == _HEIGHT


def test_the_first_frame_of_a_window_filling_dialog_is_below_the_window() -> None:
    panel = _Panel(Text("text"), width="wt", height="wt")
    with AppHarness(Column([]), size=_SIZE) as app:
        app.window.overlay.dialog(panel, transition=MaterialTransitions.bottom_sheet())
        assert _frame(app, panel) == (0, _HEIGHT, _WIDTH, _HEIGHT)


def test_the_slide_follows_content_whose_size_changes() -> None:
    height = State(100)
    panel = _Panel(width=200, height=height)
    with AppHarness(Column([]), size=_SIZE) as app:
        app.window.overlay.show(
            panel,
            position=OverlayPosition.aligned("bottom-center"),
            transition=MaterialTransitions.bottom_sheet(),
        )
        assert _frame(app, panel) == (200, _HEIGHT, 200, 100)
        # No step of the motion comes in between: the frame alone has the new size.
        height.value = 300
        assert _frame(app, panel) == (200, _HEIGHT, 200, 300)


# --- The content's own look -----------------------------------------------------------------


def _red_at(app: AppHarness, x: int, y: int) -> bool:
    # Named: an image's own byte order is BGRA on Linux.
    pixel = app.window._render_snapshot(scale=1.0).toarray(colorType=skia.kRGBA_8888_ColorType)[y, x]
    return [int(channel) for channel in pixel[:3]] == [255, 0, 0]


@pytest.mark.parametrize(
    "own, centre, right, corner",
    [
        (opacity(1.0), True, False, True),
        (opacity(0.5), False, False, False),
        (translate((100, 0)), False, True, False),
        (scale(0.2), True, False, False),
    ],
    ids=["none", "opacity", "translate", "scale"],
)
def test_an_entry_keeps_the_transform_its_content_carries(
    own: ModifierElement, centre: bool, right: bool, corner: bool
) -> None:
    content = Box(width=100, height=100, background_color="#FF0000").modifier(own)
    with AppHarness(Column([]), size=_SIZE) as app:
        app.window.overlay.show(content)
        assert (_red_at(app, 300, 200), _red_at(app, 430, 200), _red_at(app, 255, 155)) == (centre, right, corner)
