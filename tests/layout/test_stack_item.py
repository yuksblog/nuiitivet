"""StackItem places a Stack child at a point of the Stack, moved by an offset."""

from __future__ import annotations

from typing import List, Tuple

import pytest

from nuiitivet.input.codes import BUTTON_LEFT
from nuiitivet.input.pointer import PointerEvent
from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.layout.slot import Slot
from nuiitivet.layout.stack import Stack, StackItem
from nuiitivet.modifiers.background import background
from nuiitivet.modifiers.pointer_input import pointer_input
from nuiitivet.observable import State
from nuiitivet.testing import AppHarness
from nuiitivet.widgeting.widget import ComposableWidget, Widget


class _CountedBox(Container):
    """A fixed box that counts its layouts."""

    def __init__(self, width: int, height: int) -> None:
        super().__init__(width=width, height=height)
        self.layouts = 0

    def layout(self, width: int, height: int) -> None:
        self.layouts += 1
        super().layout(width, height)


def _laid_out(stack: Stack, width: int = 200, height: int = 100) -> Stack:
    stack.layout(width, height)
    return stack


def test_an_offset_tuple_moves_the_child_from_the_top_left() -> None:
    box = Container(width=30, height=20)
    item = StackItem(box, offset=(12, 7))
    _laid_out(Stack([item], width=200, height=100))

    assert item.layout_rect == (12, 7, 30, 20)
    assert box.layout_rect == (0, 0, 30, 20)


@pytest.mark.parametrize(
    ("target_anchor", "content_anchor", "expected"),
    [
        # The child's top-left on the Stack's top-left.
        ("top-left", "top-left", (0, 0)),
        # The child's centre on the Stack's centre.
        ("center", "center", (85, 40)),
        # The child's bottom-right on the Stack's bottom-right.
        ("bottom-right", "bottom-right", (170, 80)),
        # The child's centre on the Stack's top-left: it hangs over the edge.
        ("top-left", "center", (-15, -10)),
        # The child's top-left on the Stack's bottom-right: it lies wholly outside.
        ("bottom-right", "top-left", (200, 100)),
        # The child's top-right on the Stack's top-center.
        ("top-center", "top-right", (70, 0)),
        # The child's bottom-left on the Stack's center-right.
        ("center-right", "bottom-left", (200, 30)),
        # A (horizontal, vertical) tuple names a point as a string does.
        (("end", "start"), ("start", "end"), (200, -20)),
    ],
)
def test_the_content_anchor_goes_on_the_target_anchor(target_anchor, content_anchor, expected) -> None:
    item = StackItem(Container(width=30, height=20), target_anchor=target_anchor, content_anchor=content_anchor)
    _laid_out(Stack([item], width=200, height=100))

    assert item.layout_rect == (*expected, 30, 20)


@pytest.mark.parametrize(
    ("anchor", "expected"),
    [("top-left", (0, 0)), ("center", (85, 40)), ("bottom-right", (170, 80)), ("top-right", (170, 0))],
)
def test_an_omitted_content_anchor_is_the_target_anchor(anchor, expected) -> None:
    item = StackItem(Container(width=30, height=20), target_anchor=anchor)
    _laid_out(Stack([item], width=200, height=100))

    assert item.layout_rect == (*expected, 30, 20)


def test_the_offset_moves_the_child_from_the_anchored_point() -> None:
    item = StackItem(Container(width=30, height=20), target_anchor="bottom-right", offset=(-8, -8))
    _laid_out(Stack([item], width=200, height=100))

    assert item.layout_rect == (162, 72, 30, 20)


def test_the_anchors_are_inside_the_padding() -> None:
    top_left = StackItem(Container(width=30, height=20), offset=(5, 5))
    bottom_right = StackItem(Container(width=30, height=20), target_anchor="bottom-right")
    _laid_out(Stack([top_left, bottom_right], width=200, height=100, padding=(10, 20, 30, 40)))

    assert top_left.layout_rect == (15, 25, 30, 20)
    assert bottom_right.layout_rect == (140, 40, 30, 20)


