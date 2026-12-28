"""A widget that stands for another has the size and the alignment of that one, now and after each change.

The wrappers modifiers build, ``CrossAligned`` and ``ComposableWidget`` stand for the widget inside them.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple

import pytest

import nuiitivet.modifiers as modifiers
from nuiitivet.animation.motion import LinearMotion
from nuiitivet.animation.transition_definition import TransitionDefinition
from nuiitivet.animation.transition_pattern import FadePattern
from nuiitivet.input.cursor import MouseCursor
from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.layout.cross_aligned import CrossAligned
from nuiitivet.layout.row import Row
from nuiitivet.material.overlay import MaterialOverlay
from nuiitivet.observable import State
from nuiitivet.overlay.overlay import _PassthroughRectBox
from nuiitivet.rendering.padding import PaddingLike
from nuiitivet.rendering.shadow import Shadow
from nuiitivet.rendering.sizing import Sizing, SizingLike
from nuiitivet.testing import AppHarness, mount
from nuiitivet.widgeting.modifier import ModifierElement
from nuiitivet.widgeting.widget import ComposableWidget, Widget

skia = pytest.importorskip("skia")

_W, _H = 300, 60
_RED = "#ff0000"

Wrap = Callable[[Widget], Widget]

# Every modifier that wraps a widget which is neither a ``Box`` nor an interaction host.
_WRAPPING: Dict[str, Callable[[], ModifierElement]] = {
    "absorb_pointer": lambda: modifiers.absorb_pointer(),
    "background": lambda: modifiers.background(_RED),
    "block_focus_traversal": lambda: modifiers.block_focus_traversal(),
    "block_pointer": lambda: modifiers.block_pointer(),
    "border": lambda: modifiers.border(_RED, 0),
    "clickable": lambda: modifiers.clickable(lambda: None),
    "clip": lambda: modifiers.clip(),
    "context_menu": lambda: modifiers.context_menu(Container(), is_open=State(False)),
    "corner_radius": lambda: modifiers.corner_radius(4),
    "cursor": lambda: modifiers.cursor(MouseCursor.TEXT),
    "defer_pointer": lambda: modifiers.defer_pointer(),
    "drop_target": lambda: modifiers.drop_target(),
    "focusable": lambda: modifiers.focusable(),
    "hoverable": lambda: modifiers.hoverable(),
    "key_shortcut": lambda: modifiers.key_shortcut("A", on_trigger=lambda: None),
    "on_intent": lambda: modifiers.on_intent(str, lambda _intent: None),
    "opacity": lambda: modifiers.opacity(0.5),
    "passthrough_pointer": lambda: modifiers.passthrough_pointer(),
    "pointer_input": lambda: modifiers.pointer_input(on_press=lambda _event: None),
    "popup": lambda: modifiers.popup(Container()),
    "rotate": lambda: modifiers.rotate(10),
    "scale": lambda: modifiers.scale(0.5),
    "shadows": lambda: modifiers.shadows(Shadow(color="#000000", blur_radius=2)),
    "stick": lambda: modifiers.stick(Container(width=4, height=4)),
    "tooltip": lambda: modifiers.tooltip(Container()),
    "translate": lambda: modifiers.translate((1, 1)),
    "visible": lambda: modifiers.visible(True),
}
# The ones that change the widget they are given.
_IN_PLACE = {"on_mount", "on_size_changed", "on_unmount", "overlay_obstacle", "pop_guard", "semantics"}


def _with(make: Callable[[], ModifierElement]) -> Wrap:
    return lambda widget: widget.modifier(make())


def _faded(condition: bool = True) -> ModifierElement:
    fade = TransitionDefinition(motion=LinearMotion(0.1), pattern=FadePattern())
    return modifiers.visible(condition, transition=fade)


_WRAPS: Dict[str, Wrap] = {
    **{name: _with(make) for name, make in _WRAPPING.items()},
    "visible with a transition": _with(_faded),
    "background | clip": _with(lambda: modifiers.background(_RED) | modifiers.clip()),
    "background | opacity | clickable | tooltip": _with(
        lambda: modifiers.background(_RED)
        | modifiers.opacity(0.5)
        | modifiers.clickable(lambda: None)
        | modifiers.tooltip(Container())
    ),
    "visible | background": _with(lambda: modifiers.visible(True) | modifiers.background(_RED)),
    "CrossAligned": lambda widget: CrossAligned(widget, "center"),
    "the overlay's exempted rect": lambda widget: _PassthroughRectBox(widget, rect_provider=lambda: None),
}


def _each_wrap(*, but: str = "") -> pytest.MarkDecorator:
    names = [name for name in _WRAPS if name != but]
    return pytest.mark.parametrize("wrap", [_WRAPS[name] for name in names], ids=names)


_every_wrap = _each_wrap()
# It aligns its child itself.
_every_wrap_but_cross_aligned = _each_wrap(but="CrossAligned")


class _Built(ComposableWidget):
    """A widget that declares nothing: ``build()`` returns the content."""

    def __init__(self, content: Callable[[], Widget], *, padding: PaddingLike = 0) -> None:
        super().__init__(padding=padding)
        self._content = content

    def build(self) -> Widget:
        return self._content()


def _rect(widget: Widget) -> Tuple[int, int, int, int]:
    rect = widget.layout_rect
    assert rect is not None
    return rect


def _sized(child: Optional[Widget] = None, *, width: Any = 20, height: Any = 20) -> Container:
    return Container(child, width=width, height=height)


def _filler() -> Container:
    return Container(width=8, height=8)


def test_the_table_holds_every_modifier_that_wraps() -> None:
    assert set(_WRAPPING) | _IN_PLACE == set(modifiers.__all__)
    for name, make in _WRAPPING.items():
        widget = Container()
        assert widget.modifier(make()) is not widget, name


# --- The size follows -----------------------------------------------------------------------


@_every_wrap
@pytest.mark.parametrize("change", ["State", "assigned"])
@pytest.mark.parametrize("axis", ["width", "height"])
def test_a_later_size_reaches_the_outermost_wrapper_and_moves_the_next_widget(
    wrap: Wrap, axis: str, change: str
) -> None:
    size: State[int] = State(20)
    start: Any = size if change == "State" else 20
    widget = _sized(width=start) if axis == "width" else _sized(height=start)
    outer, following = wrap(widget), _filler()
    line: Widget = Row([outer, following]) if axis == "width" else Column([outer, following])
    index = 0 if axis == "width" else 1
    with mount(line) as host:
        host.layout(_W, _W)
        assert _rect(following)[index] == 20
        if change == "State":
            size.value = 122
        else:
            setattr(widget, f"{axis}_sizing", 122)
        host.settle()
        assert (_rect(outer)[2 + index], _rect(widget)[2 + index]) == (122, 122)
        assert _rect(following)[index] == 122


# The exempted rect only ever wraps a layer that fills the window, and measures nothing.
@_each_wrap(but="the overlay's exempted rect")
def test_a_change_between_fixed_weight_and_auto_is_followed(wrap: Wrap) -> None:
    size: State[SizingLike] = State(20)
    outer = wrap(_sized(_filler(), width=size, height=20))
    seen: List[int] = []
    with mount(Row([outer, _filler()])) as host:
        host.layout(_W, _H)
        for value in (20, "wt", "auto", 50):
            size.value = value
            host.settle()
            seen.append(_rect(outer)[2])
    assert seen == [20, _W - 8, 8, 50]


@_every_wrap
def test_a_wrapper_removed_and_added_again_has_the_size_of_now(wrap: Wrap) -> None:
    size: State[int] = State(20)
    outer = wrap(_sized(width=size, height=20))
    row = Row([outer])
    with mount(row) as host:
        host.layout(_W, _H)
        row.remove_child(outer)
        host.settle()
        size.value = 122
        row.add_child(outer)
        host.settle()
        assert _rect(outer)[2] == 122


def test_a_widget_wrapped_twice_gives_both_wrappers_its_size() -> None:
    widget = Container(width=20, height=20)
    first, second = widget.modifier(modifiers.opacity(0.5)), widget.modifier(modifiers.clip())
    widget.width_sizing = 122  # type: ignore[assignment]
    assert first.width_sizing == second.width_sizing == Sizing.fixed(122)


# --- A size on the wrapper itself -----------------------------------------------------------


@_every_wrap
@pytest.mark.parametrize("axis", ["width", "height"])
def test_a_size_written_on_the_wrapper_wins_until_none_is_written(wrap: Wrap, axis: str) -> None:
    size: State[int] = State(20)
    outer = wrap(_sized(width=size) if axis == "width" else _sized(height=size))
    index = 0 if axis == "width" else 1
    with mount(Row([outer])) as host:
        host.layout(_W, _W)
        setattr(outer, f"{axis}_sizing", 60)
        size.value = 122
        host.settle()
        assert _rect(outer)[2 + index] == 60
        setattr(outer, f"{axis}_sizing", None)
        host.settle()
        assert _rect(outer)[2 + index] == 122


@_every_wrap
def test_a_state_written_on_the_wrapper_wins(wrap: Wrap) -> None:
    inner: State[int] = State(20)
    own: State[int] = State(70)
    outer = wrap(_sized(width=inner, height=20))
    outer.width_sizing = own  # type: ignore[assignment]
    with mount(Row([outer])) as host:
        host.layout(_W, _H)
        inner.value = 122
        host.settle()
        assert _rect(outer)[2] == 70
        own.value = 90
        host.settle()
        assert _rect(outer)[2] == 90


@pytest.mark.parametrize("axis", ["width", "height"])
def test_a_size_the_wrapper_refuses_leaves_it_following_the_widget(axis: str) -> None:
    outer = _sized(width=20, height=20).modifier(modifiers.opacity(0.5))
    with pytest.raises(ValueError):
        setattr(outer, f"{axis}_sizing", -1)
    assert getattr(outer, f"{axis}_sizing") == Sizing.fixed(20)


def test_auto_written_on_the_wrapper_is_a_size_of_its_own() -> None:
    outer = Container(_filler(), width="wt", height=20).modifier(modifiers.opacity(0.5))
    outer.width_sizing = "auto"  # type: ignore[assignment]
    with mount(Row([outer])) as host:
        host.layout(_W, _H)
        assert _rect(outer)[2] == 8


@pytest.mark.parametrize("built", [False, True], ids=["Container", "ComposableWidget"])
def test_a_padding_written_on_the_wrapper_lies_around_a_fixed_size(built: bool) -> None:
    size: State[int] = State(40)
    inner = _sized(width=size, height=20)
    outer = (_Built(lambda: inner) if built else inner).modifier(modifiers.background(_RED))
    outer.padding = (5, 7, 3, 2)
    with mount(Row([outer])) as host:
        host.layout(_W, _H)
        assert (_rect(outer)[2:], _rect(inner)[2:]) == ((48, 29), (40, 20))
        size.value = 100
        host.settle()
        assert (_rect(outer)[2:], _rect(inner)[2:]) == ((108, 29), (100, 20))


# --- A padding of its own -------------------------------------------------------------------

_PADDED: Dict[str, Wrap] = {
    "ComposableWidget": lambda content: _Built(lambda: content, padding=5),
    "CrossAligned": lambda content: CrossAligned(content, "center", padding=5),
}
_every_padded = pytest.mark.parametrize("padded", list(_PADDED.values()), ids=list(_PADDED))
_HOLDERS: Dict[str, Wrap] = {
    "Row": lambda widget: Row([widget]),
    "Column": lambda widget: Column([widget]),
    "Container": lambda widget: Container(widget, width=_W, height=_H),
}
_every_holder = pytest.mark.parametrize("holder", list(_HOLDERS.values()), ids=list(_HOLDERS))


@_every_padded
@_every_holder
def test_a_padding_lies_around_a_content_of_a_fixed_size(holder: Wrap, padded: Wrap) -> None:
    content = _sized(width=50, height=20)
    outer = padded(content)
    with mount(holder(outer)) as host:
        host.layout(_W, _H)
        assert (_rect(outer)[2:], _rect(content)) == ((60, 30), (5, 5, 50, 20))


@_every_padded
@_every_holder
@pytest.mark.parametrize(
    ("fixed", "size"), [({"width": 50, "height": None}, (50, 8)), ({"width": None, "height": 20}, (8, 20))]
)
def test_a_padding_lies_around_a_content_fixed_on_one_axis(
    holder: Wrap, padded: Wrap, fixed: Dict[str, Optional[int]], size: Tuple[int, int]
) -> None:
    content = _sized(_filler(), **fixed)
    outer = padded(content)
    with mount(holder(outer)) as host:
        host.layout(_W, _H)
        assert (_rect(outer)[2:], _rect(content)[2:]) == ((size[0] + 10, size[1] + 10), size)


@_every_padded
@pytest.mark.parametrize("axis", ["width", "height"])
def test_a_padding_stays_around_a_fixed_size_that_changes(padded: Wrap, axis: str) -> None:
    size: State[int] = State(50)
    content = _sized(width=size) if axis == "width" else _sized(height=size)
    outer, following = padded(content), _filler()
    index = 0 if axis == "width" else 1
    seen: List[Tuple[int, int, int]] = []
    with mount(Row([outer, following]) if axis == "width" else Column([outer, following])) as host:
        host.layout(_W, _W)
        for value in (50, 100, 0):
            size.value = value
            host.settle()
            seen.append((_rect(outer)[2 + index], _rect(content)[2 + index], _rect(following)[index]))
    assert seen == [(60, 50, 60), (110, 100, 110), (10, 0, 10)]


@_every_padded
@pytest.mark.parametrize(("width", "sizes"), [("wt", (_W - 8, _W - 18)), ("auto", (18, 8))])
def test_a_padding_leaves_a_weight_and_an_auto_content_as_they_are(
    padded: Wrap, width: str, sizes: Tuple[int, int]
) -> None:
    content = _sized(_filler(), width=width, height="auto")
    outer = padded(content)
    with mount(Row([outer, _filler()], width=_W)) as host:
        host.layout(_W, _H)
        assert (_rect(outer)[2], _rect(content)[2]) == sizes
        assert (_rect(outer)[3], _rect(content)[3]) == (18, 8)


@_every_padded
def test_a_size_written_on_a_padded_widget_holds_the_padding(padded: Wrap) -> None:
    content = _sized(width=50, height=20)
    outer = padded(content)
    outer.width_sizing = 80  # type: ignore[assignment]
    with mount(Row([outer])) as host:
        host.layout(_W, _H)
        assert (_rect(outer)[2:], _rect(content)[2]) == ((80, 30), 70)
        outer.width_sizing = None  # type: ignore[assignment]
        host.settle()
        assert (_rect(outer)[2:], _rect(content)[2]) == ((60, 30), 50)


@_every_padded
@_every_wrap
def test_a_padded_widget_keeps_its_size_and_its_content_inside_a_wrapper(wrap: Wrap, padded: Wrap) -> None:
    content = _sized(width=50, height=20)
    widget = padded(content)
    outer = wrap(widget)
    with mount(Row([outer])) as host:
        host.layout(_W, _H)
        assert [_rect(each)[2:] for each in (outer, widget, content)] == [(60, 30), (60, 30), (50, 20)]


@_every_wrap
def test_a_padding_lies_around_a_wrapper_of_a_fixed_size(wrap: Wrap) -> None:
    content = _sized(width=50, height=20)
    outer = CrossAligned(wrap(content), "center", padding=5)
    with mount(Row([outer])) as host:
        host.layout(_W, _H)
        assert (_rect(outer)[2:], _rect(content)[2:]) == ((60, 30), (50, 20))


def test_the_paddings_of_nested_widgets_add_up() -> None:
    content = _sized(width=50, height=20)
    widget = _Built(lambda: content, padding=5)
    outer = CrossAligned(widget, "center", padding=(1, 2, 3, 4))
    with mount(Row([outer])) as host:
        host.layout(_W, _H)
        assert [_rect(each)[2:] for each in (outer, widget, content)] == [(64, 36), (60, 30), (50, 20)]


@_every_wrap
def test_a_padding_written_on_a_wrapper_never_stretches_the_widget(wrap: Wrap) -> None:
    content = _sized(width=40, height=20)
    outer = wrap(content)
    outer.padding = (5, 7, 3, 2)
    left, top, right, bottom = outer.padding
    with mount(Row([outer])) as host:
        host.layout(_W, _H)
        assert _rect(content)[2:] == (40, 20)
        assert _rect(outer)[2:] == (40 + left + right, 20 + top + bottom)


# --- What build() returns -------------------------------------------------------------------


@_every_wrap
def test_a_composable_that_builds_a_filling_widget_fills_inside_a_wrapper(wrap: Wrap) -> None:
    widget = _Built(lambda: Container(_filler(), width="wt", height=40))
    outer = wrap(widget)
    with mount(Column([outer], width="wt")) as host:
        host.layout(_W, _W)
        assert _rect(outer) == (0, 0, _W, 40)
        assert _rect(widget)[2:] == (_W, 40)


def test_a_rebuild_that_changes_the_size_reaches_the_wrapper() -> None:
    wide = False
    widget = _Built(lambda: Container(_filler(), width="wt" if wide else 50, height=20))
    outer = widget.modifier(modifiers.background(_RED) | modifiers.opacity(0.5))
    with mount(Row([outer])) as host:
        host.layout(_W, _H)
        assert _rect(outer)[2] == 50
        wide = True
        widget.rebuild()
        host.settle()
        assert _rect(outer)[2] == _W


def test_a_border_around_a_composable_lies_inside_the_size_it_builds() -> None:
    bordered = [
        widget.modifier(modifiers.border(_RED, 4))
        for widget in (_Built(lambda: Container(width=100, height=40)), Container(width=100, height=40))
    ]
    with mount(Column(bordered)) as host:
        host.layout(_W, _W)
        assert [_rect(outer)[2:] for outer in bordered] == [(100, 40), (100, 40)]


def test_a_dialog_fills_the_window_with_a_composable_that_builds_a_filling_widget() -> None:
    content = _Built(lambda: Container(_filler(), width="wt", height=40))
    with AppHarness(lambda: Container(), size=(_W, 200)) as app:
        overlay = app.window.overlay
        assert isinstance(overlay, MaterialOverlay)
        overlay.dialog(content)
        app.settle()
        assert _rect(content)[2:] == (_W, 40)


# --- The alignment --------------------------------------------------------------------------


@_every_wrap_but_cross_aligned
def test_the_alignment_of_a_cross_aligned_widget_reaches_through_a_wrapper(wrap: Wrap) -> None:
    outer = wrap(CrossAligned(Container(width=50, height=20), "end"))
    with mount(Column([outer], width=_W)) as host:
        host.layout(_W, _W)
        assert _rect(outer)[0] == _W - 50


@_every_wrap_but_cross_aligned
def test_the_alignment_build_returns_reaches_through_a_wrapper(wrap: Wrap) -> None:
    outer = wrap(_Built(lambda: CrossAligned(Container(width=50, height=20), "end")))
    with mount(Column([outer], width=_W)) as host:
        host.layout(_W, _W)
        assert _rect(outer)[0] == _W - 50


@_every_wrap
def test_a_layout_align_reaches_through_a_wrapper(wrap: Wrap) -> None:
    widget = Container(width=50, height=20)
    outer = wrap(widget)
    widget.layout_align = ("end", "end")
    with mount(Container(outer, width=_W, height=_H, alignment="top-left")) as host:
        host.layout(_W, _H)
        assert _rect(outer)[:2] == (_W - 50, _H - 20)


# --- What is painted ------------------------------------------------------------------------


def _red_width(root: Widget) -> int:
    """How many columns of ``root``'s picture hold red."""
    surface = skia.Surface(_W, _H)
    canvas = surface.getCanvas()
    canvas.clear(0)
    root.paint(canvas, 0, 0, _W, _H)
    pixels = surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)
    red = (pixels[..., 0] > 200) & (pixels[..., 1] < 60) & (pixels[..., 3] > 200)
    return int(red.any(axis=0).sum())


@pytest.mark.parametrize(
    "chain",
    [
        lambda: modifiers.background(_RED),
        lambda: modifiers.background(_RED) | modifiers.clip(),
        lambda: modifiers.background(_RED) | modifiers.clickable(lambda: None) | modifiers.tooltip(Container()),
        lambda: modifiers.visible(True) | modifiers.background(_RED),
    ],
    ids=["background", "background | clip", "background | clickable | tooltip", "visible | background"],
)
@pytest.mark.parametrize(
    "holder",
    [
        lambda bar: Container(bar, width=_W, height=_H, alignment="center-left"),
        lambda bar: Row([bar, _filler()], width=_W, height=_H),
    ],
    ids=["Container", "Row"],
)
def test_a_bar_grows_from_nothing_and_goes_away_again(holder: Wrap, chain: Callable[[], ModifierElement]) -> None:
    size: State[int] = State(0)
    root = holder(_sized(width=size, height=30).modifier(chain()))
    seen: List[int] = []
    with mount(root) as host:
        host.layout(_W, _H)
        for value in (0, 100, 0):
            size.value = value
            host.settle()
            seen.append(_red_width(root))
    assert seen == [0, 100, 0]
