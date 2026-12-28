"""A child whose width or height is fixed at 0 is 0 there: it fills nothing, draws nothing and takes no pointer."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple

import pytest

from nuiitivet.layout.container import Container
from nuiitivet.layout.deck import Deck
from nuiitivet.layout.grid import Grid, GridItem
from nuiitivet.layout.row import Row
from nuiitivet.layout.stack import Stack
from nuiitivet.material.buttons import Button, MaterialButtonBase
from nuiitivet.material.card import Card
from nuiitivet.material.styles.button_style import ButtonStyle
from nuiitivet.material.text import Text
from nuiitivet.modifiers.background import background
from nuiitivet.modifiers.clickable import clickable
from nuiitivet.observable import State
from nuiitivet.rendering.shadow import Shadow
from nuiitivet.testing import mount
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.box import Box

skia = pytest.importorskip("skia")

_W, _H = 100, 60
_RED = "#ff0000"

# Every container that places its child through LayoutEngine.compute_child_placement().
_HOLDERS: Dict[str, Callable[[Widget], Widget]] = {
    "container": lambda child: Container(child, width=_W, height=_H, alignment="center"),
    "box": lambda child: Box(child, width=_W, height=_H),
    "grid_item": lambda child: Grid(
        [GridItem(child, row=0, column=0, alignment="center")], rows=[_H], columns=[_W], width=_W, height=_H
    ),
    "card": lambda child: Card(child, width=_W, height=_H, alignment="center"),
    "button": lambda child: MaterialButtonBase(child, width=_W),
}


def _size(widget: Widget) -> Tuple[int, int]:
    rect = widget.layout_rect
    assert rect is not None
    return (rect[2], rect[3])


def _ink(root: Widget) -> Optional[Tuple[int, int, int, int]]:
    """The bounds of what ``root`` paints, or ``None`` for nothing."""
    surface = skia.Surface(_W, _H)
    canvas = surface.getCanvas()
    canvas.clear(0)
    root.paint(canvas, 0, 0, _W, _H)
    ys, xs = (surface.toarray()[..., 3] > 0).nonzero()
    if len(xs) == 0:
        return None
    return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)


def _hits(root: Widget) -> List[Tuple[int, int]]:
    return [(x, y) for x in range(0, _W, 2) for y in range(0, _H, 2) if root.hit_test(x, y) is not None]


@pytest.mark.parametrize("holder", sorted(_HOLDERS))
def test_a_child_fixed_at_zero_is_zero(holder: str) -> None:
    for width, height in ((0, 20), (20, 0), (0, 0)):
        child = Container(width=width, height=height)
        with mount(_HOLDERS[holder](child)) as host:
            host.layout(_W, _H)
            assert _size(child) == (width, height)


@pytest.mark.parametrize("holder", sorted(_HOLDERS))
def test_a_child_fixed_at_zero_on_one_axis_keeps_its_content_size_on_the_other(holder: str) -> None:
    narrow = Container(Container(width=8, height=12), width=0)
    with mount(_HOLDERS[holder](narrow)) as host:
        host.layout(_W, _H)
        assert _size(narrow) == (0, 12)
    flat = Container(Container(width=8, height=12), height=0)
    with mount(_HOLDERS[holder](flat)) as host:
        host.layout(_W, _H)
        assert _size(flat) == (8, 0)


@pytest.mark.parametrize("holder", sorted(_HOLDERS))
@pytest.mark.parametrize("axis", ["width", "height"])
def test_a_state_size_passes_through_zero(holder: str, axis: str) -> None:
    size: State[int] = State(10)
    kwargs: Dict[str, Any] = {"width": 6, "height": 6, axis: size}
    child = Container(**kwargs)
    index = 0 if axis == "width" else 1
    with mount(_HOLDERS[holder](child)) as host:
        host.layout(_W, _H)
        seen = [_size(child)[index]]
        for value in (0, 10):
            size.value = value
            host.settle()
            seen.append(_size(child)[index])
    assert seen == [10, 0, 10]


def test_a_width_that_rounds_down_to_zero_pixels_is_zero() -> None:
    child = Container(width=0.4, height=20)
    with mount(Container(child, width=_W, height=_H)) as host:
        host.layout(_W, _H)
        assert _size(child) == (0, 20)


def test_a_text_fixed_at_zero_is_zero_though_it_measures_its_padding() -> None:
    child = Text("Hello", width=0, padding=5)
    with mount(Container(child, width=_W, height=_H)) as host:
        host.layout(_W, _H)
        assert _size(child)[0] == 0


def test_a_modifier_around_the_child_keeps_the_zero() -> None:
    child = Container(width=0, height=20).modifier(background(_RED))
    with mount(Container(child, width=_W, height=_H)) as host:
        host.layout(_W, _H)
        assert _size(child) == (0, 20)


@pytest.mark.parametrize("holder", sorted(_HOLDERS))
@pytest.mark.parametrize("sizes", [{"width": None}, {"width": None, "height": None}])
def test_an_auto_child_that_measures_zero_fills(holder: str, sizes: Dict[str, Any]) -> None:
    child = Container(**sizes)
    root = _HOLDERS[holder](child)
    with mount(root) as host:
        host.layout(_W, _H)
        width, height = _size(child)
        filling = Container(width="wt", height="wt")
        with mount(_HOLDERS[holder](filling)) as other:
            other.layout(_W, _H)
            assert (width, height) == _size(filling)
        assert width > 0 and height > 0


def _overflowing() -> Widget:
    """A clickable of a size of its own, larger than a parent fixed at 0."""
    return Container(width=30, height=10).modifier(background(_RED) | clickable(lambda: None))


@pytest.mark.parametrize("holder", ["container", "box", "grid_item", "row"])
@pytest.mark.parametrize("width, height", [(0, 20), (20, 0)])
def test_a_child_fixed_at_zero_draws_nothing(holder: str, width: int, height: int) -> None:
    children = [
        Box(
            width=width,
            height=height,
            background_color=_RED,
            border_width=4,
            border_color=_RED,
            shadows=Shadow(_RED, 6.0, (0.0, 2.0), 3.0),
        ),
        Text("Hello", width=width, height=height),
    ]
    for child in children:
        root = Row([child], width=_W, height=_H, padding=20) if holder == "row" else _HOLDERS[holder](child)
        with mount(root) as host:
            host.layout(_W, _H)
            assert _size(child) == (width, height)
            assert _ink(root) is None


@pytest.mark.parametrize("holder", ["container", "box", "grid_item", "stack"])
@pytest.mark.parametrize("width, height", [(0, 20), (20, 0), (0, 0)])
def test_a_child_fixed_at_zero_takes_no_pointer_nor_does_its_content(holder: str, width: int, height: int) -> None:
    """The content was hit at the corner of the container, wherever the child sat."""
    child = Container(_overflowing(), width=width, height=height).modifier(clickable(lambda: None))
    root = Stack([child], width=_W, height=_H, alignment="center") if holder == "stack" else _HOLDERS[holder](child)
    with mount(root) as host:
        host.layout(_W, _H)
        assert _hits(root) == []


def test_a_label_squeezed_to_zero_by_its_button_is_still_painted() -> None:
    button = Button("Hi", width=20, style=ButtonStyle.text())
    root = Container(button, width=_W, height=_H)
    with mount(root) as host:
        host.layout(_W, _H)
        label = button.children[0]
        assert label.layout_rect is not None and label.layout_rect[2] == 0
        assert _ink(root) is not None


def test_a_text_fixed_at_zero_is_drawn_where_its_container_gives_it_room() -> None:
    """A Deck gives a page its whole content box, whatever the page's sizing."""
    root = Deck([Text("Hello", width=0)], index=0, width=_W, height=_H)
    with mount(root) as host:
        host.layout(_W, _H)
        assert _ink(root) is not None