def test_a_centred_item_lands_where_the_stack_alignment_puts_the_same_child() -> None:
    aligned = Container(width=31, height=21)
    _laid_out(Stack([aligned], alignment="center", width=200, height=100))
    item = StackItem(Container(width=31, height=21), target_anchor="center")
    _laid_out(Stack([item], width=200, height=100))

    assert item.layout_rect == aligned.layout_rect


def test_the_item_is_sized_as_its_child() -> None:
    fixed = StackItem(Container(width=30, height=20), target_anchor="center")
    filling = StackItem(Container(width="wt", height=20), target_anchor="bottom-left")
    _laid_out(Stack([fixed, filling], width=200, height=100))

    assert fixed.layout_rect == (85, 40, 30, 20)
    assert filling.layout_rect == (0, 80, 200, 20)


def test_the_offset_never_changes_the_stack_size() -> None:
    base = Container(width=120, height=80)
    near = Stack([base, StackItem(Container(width=30, height=20))])
    far = Stack([Container(width=120, height=80), StackItem(Container(width=30, height=20), offset=(500, 400))])

    assert far.preferred_size() == near.preferred_size() == (120, 80)


def test_a_child_that_is_not_a_stack_item_keeps_the_stack_alignment() -> None:
    plain = Container(width=10, height=10)
    item = StackItem(Container(width=10, height=10), offset=(3, 4))
    _laid_out(Stack([plain, item], alignment="bottom-right", width=100, height=100), 100, 100)

    assert plain.layout_rect == (90, 90, 10, 10)
    assert item.layout_rect == (3, 4, 10, 10)


def test_a_stack_item_outside_a_stack_is_laid_out_as_its_child() -> None:
    item = StackItem(Container(width=30, height=20), target_anchor="center", offset=(50, 50))
    column = Column([item])
    column.layout(200, 100)

    assert item.layout_rect == (0, 0, 30, 20)


def test_a_stack_item_from_the_builder_is_placed_at_its_point() -> None:
    points = [(10, 20), (60, 5)]
    stack = Stack.builder(
        points,
        lambda point, i: StackItem(Container(width=30, height=20), offset=point),
        width=200,
        height=100,
    )
    with AppHarness(Column([stack]), size=(200, 100)):
        provided = stack.children[0].provide_layout_children()
        assert [child.layout_rect for child in provided] == [(10, 20, 30, 20), (60, 5, 30, 20)]


def test_a_stack_item_from_the_builder_follows_its_state() -> None:
    positions = [State((10.0, 20.0)), State((60.0, 5.0))]
    stack = Stack.builder(
        positions,
        lambda position, i: StackItem(Container(width=30, height=20), offset=position),
        width=200,
        height=100,
    )
    with AppHarness(Column([stack]), size=(200, 100)) as app:
        positions[1].value = (100.0, 70.0)
        app.settle()

        provided = stack.children[0].provide_layout_children()
        assert [child.layout_rect for child in provided] == [(10, 20, 30, 20), (100, 70, 30, 20)]


class _Pin(ComposableWidget):
    """A widget of the app's own that places itself on a Stack."""

    def build(self) -> Widget:
        return StackItem(Container(width=30, height=20), target_anchor="center", offset=(0, 30))


def test_a_composable_widget_that_builds_a_stack_item_is_placed_by_it() -> None:
    pin = _Pin()
    stack = Stack([pin], width=200, height=100)
    with AppHarness(Column([stack]), size=(200, 100)):
        assert pin.layout_rect == (85, 70, 30, 20)


def test_a_stack_item_a_slot_builds_is_placed_at_its_point() -> None:
    value = State(0)
    slot = Slot(
        value,
        lambda _: StackItem(Container(width=30, height=20), target_anchor="bottom-right", offset=(-5, -5)),
        width=200,
        height=100,
    )
    with AppHarness(Column([slot]), size=(200, 100)):
        assert slot.child is not None
        assert slot.child.layout_rect == (165, 75, 30, 20)


class _Board(ComposableWidget):
    """A Stack of one card at a State's offset; counts its builds."""

    def __init__(self, position: State[Tuple[float, float]]) -> None:
        super().__init__()
        self.position = position
        self.builds = 0
        self.card = _CountedBox(40, 30)
        self.item: StackItem | None = None

    def build(self) -> Widget:
        self.builds += 1
        self.item = StackItem(self.card, offset=self.position)
        return Stack([self.item], width=200, height=100)


def test_a_state_write_moves_the_child_on_the_next_frame_without_a_rebuild() -> None:
    position = State((10.0, 10.0))
    board = _Board(position)
    with AppHarness(Column([board]), size=(200, 100)) as app:
        item = board.item
        assert item is not None
        assert item.layout_rect == (10, 10, 40, 30)
        builds, layouts = board.builds, board.card.layouts

        position.value = (70.0, 50.0)
        assert item.layout_rect == (10, 10, 40, 30)
        app.settle()

        assert item.layout_rect == (70, 50, 40, 30)
        assert board.item is item
        assert board.builds == builds
        # The card keeps its size, so nothing lays it out again.
        assert board.card.layouts == layouts


def test_a_state_followed_again_after_a_remount() -> None:
    position = State((0.0, 0.0))
    item = StackItem(Container(width=30, height=20), offset=position)
    stack = Stack([item], width=200, height=100)
    holder = Column([stack])
    with AppHarness(holder, size=(200, 100)) as app:
        holder.remove_child(stack)
        app.settle()
        holder.add_child(stack)
        app.settle()

        position.value = (40.0, 30.0)
        app.settle()
        assert item.layout_rect == (40, 30, 30, 20)


def test_a_press_reaches_the_child_where_it_is_placed() -> None:
    presses: List[Tuple[float, float]] = []
    position = State((10.0, 10.0))
    card = Container(width=40, height=30).modifier(
        pointer_input(on_press=lambda e: presses.append((e.local_x, e.local_y)), capture=False)
    )
    stack = Stack([StackItem(card, offset=position)], width=200, height=100)
    with AppHarness(Column([stack]), size=(200, 100)) as app:
        position.value = (120.0, 60.0)
        app.settle()

        app.click(x=20, y=15)
        assert presses == []
        app.click(x=130, y=65)
        assert presses == [(10.0, 5.0)]


def test_a_dragged_card_can_be_grabbed_again_where_it_is_drawn() -> None:
    position = State((10.0, 10.0))
    grab: List[Tuple[float, float, float, float]] = []

    def on_press(event: PointerEvent) -> None:
        grab[:] = [(event.x, event.y, *position.value)]

    def on_move(event: PointerEvent) -> None:
        if grab:
            x0, y0, ox, oy = grab[0]
            position.value = (ox + event.x - x0, oy + event.y - y0)

    def on_release(event: PointerEvent) -> None:
        grab.clear()

    card = Container(width=40, height=30).modifier(
        pointer_input(on_press=on_press, on_move=on_move, on_release=on_release)
    )
    stack = Stack([StackItem(card, offset=position)], width=200, height=100)
    with AppHarness(Column([stack]), size=(200, 100)) as app:
        window = app.window
        for start, end in (((20, 20), (80, 50)), ((90, 60), (150, 40))):
            window._dispatch_mouse_press(*start, button=BUTTON_LEFT)
            window._dispatch_mouse_motion(*end, buttons=1)
            window._dispatch_mouse_release(*end, button=BUTTON_LEFT)
            app.settle()

        assert position.value == (130.0, 20.0)


class _Shadowed(Container):
    """A box that draws 6 px past its rect on every side, as a shadow does."""

    def paint_outsets(self) -> Tuple[int, int, int, int]:
        return (6, 6, 6, 6)


def test_what_the_child_draws_past_its_rect_is_the_items() -> None:
    item = StackItem(_Shadowed(width=30, height=20))

    assert item.paint_outsets() == (6, 6, 6, 6)


def test_a_modifier_on_the_item_wraps_the_child_and_keeps_the_placement() -> None:
    presses: List[int] = []
    item = StackItem(Container(width=30, height=20), target_anchor="bottom-right", offset=(-8, -8)).modifier(
        background("#FF0000") | pointer_input(on_press=lambda e: presses.append(1), capture=False)
    )
    stack = Stack([item], width=200, height=100)
    with AppHarness(Column([stack]), size=(200, 100)) as app:
        assert isinstance(item, StackItem)
        assert item.layout_rect == (162, 72, 30, 20)

        app.click(x=170, y=80)
        assert presses == [1]
