"""ListGroup and ListItem: the MD3 expressive list."""

from __future__ import annotations

from typing import Any, Iterator, Optional

import pytest

from nuiitivet.layout.column import Column
from nuiitivet.layout.scrollable import VerticalScrollable
from nuiitivet.material import interactive_widget
from nuiitivet.material.buttons import Button, IconButton
from nuiitivet.material.lists import (
    ExpandableListItem,
    ListAvatar,
    ListGroup,
    ListImage,
    ListItem,
    MultiSelection,
    SingleSelection,
)
from nuiitivet.material.selection_controls import Checkbox, RadioButton, Switch
from nuiitivet.material.styles.list_item_style import ListItemStyle
from nuiitivet.material.styles.list_style import ListStyle
from nuiitivet.material.text import Text
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.material.theme.theme_data import MaterialThemeData
from nuiitivet.observable import State
from nuiitivet.testing import WidgetHost, mount
from nuiitivet.theme.theme import Theme
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.semantics import SemanticsRole, ToggleState

SIZE = (400, 400)
VIEW = 300
ROWS = 1000


def _rect(widget: Widget) -> tuple[int, int, int, int]:
    rect = widget.global_visual_rect
    assert rect is not None
    x, y, w, h = rect
    return (int(x), int(y), int(w), int(h))


def _click(app: Any, widget: Widget, *, dx: int = 8, dy: int = 8) -> None:
    x, y, _w, _h = _rect(widget)
    app.click(x=x + dx, y=y + dy)


def _texts(widget: Widget) -> dict[str, Text]:
    """Every Text below ``widget``, by what it shows."""
    found: dict[str, Text] = {}

    def walk(node: Widget) -> None:
        for child in node.children_snapshot():
            if isinstance(child, Text):
                found[str(child.label)] = child
            if isinstance(child, Widget):
                walk(child)

    walk(widget)
    return found


def _focused(items: list[ListItem]) -> list[int]:
    return [index for index, item in enumerate(items) if item.state.focused]


def _lazy(selection: Any = None) -> tuple[ListGroup, VerticalScrollable, dict[int, ListItem]]:
    """A thousand-row lazy list in a viewport, with the items it has built so far by row.

    Without a selection each row is an action item.
    """
    built: dict[int, ListItem] = {}
    on_click = None if selection is not None else (lambda: None)

    def build(row: int, _index: int) -> ListItem:
        built[row] = ListItem(f"Row {row}", value=row, on_click=on_click)
        return built[row]

    group = ListGroup.lazy(list(range(ROWS)), build, selection=selection)
    return group, VerticalScrollable(group, width=VIEW, height=VIEW, key="rows"), built


def _offset(scroller: VerticalScrollable) -> float:
    return float(scroller.scroll_metrics()["offset"])


# --- Height and alignment ------------------------------------------------------


@pytest.mark.parametrize(
    ("kwargs", "height"),
    [
        ({}, 56),
        ({"supporting_text": "one line"}, 72),
        ({"overline": "over"}, 72),
        ({"supporting_text": "two lines", "supporting_lines": 2}, 88),
        ({"overline": "over", "supporting_text": "one line"}, 88),
        ({"leading_avatar": "AB"}, 56),
        ({"leading_image": ListImage(None)}, 72),
        ({"leading_image": ListImage(None, kind="video")}, 72),
        ({"leading_image": ListImage(None, kind="large_video")}, 88),
    ],
)
def test_the_declared_content_decides_the_item_height(nuiitivet_app: Any, kwargs: dict, height: int) -> None:
    item = ListItem("Label", **kwargs)
    nuiitivet_app(ListGroup([item]), size=SIZE)

    assert _rect(item)[3] == height


@pytest.mark.parametrize("width", [120, 400, 900])
def test_a_long_text_is_cut_instead_of_raising_the_item(nuiitivet_app: Any, width: int) -> None:
    item = ListItem("Label " * 40, supporting_text="Supporting " * 40, supporting_lines=2)
    nuiitivet_app(ListGroup([item]), size=(width, 400))

    assert _rect(item)[2:] == (width, 88)


def test_content_is_centred_below_88_and_top_aligned_from_88(nuiitivet_app: Any) -> None:
    short = ListItem("Short", supporting_text="one line")
    tall = ListItem("Tall", supporting_text="two lines", supporting_lines=2)
    nuiitivet_app(ListGroup([short, tall]), size=SIZE)

    # 72 tall, 24 + 20 of text: 14 above.
    assert _rect(_texts(short)["Short"])[1] - _rect(short)[1] == 14
    # 88 tall: the top space, whatever the text leaves below.
    assert _rect(_texts(tall)["Tall"])[1] - _rect(tall)[1] == 10


# --- Colours -------------------------------------------------------------------


def test_each_state_resolves_through_a_theme_role(nuiitivet_app: Any) -> None:
    plain = ListItem("Plain", value="plain")
    picked = ListItem("Picked", value="picked")
    off = ListItem("Off", value="off", disabled=True)
    picked_off = ListItem("Picked off", value="picked_off", disabled=True)
    selection = MultiSelection(frozenset({"picked", "picked_off"}))
    nuiitivet_app(ListGroup([plain, picked, off, picked_off], selection=selection), size=SIZE)

    assert plain.bgcolor == ColorRole.SURFACE
    assert _texts(plain)["Plain"].style.color == ColorRole.ON_SURFACE
    assert picked.bgcolor == ColorRole.SECONDARY_CONTAINER
    assert _texts(picked)["Picked"].style.color == ColorRole.ON_SECONDARY_CONTAINER
    assert off.bgcolor == ColorRole.SURFACE
    assert _texts(off)["Off"].style.color == (ColorRole.ON_SURFACE, 0.38)
    assert picked_off.bgcolor == (ColorRole.ON_SURFACE, 0.38)


def test_hover_and_keyboard_focus_layer_the_item(nuiitivet_app: Any) -> None:
    items = [ListItem("A", on_click=lambda: None), ListItem("B", on_click=lambda: None)]
    app = nuiitivet_app(ListGroup(items), size=SIZE)

    x, y, _w, _h = _rect(items[0])
    app.hover(x=x + 8, y=y + 8)
    assert items[0]._get_active_state_layer_opacity() == 0.08
    assert items[0].state_layer_color == ColorRole.ON_SURFACE

    app.key("tab")
    app.key("down")
    assert items[1]._get_active_state_layer_opacity() == 0.1


_HOSTS: list[WidgetHost] = []


@pytest.fixture(autouse=True)
def _close_hosts() -> Iterator[None]:
    try:
        yield
    finally:
        while _HOSTS:
            _HOSTS.pop().close()


def _theme_with(style: ListStyle) -> Theme:
    return Theme(mode="light", extensions=[MaterialThemeData(roles={}, _list_style=style)])


def test_the_list_follows_the_themes_list_style() -> None:
    item = ListItem("Label")
    group = ListGroup([item, ListItem("Other")])
    host = mount(group, theme=_theme_with(ListStyle.segmented().copy_with(container_color=ColorRole.TERTIARY)))
    _HOSTS.append(host)
    host.layout(400, 400)

    assert group.style.gap == 2
    assert item.bgcolor == ColorRole.TERTIARY

    host.theme_manager.set_theme(_theme_with(ListStyle.standard()))
    host.layout(400, 400)

    assert group.style.gap == 0
    assert item.bgcolor == ColorRole.SURFACE


def test_a_style_given_to_the_list_wins_over_the_theme() -> None:
    item = ListItem("Label")
    group = ListGroup([item], style=ListStyle.standard().copy_with(container_color=ColorRole.PRIMARY))
    host = mount(group, theme=_theme_with(ListStyle.segmented()))
    _HOSTS.append(host)
    host.layout(400, 400)

    assert item.bgcolor == ColorRole.PRIMARY


# --- An item's own colours -----------------------------------------------------

ERROR_ICON = ListItemStyle(leading_icon_color=ColorRole.ERROR)


def _icon_colors(item: ListItem) -> dict[str, Any]:
    """The colour each icon of ``item`` is painted in, by side."""
    return {side: icon.style.color for icon, side in item._icon_widgets}


def test_an_items_colour_stays_through_hover_and_selection(nuiitivet_app: Any) -> None:
    chosen: State[Optional[str]] = State(None)
    plain = ListItem("Crop", leading_icon="crop", trailing_icon="chevron_right", value="crop")
    problem = ListItem("Mask", leading_icon="warning", trailing_icon="chevron_right", value="mask", style=ERROR_ICON)
    app = nuiitivet_app(ListGroup([plain, problem], selection=SingleSelection(chosen, control=None)), size=SIZE)
    list_colour = ColorRole.ON_SURFACE_VARIANT

    # Only the leading icon of the one item takes the colour.
    assert _icon_colors(problem) == {"leading": ColorRole.ERROR, "trailing": list_colour}
    assert _icon_colors(plain) == {"leading": list_colour, "trailing": list_colour}

    x, y, _w, _h = _rect(problem)
    app.hover(x=x + 8, y=y + 8)
    assert problem.state.hovered
    assert _icon_colors(problem) == {"leading": ColorRole.ERROR, "trailing": list_colour}

    chosen.value = "mask"
    app.settle()
    # Selected and hovered: the list's selected-active colour, but not for the item's own.
    assert _icon_colors(problem) == {"leading": ColorRole.ERROR, "trailing": ColorRole.ON_SURFACE}

    px, py, _pw, _ph = _rect(plain)
    app.hover(x=px + 8, y=py + 8)
    assert not problem.state.hovered
    assert _icon_colors(problem) == {"leading": ColorRole.ERROR, "trailing": ColorRole.ON_SECONDARY_CONTAINER}
    # The texts keep the list's selected colour.
    assert _texts(problem)["Mask"].style.color == ColorRole.ON_SECONDARY_CONTAINER
    assert _icon_colors(plain) == {"leading": list_colour, "trailing": list_colour}


def test_a_trailing_colour_leaves_the_leading_icon_to_the_list(nuiitivet_app: Any) -> None:
    item = ListItem(
        "Sync",
        leading_icon="cloud",
        trailing_icon="error",
        value="sync",
        style=ListItemStyle(trailing_icon_color=ColorRole.TERTIARY),
    )
    nuiitivet_app(ListGroup([item], selection=SingleSelection("sync", control=None)), size=SIZE)

    assert _icon_colors(item) == {"leading": ColorRole.ON_SECONDARY_CONTAINER, "trailing": ColorRole.TERTIARY}


def test_a_disabled_item_paints_its_icons_in_the_disabled_colour(nuiitivet_app: Any) -> None:
    style = ListItemStyle(leading_icon_color=ColorRole.ERROR, trailing_icon_color=ColorRole.ERROR)
    off = ListItem("Off", leading_icon="warning", trailing_icon="info", value="off", disabled=True, style=style)
    picked_off = ListItem(
        "Picked off", leading_icon="warning", trailing_icon="info", value="picked", disabled=True, style=style
    )
    nuiitivet_app(ListGroup([off, picked_off], selection=SingleSelection("picked", control=None)), size=SIZE)

    faded = (ColorRole.ON_SURFACE, 0.38)
    assert picked_off.bgcolor == faded
    assert _icon_colors(off) == {"leading": faded, "trailing": faded}
    assert _icon_colors(picked_off) == {"leading": faded, "trailing": faded}


def test_a_colour_for_a_part_the_item_lacks_is_ignored(nuiitivet_app: Any) -> None:
    style = ListItemStyle(leading_icon_color=ColorRole.ERROR, trailing_icon_color=ColorRole.ERROR)
    icon_only = ListItem("Icon", leading_icon="star", style=style)
    avatar = ListItem("Avatar", leading_avatar="AB", style=style)
    texts = ListItem("Texts", trailing_text="1.2.3", style=style)
    nuiitivet_app(ListGroup([icon_only, avatar, texts]), size=SIZE)

    assert _icon_colors(icon_only) == {"leading": ColorRole.ERROR}
    assert _icon_colors(avatar) == {}
    assert _texts(texts)["1.2.3"].style.color == ColorRole.ON_SURFACE_VARIANT


def test_the_item_follows_a_state_of_its_style_without_a_rebuild(nuiitivet_app: Any) -> None:
    out_of_order = State(False)
    item = ListItem(
        "Mask",
        leading_icon="warning",
        on_click=lambda: None,
        style=out_of_order.map(lambda bad: ERROR_ICON if bad else None),
    )
    app = nuiitivet_app(ListGroup([item]), size=SIZE)
    icon = item._icon_widgets[0][0]
    assert _icon_colors(item) == {"leading": ColorRole.ON_SURFACE_VARIANT}

    out_of_order.value = True
    app.settle()
    assert _icon_colors(item) == {"leading": ColorRole.ERROR}
    # Colours only: the same icon, repainted.
    assert item._icon_widgets[0][0] is icon

    out_of_order.value = False
    app.settle()
    assert _icon_colors(item) == {"leading": ColorRole.ON_SURFACE_VARIANT}


def test_the_item_follows_its_style_state_after_a_remount(nuiitivet_app: Any) -> None:
    style: State[Optional[ListItemStyle]] = State(None)
    item = ListItem("Mask", leading_icon="warning", style=style)
    group = ListGroup([item])
    holder = Column([group])
    app = nuiitivet_app(holder, size=SIZE)

    holder.remove_child(group)
    app.settle()
    style.value = ERROR_ICON
    holder.add_child(group)
    app.settle()
    assert _icon_colors(item) == {"leading": ColorRole.ERROR}

    style.value = None
    app.settle()
    assert _icon_colors(item) == {"leading": ColorRole.ON_SURFACE_VARIANT}


def test_an_expandable_items_colour_reaches_its_row_and_not_its_chevron_or_items(nuiitivet_app: Any) -> None:
    child = ListItem("Board", leading_icon="edit")
    parent = ExpandableListItem("Supplies", [child], leading_icon="warning", expanded=True, style=ERROR_ICON)
    nuiitivet_app(ListGroup([parent]), size=SIZE)

    assert _icon_colors(parent._header) == {"leading": ColorRole.ERROR}
    assert parent._header._chevron.style.color == ColorRole.ON_SURFACE  # type: ignore[union-attr]
    assert _icon_colors(child) == {"leading": ColorRole.ON_SURFACE_VARIANT}


# --- Focus indicator ---------------------------------------------------------


def test_the_focus_indicator_is_drawn_inside_the_item(nuiitivet_app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    item = ListItem("Label", on_click=lambda: None)
    nuiitivet_app(ListGroup([item]), size=SIZE)
    drawn: list[tuple[Any, list[float]]] = []

    def record(canvas: Any, rect: Any, radii: list[float], paint: Any) -> None:
        drawn.append((rect, radii))

    monkeypatch.setattr(interactive_widget, "draw_round_rect", record)

    item.draw_focus_indicator(None, 0, 0, 400, 56)

    rect, radii = drawn[0]
    # A 3dp stroke centred 1.5dp inside the edge covers the 3dp band inside the item.
    assert (rect.left(), rect.top(), rect.right(), rect.bottom()) == (1.5, 1.5, 398.5, 54.5)
    assert radii == [14.5] * 4
    assert item.paint_outsets() == (0, 0, 0, 0)


# --- Corners -----------------------------------------------------------------


def test_the_outer_corners_sit_at_the_lists_ends(nuiitivet_app: Any) -> None:
    items = [ListItem(f"Item {index}") for index in range(3)]
    nuiitivet_app(ListGroup(items), size=SIZE)

    assert items[0].corner_radius == (16.0, 16.0, 4.0, 4.0)
    assert items[1].corner_radius == (4.0, 4.0, 4.0, 4.0)
    assert items[2].corner_radius == (4.0, 4.0, 16.0, 16.0)


def test_a_single_item_takes_all_four_outer_corners(nuiitivet_app: Any) -> None:
    item = ListItem("Only")
    nuiitivet_app(ListGroup([item]), size=SIZE)

    assert item.corner_radius == (16.0, 16.0, 16.0, 16.0)


def test_hover_press_focus_and_selection_each_have_their_shape(nuiitivet_app: Any) -> None:
    items = [ListItem(f"Item {index}", value=index) for index in range(3)]
    app = nuiitivet_app(ListGroup(items, selection=SingleSelection[int]()), size=SIZE)
    middle = items[1]
    x, y, _w, _h = _rect(middle)

    app.hover(x=x + 8, y=y + 8)
    assert middle._corner_anim.target == (12.0, 12.0, 12.0, 12.0)

    app.click(x=x + 8, y=y + 8)
    assert middle.state.selected
    assert middle._corner_anim.target == (16.0, 16.0, 16.0, 16.0)

    app.key("tab")
    app.key("down")
    assert items[2].state.focused
    assert items[2]._corner_anim.target == (16.0, 16.0, 16.0, 16.0)


@pytest.mark.asyncio
async def test_the_corner_change_animates(nuiitivet_app: Any) -> None:
    items = [ListItem(f"Item {index}", on_click=lambda: None) for index in range(3)]
    app = nuiitivet_app(ListGroup(items), size=SIZE)
    middle = items[1]
    x, y, _w, _h = _rect(middle)

    app.hover(x=x + 8, y=y + 8)

    assert middle.corner_radius == (4.0, 4.0, 4.0, 4.0)
    await app.wait_for(lambda: middle.corner_radius != (4.0, 4.0, 4.0, 4.0))
    await app.wait_for(lambda: all(abs(radius - 12.0) < 0.01 for radius in middle._corner_anim.value))


def test_the_outer_corners_follow_the_lists_ends_in_a_scrolled_lazy_list(nuiitivet_app: Any) -> None:
    group, scroller, built = _lazy()
    app = nuiitivet_app(scroller, size=(VIEW, VIEW))
    assert built[0].corner_radius == (16.0, 16.0, 4.0, 4.0)

    scroller.scroll_to(20 * 56)
    app.settle()

    # The item at the viewport's top edge is no end of the list.
    assert built[20].corner_radius == (4.0, 4.0, 4.0, 4.0)

    scroller.scroll_to_end()
    app.settle()

    assert built[ROWS - 1].corner_radius == (4.0, 4.0, 16.0, 16.0)


# --- Style -------------------------------------------------------------------


def test_a_segmented_list_shows_the_gap_and_no_dividers(nuiitivet_app: Any) -> None:
    items = [ListItem(f"Item {index}") for index in range(3)]
    nuiitivet_app(ListGroup(items, style=ListStyle.segmented()), size=SIZE)

    assert [_rect(item)[1] for item in items] == [0, 58, 116]
    assert all(item.paint_outsets() == (0, 0, 0, 0) for item in items)


class _Canvas:
    """A canvas that keeps the rects drawn on it."""

    def __init__(self) -> None:
        self.rects: list[tuple[float, float, float, float]] = []

    def drawRect(self, rect: Any, paint: Any) -> None:
        self.rects.append((rect.left(), rect.top(), rect.width(), rect.height()))

    def __getattr__(self, name: str) -> Any:
        return lambda *args, **kwargs: None


@pytest.mark.parametrize(("dividers", "line"), [("full", (0.0, 56.0, 400.0, 1.0)), ("inset", (16.0, 56.0, 368.0, 1.0))])
def test_a_divider_runs_in_the_gap_between_two_items(nuiitivet_app: Any, dividers: Any, line: tuple) -> None:
    items = [ListItem(f"Item {index}") for index in range(2)]
    nuiitivet_app(ListGroup(items, style=ListStyle.standard(dividers)), size=SIZE)

    assert [_rect(item)[1] for item in items] == [0, 57]
    first, last = _Canvas(), _Canvas()
    items[0].paint(first, 0, 0, 400, 56)
    items[1].paint(last, 0, 57, 400, 56)

    assert line in first.rects
    assert items[0].paint_outsets() == (0, 0, 0, 1)
    # No divider below the last item.
    assert not [rect for rect in last.rects if rect[3] == 1.0]
    assert items[1].paint_outsets() == (0, 0, 0, 0)


def test_a_standard_list_has_no_dividers_by_default(nuiitivet_app: Any) -> None:
    items = [ListItem(f"Item {index}") for index in range(2)]
    nuiitivet_app(ListGroup(items), size=SIZE)

    assert [_rect(item)[1] for item in items] == [0, 56]
    assert items[0].paint_outsets() == (0, 0, 0, 0)


def test_dividers_set_on_a_style_directly_get_their_room(nuiitivet_app: Any) -> None:
    items = [ListItem(f"Item {index}") for index in range(2)]
    nuiitivet_app(ListGroup(items, style=ListStyle(dividers="inset")), size=SIZE)

    assert [_rect(item)[1] for item in items] == [0, 57]
    assert items[0].paint_outsets() == (0, 0, 0, 1)


def test_a_divider_in_a_wider_gap_keeps_its_height(nuiitivet_app: Any) -> None:
    items = [ListItem(f"Item {index}") for index in range(2)]
    nuiitivet_app(ListGroup(items, style=ListStyle.segmented().copy_with(dividers="full")), size=SIZE)

    assert [_rect(item)[1] for item in items] == [0, 58]
    assert items[0].paint_outsets() == (0, 0, 0, 1)


def test_the_list_follows_a_state_of_its_style(nuiitivet_app: Any) -> None:
    style: State[Optional[ListStyle]] = State(None)
    items = [ListItem(f"Item {index}", leading_icon="star") for index in range(2)]
    app = nuiitivet_app(ListGroup(items, style=style), size=SIZE)
    assert [_rect(item)[1] for item in items] == [0, 56]

    style.value = ListStyle.segmented().copy_with(icon_color=ColorRole.TERTIARY)
    app.settle()
    assert [_rect(item)[1] for item in items] == [0, 58]
    assert _icon_colors(items[0]) == {"leading": ColorRole.TERTIARY}

    # None: the theme's list style again.
    style.value = None
    app.settle()
    assert [_rect(item)[1] for item in items] == [0, 56]
    assert _icon_colors(items[0]) == {"leading": ColorRole.ON_SURFACE_VARIANT}


def test_the_list_follows_its_style_state_after_a_remount(nuiitivet_app: Any) -> None:
    style: State[Optional[ListStyle]] = State(ListStyle.standard())
    items = [ListItem(f"Item {index}") for index in range(2)]
    group = ListGroup(items, style=style)
    holder = Column([group])
    app = nuiitivet_app(holder, size=SIZE)

    holder.remove_child(group)
    app.settle()
    style.value = ListStyle.segmented()
    holder.add_child(group)
    app.settle()
    assert [_rect(item)[1] for item in items] == [0, 58]

    style.value = ListStyle.standard()
    app.settle()
    assert [_rect(item)[1] for item in items] == [0, 56]


# --- Selection ---------------------------------------------------------------


def test_a_click_selects_one_item_and_its_radio_button_shows_it(nuiitivet_app: Any) -> None:
    picked: State[Optional[str]] = State(None)
    changes: list[Optional[str]] = []
    items = [ListItem(name, value=name) for name in ("a", "b", "c")]
    group = ListGroup(items, selection=SingleSelection(picked, on_change=changes.append))
    app = nuiitivet_app(group, size=SIZE)

    _click(app, items[1])

    assert picked.value == "b"
    assert changes == ["b"]
    assert [item.state.selected for item in items] == [False, True, False]
    assert isinstance(items[1]._control, RadioButton)
    assert [item._control.value for item in items] == [False, True, False]  # type: ignore[union-attr]

    _click(app, items[1])

    assert picked.value == "b"
    assert changes == ["b"]


def test_a_read_only_state_is_shown_and_never_written(nuiitivet_app: Any) -> None:
    source: State[Optional[str]] = State("a")
    changes: list[Optional[str]] = []
    items = [ListItem(name, value=name) for name in ("a", "b")]
    selection = SingleSelection(source.map(lambda value: value), on_change=changes.append)  # type: ignore[arg-type]
    app = nuiitivet_app(ListGroup(items, selection=selection), size=SIZE)

    _click(app, items[1])

    assert source.value == "a"
    assert changes == ["b"]
    assert [item.state.selected for item in items] == [True, False]


def test_a_click_toggles_an_item_of_a_multi_selection(nuiitivet_app: Any) -> None:
    checked: State[frozenset[str]] = State(frozenset({"a"}))
    changes: list[frozenset[str]] = []
    items = [ListItem(name, value=name) for name in ("a", "b")]
    group = ListGroup(items, selection=MultiSelection(checked, on_change=changes.append, side="leading"))
    app = nuiitivet_app(group, size=SIZE)
    assert isinstance(items[0]._control, Checkbox)
    assert [item._control.value for item in items] == [True, False]  # type: ignore[union-attr]

    _click(app, items[1], dx=200)
    _click(app, items[0], dx=200)

    assert checked.value == frozenset({"b"})
    assert changes == [frozenset({"a", "b"}), frozenset({"b"})]
    assert [item._control.value for item in items] == [False, True]  # type: ignore[union-attr]


def test_a_click_on_the_control_itself_selects_the_item(nuiitivet_app: Any) -> None:
    items = [ListItem(name, value=name) for name in ("a", "b")]
    group = ListGroup(items, selection=MultiSelection[str](control="switch"))
    app = nuiitivet_app(group, size=SIZE)
    control = items[1]._control
    assert isinstance(control, Switch)
    x, y, w, h = _rect(control)

    app.click(x=x + w // 2, y=y + h // 2)

    assert group.value == frozenset({"b"})
    assert control.value is True
    assert not control.state.focused


def test_the_selection_is_the_lists_value(nuiitivet_app: Any) -> None:
    items = [ListItem(name, value=name) for name in ("a", "b")]
    changes: list[Optional[str]] = []
    group = ListGroup(items, selection=SingleSelection[str](on_change=changes.append))
    nuiitivet_app(group, size=SIZE)
    assert group.value is None

    group.value = "b"

    assert items[1].state.selected
    assert changes == []
    assert not hasattr(ListGroup([ListItem("x")]), "value")


def test_a_multi_selection_assigned_through_the_list_stays_a_frozenset(nuiitivet_app: Any) -> None:
    items = [ListItem(name, value=name) for name in ("a", "b")]
    group = ListGroup(items, selection=MultiSelection[str]())
    nuiitivet_app(group, size=SIZE)

    group.value = {"a"}

    assert group.value == frozenset({"a"})
    assert isinstance(group.value, frozenset)
    assert [item.state.selected for item in items] == [True, False]


def test_the_items_follow_the_selection_state_after_a_remount(nuiitivet_app: Any) -> None:
    picked: State[Optional[str]] = State("a")
    items = [ListItem(name, value=name) for name in ("a", "b")]
    group = ListGroup(items, selection=SingleSelection(picked))
    holder = Column([group])
    app = nuiitivet_app(holder, size=SIZE)

    holder.remove_child(group)
    app.settle()
    picked.value = "b"
    holder.add_child(group)
    app.settle()

    assert [item.state.selected for item in items] == [False, True]

    picked.value = "a"
    app.settle()

    assert [item.state.selected for item in items] == [True, False]


def test_an_item_without_on_click_takes_no_input(nuiitivet_app: Any) -> None:
    clicks: list[str] = []
    version = ListItem("Version", trailing_text="1.2.3")
    wifi = ListItem("Wi-Fi", on_click=lambda: clicks.append("wifi"))
    app = nuiitivet_app(ListGroup([version, wifi]), size=SIZE)
    x, y, _w, _h = _rect(version)

    app.hover(x=x + 8, y=y + 8)
    app.click(x=x + 8, y=y + 8)

    assert clicks == []
    assert not version.state.focused
    assert version._get_active_state_layer_opacity() == 0.0
    assert version._corner_anim.target == (16.0, 16.0, 4.0, 4.0)


def test_a_single_select_list_shows_its_selection_on_its_radios(nuiitivet_app: Any) -> None:
    items = [ListItem(name, value=name) for name in ("a", "b")]
    group = ListGroup(items, selection=SingleSelection("a"))
    nuiitivet_app(group, size=SIZE)

    marks = [item._control for item in items]
    assert all(isinstance(mark, RadioButton) for mark in marks)
    assert [mark.value for mark in marks] == [True, False]  # type: ignore[union-attr]


def test_a_disabled_item_disables_its_actions_and_gives_them_back(nuiitivet_app: Any) -> None:
    off = State(True)
    clicks: list[str] = []
    edit = IconButton("edit", on_click=lambda: clicks.append("edit"))
    locked = IconButton("lock", disabled=True)
    item = ListItem("A", on_click=lambda: clicks.append("a"), actions=[edit, locked], disabled=off)
    app = nuiitivet_app(ListGroup([item]), size=SIZE)
    assert (edit.disabled, locked.disabled) == (True, True)

    off.value = False
    app.settle()

    assert (edit.disabled, locked.disabled) == (False, True)
    x, y, w, h = _rect(edit)
    app.click(x=x + w // 2, y=y + h // 2)
    assert clicks == ["edit"]


# --- Selection with no control -----------------------------------------------


def test_a_selection_with_no_control_shows_the_selected_item_by_its_colours(nuiitivet_app: Any) -> None:
    picked: State[Optional[str]] = State("a")
    items = [ListItem(name, value=name) for name in ("a", "b")]
    app = nuiitivet_app(ListGroup(items, selection=SingleSelection(picked, control=None)), size=SIZE)
    assert [item._control for item in items] == [None, None]
    assert items[0].bgcolor == ColorRole.SECONDARY_CONTAINER
    assert _texts(items[0])["a"].style.color == ColorRole.ON_SECONDARY_CONTAINER

    _click(app, items[1])

    assert picked.value == "b"
    assert [item.state.selected for item in items] == [False, True]
    assert [item.bgcolor for item in items] == [ColorRole.SURFACE, ColorRole.SECONDARY_CONTAINER]


def test_a_selection_with_no_control_leaves_the_label_the_width_of_a_plain_list(nuiitivet_app: Any) -> None:
    label = "Alpha " * 20
    chosen = ListItem(label, value="a")
    plain = ListItem(label, on_click=lambda: None)
    radio = ListItem(label, value="a")
    nuiitivet_app(
        Column(
            [
                ListGroup([chosen], selection=SingleSelection[str](control=None), width=160),
                ListGroup([plain], width=160),
                ListGroup([radio], selection=SingleSelection[str](side="leading"), width=160),
            ]
        ),
        size=SIZE,
    )

    width = _rect(_texts(plain)[label])[2]
    assert _rect(_texts(chosen)[label])[2] == width
    assert _rect(_texts(radio)[label])[2] < width


def test_a_selection_with_no_control_leaves_both_sides_to_the_item(nuiitivet_app: Any) -> None:
    item = ListItem("Crop", value="crop", leading_icon="crop", trailing_text="(12)")
    nuiitivet_app(ListGroup([item], selection=SingleSelection("crop", control=None)), size=SIZE)

    assert "(12)" in _texts(item)
    assert len(item._icon_widgets) == 1


def test_a_selection_with_no_control_keeps_the_keys_of_a_radio_group(nuiitivet_app: Any) -> None:
    items = [ListItem(name, value=name) for name in ("a", "b", "c")]
    group = ListGroup(items, selection=SingleSelection("c", control=None))
    app = nuiitivet_app(group, size=SIZE)

    app.key("tab")
    assert _focused(items) == [2]

    app.key("down")
    assert _focused(items) == [0]
    assert group.value == "c"

    app.key("space")
    assert group.value == "a"


def test_a_selection_with_no_control_is_a_radio_group_to_a_screen_reader(nuiitivet_app: Any) -> None:
    items = [ListItem(name, value=name) for name in ("a", "b")]
    app = nuiitivet_app(ListGroup(items, selection=SingleSelection("a", control=None)), size=SIZE)

    assert _said(app) == [
        (SemanticsRole.RADIO_BUTTON, "a", ToggleState.ON),
        (SemanticsRole.RADIO_BUTTON, "b", ToggleState.OFF),
        (SemanticsRole.RADIO_GROUP, None, None),
    ]


def test_a_single_selection_refuses_a_control_it_cannot_draw_and_a_side_with_none() -> None:
    with pytest.raises(ValueError, match="control must be one of"):
        SingleSelection[str](control="checkbox")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="side is not allowed with control=None"):
        SingleSelection[str](control=None, side="leading")

    assert SingleSelection[str]().side == "trailing"
    assert SingleSelection[str](control=None).side is None


# --- Keyboard ----------------------------------------------------------------


def test_tab_lands_on_the_selected_item(nuiitivet_app: Any) -> None:
    items = [ListItem(name, value=name) for name in ("a", "b", "c")]
    app = nuiitivet_app(ListGroup(items, selection=SingleSelection("c")), size=SIZE)

    app.key("tab")

    assert _focused(items) == [2]


def test_tab_lands_on_the_first_item_that_takes_input(nuiitivet_app: Any) -> None:
    items = [
        ListItem("Version"),
        ListItem("Off", on_click=lambda: None, disabled=True),
        ListItem("Wi-Fi", on_click=lambda: None),
    ]
    app = nuiitivet_app(ListGroup(items), size=SIZE)

    app.key("tab")

    assert _focused(items) == [2]


def test_the_list_is_one_tab_stop(nuiitivet_app: Any) -> None:
    before = Button("Before")
    after = Button("After")
    items = [ListItem(name, on_click=lambda: None) for name in ("a", "b")]
    app = nuiitivet_app(Column([before, ListGroup(items), after]), size=SIZE)

    app.key("tab")
    app.key("tab")
    assert _focused(items) == [0]

    app.key("tab")
    assert after.state.focused


def test_a_list_of_items_that_take_no_input_is_no_tab_stop(nuiitivet_app: Any) -> None:
    after = Button("After")
    app = nuiitivet_app(Column([ListGroup([ListItem("Version")]), after]), size=SIZE)

    app.key("tab")

    assert after.state.focused


def test_a_lazy_list_of_rows_that_take_no_input_is_no_tab_stop(nuiitivet_app: Any) -> None:
    after = Button("After")
    group = ListGroup.lazy(list(range(ROWS)), lambda row, _index: ListItem(f"Row {row}"))
    scroller = VerticalScrollable(group, width=VIEW, height=200)
    app = nuiitivet_app(Column([scroller, after]), size=(VIEW, VIEW))

    app.key("tab")

    assert after.state.focused
    assert _offset(scroller) == 0.0


def test_the_item_is_found_by_its_label(nuiitivet_app: Any) -> None:
    clicks: list[str] = []
    items = [ListItem("Wi-Fi", supporting_text="Home", on_click=lambda: clicks.append("wifi")), ListItem("Version")]
    app = nuiitivet_app(ListGroup(items), size=SIZE)

    app.click(label="Wi-Fi")

    assert clicks == ["wifi"]


def test_the_list_becomes_a_tab_stop_when_its_items_are_enabled(nuiitivet_app: Any) -> None:
    busy = State(True)
    after = Button("After")
    items = [ListItem(name, on_click=lambda: None, disabled=busy) for name in ("a", "b")]
    app = nuiitivet_app(Column([ListGroup(items), after]), size=SIZE)
    app.key("tab")
    assert after.state.focused

    busy.value = False
    app.settle()
    app.key("tab")

    assert _focused(items) == [0]


def test_down_after_the_focused_row_is_removed_lands_on_the_row_that_took_its_place(nuiitivet_app: Any) -> None:
    names = State(["a", "b", "c", "d", "e"])
    built: dict[str, ListItem] = {}

    def build(name: str, _index: int) -> ListItem:
        built[name] = ListItem(name, on_click=lambda: None)
        return built[name]

    group = ListGroup.builder(names, build, key_fn=lambda name, _index: name)
    app = nuiitivet_app(group, size=SIZE)
    app.key("tab")
    app.key("down")
    app.key("down")
    assert built["c"].state.focused

    names.value = ["a", "b", "d", "e"]
    app.settle()
    app.key("down")

    assert built["d"].state.focused


@pytest.mark.parametrize(("forward", "backward"), [("down", "up"), ("right", "left")])
def test_the_arrow_keys_wrap_and_skip_what_takes_no_input(nuiitivet_app: Any, forward: str, backward: str) -> None:
    items = [
        ListItem("A", on_click=lambda: None),
        ListItem("Version"),
        ListItem("Off", on_click=lambda: None, disabled=True),
        ListItem("B", on_click=lambda: None),
    ]
    app = nuiitivet_app(ListGroup(items), size=SIZE)
    app.key("tab")

    app.key(forward)
    assert _focused(items) == [3]
    app.key(forward)
    assert _focused(items) == [0]
    app.key(backward)
    assert _focused(items) == [3]


def test_space_and_enter_click_the_focused_item(nuiitivet_app: Any) -> None:
    clicks: list[str] = []
    items = [ListItem(name, on_click=lambda name=name: clicks.append(name)) for name in ("a", "b")]
    app = nuiitivet_app(ListGroup(items), size=SIZE)

    app.key("tab")
    app.key("space")
    app.key("down")
    app.key("enter")

    assert clicks == ["a", "b"]


def test_moving_the_focus_leaves_the_selection(nuiitivet_app: Any) -> None:
    items = [ListItem(name, value=name) for name in ("a", "b")]
    group = ListGroup(items, selection=SingleSelection("a"))
    app = nuiitivet_app(group, size=SIZE)

    app.key("tab")
    app.key("down")
    assert _focused(items) == [1]
    assert group.value == "a"

    app.key("space")
    assert group.value == "b"


def test_the_arrow_keys_step_through_the_item_and_each_action(nuiitivet_app: Any) -> None:
    clicks: list[str] = []
    edit = IconButton("edit", on_click=lambda: clicks.append("edit"))
    delete = IconButton("delete", on_click=lambda: clicks.append("delete"))
    items = [
        ListItem("A", on_click=lambda: clicks.append("a"), actions=[edit, delete]),
        ListItem("B", on_click=lambda: clicks.append("b")),
    ]
    app = nuiitivet_app(ListGroup(items), size=SIZE)

    app.key("tab")
    app.key("down")
    assert edit.state.focused
    app.key("enter")
    app.key("down")
    assert delete.state.focused
    app.key("down")
    assert _focused(items) == [1]
    app.key("up")
    assert delete.state.focused

    assert clicks == ["edit"]


def test_an_action_takes_the_items_height_as_its_target(nuiitivet_app: Any) -> None:
    clicks: list[str] = []
    edit = IconButton("edit", on_click=lambda: clicks.append("edit"))
    item = ListItem("A", supporting_text="two", on_click=lambda: clicks.append("a"), actions=[edit])
    app = nuiitivet_app(ListGroup([item]), size=SIZE)
    x, y, w, h = _rect(edit)
    assert h == 72

    app.click(x=x + w // 2, y=y + 2)
    app.click(x=x - 20, y=y + 2)

    assert clicks == ["edit", "a"]


# --- Lazy list -----------------------------------------------------------------


def test_the_arrow_keys_wrap_across_items_a_lazy_list_has_not_built(nuiitivet_app: Any) -> None:
    group, scroller, built = _lazy()
    app = nuiitivet_app(scroller, size=(VIEW, VIEW))
    app.key("tab")
    assert built[0].state.focused

    app.key("up")

    assert built[ROWS - 1].state.focused
    assert _offset(scroller) == ROWS * 56 - VIEW

    app.key("down")

    assert built[0].state.focused
    assert _offset(scroller) == 0.0


def test_the_arrow_keys_wrap_in_a_lazy_list_no_scrollable_holds(nuiitivet_app: Any) -> None:
    built: dict[int, ListItem] = {}

    def build(row: int, _index: int) -> ListItem:
        built[row] = ListItem(f"Row {row}", on_click=lambda: None)
        return built[row]

    group = ListGroup.lazy(list(range(ROWS)), build, height=200)
    app = nuiitivet_app(group, size=(VIEW, VIEW))
    app.key("tab")
    assert built[0].state.focused

    app.key("up")

    # The rows outside the list's rect are never built: the wrap lands on the last row that is.
    last = max(row for row, item in built.items() if item.state.focused)
    assert last > 0

    app.key("down")

    assert built[0].state.focused


def test_an_arrow_key_resumes_from_the_item_the_wheel_scrolled_away(nuiitivet_app: Any) -> None:
    group, scroller, built = _lazy(MultiSelection[int]())
    app = nuiitivet_app(scroller, size=(VIEW, VIEW))
    app.key("tab")
    app.key("down")
    app.key("down")
    assert built[2].state.focused

    app.scroll(key="rows", dy=1000)
    assert _offset(scroller) == 1000 * 20
    assert not built[2].state.focused
    # The far scroll moved nothing back: the list holds the focus where the wheel left it.
    assert group._focus_node.state.focused

    app.key("down")

    assert built[3].state.focused
    assert _rect(built[3])[1] == 0


def test_tab_enters_a_lazy_list_at_the_selected_item_when_it_is_built(nuiitivet_app: Any) -> None:
    group, scroller, built = _lazy(SingleSelection(3))
    app = nuiitivet_app(scroller, size=(VIEW, VIEW))

    app.key("tab")

    assert built[3].state.focused


def test_tab_enters_a_lazy_list_at_the_first_item_in_view_otherwise(nuiitivet_app: Any) -> None:
    group, scroller, built = _lazy(SingleSelection(3))
    app = nuiitivet_app(scroller, size=(VIEW, VIEW))
    scroller.scroll_to(500 * 56)
    app.settle()

    app.key("tab")

    assert built[500].state.focused
    assert _offset(scroller) == 500 * 56


# --- Runtime checks ------------------------------------------------------------


def test_more_than_one_leading_element_is_refused() -> None:
    with pytest.raises(TypeError, match="leading_icon and leading_avatar"):
        ListItem("A", leading_icon="wifi", leading_avatar="AB")
    with pytest.raises(TypeError, match="leading_avatar and leading_image"):
        ListItem("A", leading_avatar=ListAvatar(None), leading_image=ListImage(None))


def test_more_than_three_actions_are_refused() -> None:
    with pytest.raises(ValueError, match="actions holds at most 3, got 4"):
        ListItem("A", actions=[IconButton("edit") for _ in range(4)])


@pytest.mark.parametrize(
    ("kwargs", "side", "message"),
    [
        ({"value": "a", "on_click": lambda: None}, "trailing", "ListItem.on_click"),
        ({"value": "a", "actions": [IconButton("edit")]}, "trailing", "ListItem.actions"),
        ({}, "trailing", "ListItem.value is required"),
        ({"value": "a", "trailing_text": "1"}, "trailing", "ListItem.trailing_text"),
        ({"value": "a", "trailing_icon": "wifi"}, "trailing", "ListItem.trailing_icon"),
        ({"value": "a", "leading_icon": "wifi"}, "leading", "ListItem.leading_icon"),
        ({"value": "a", "leading_avatar": "AB"}, "leading", "ListItem.leading_avatar"),
        ({"value": "a", "leading_image": ListImage(None)}, "leading", "ListItem.leading_image"),
    ],
)
def test_a_selection_list_refuses_what_it_cannot_take(kwargs: dict, side: Any, message: str) -> None:
    with pytest.raises(TypeError, match=message):
        ListGroup([ListItem("A", **kwargs)], selection=SingleSelection[str](side=side))


def test_a_multi_selection_refuses_a_value_it_cannot_hold() -> None:
    with pytest.raises(TypeError, match="ListItem.value must be hashable in a list with a MultiSelection, got list"):
        ListGroup([ListItem("A", value=["x"])], selection=MultiSelection[Any]())

    ListGroup([ListItem("A", value=["x"])], selection=SingleSelection[Any]())


def test_an_item_keeps_the_side_the_control_does_not_take() -> None:
    ListGroup([ListItem("A", value="a", leading_icon="wifi")], selection=SingleSelection[str]())
    ListGroup([ListItem("A", value="a", trailing_text="1")], selection=SingleSelection[str](side="leading"))


def test_a_builder_is_held_to_the_same_checks(nuiitivet_app: Any, caplog: pytest.LogCaptureFixture) -> None:
    group = ListGroup.builder(["a"], lambda name, _i: ListItem(name), selection=SingleSelection[str]())

    nuiitivet_app(group, size=SIZE, callback_errors="off")

    # A builder that raises is logged and its row left out, as in every builder.
    assert "ListItem.value is required" in caplog.text
    assert group._column.list_items() == []


def test_an_entry_that_is_no_list_item_is_refused() -> None:
    with pytest.raises(TypeError, match="ListGroup takes ListItem or ExpandableListItem, got Text"):
        ListGroup([Text("A")])  # type: ignore[list-item]


def test_a_list_item_outside_a_list_group_is_refused() -> None:
    with pytest.raises(TypeError, match="ListItem must be placed in a ListGroup"):
        with mount(Column([ListItem("A")])) as host:
            host.layout(400, 400)


# --- Expandable item -----------------------------------------------------------


def _expandable(*, clickable: bool = False, **kwargs: Any) -> tuple[ExpandableListItem, list[ListItem]]:
    """A parent row "Supplies" with two items, and the items.

    ``clickable`` gives each item an ``on_click``, for a list without a selection.
    """
    on_click = (lambda: None) if clickable else None
    children = [
        ListItem("Board", value="board", on_click=on_click),
        ListItem("Markers", value="markers", on_click=on_click),
    ]
    return ExpandableListItem("Supplies", children, **kwargs), children


def test_a_click_opens_and_closes_the_row_in_place(nuiitivet_app: Any) -> None:
    parent, children = _expandable()
    before, after = ListItem("Before"), ListItem("After")
    group = ListGroup([before, parent, after])
    app = nuiitivet_app(group, size=SIZE)
    header = parent._header
    assert group._column.list_items() == [before, header, after]

    _click(app, header)

    assert parent.expanded
    assert group._column.list_items() == [before, header, *children, after]
    assert header._openness.target == 1.0

    # The same spot as the first item behind the closed clip: the click is the row's.
    _click(app, header)

    assert not parent.expanded
    assert header._openness.target == 0.0


def test_space_and_enter_open_and_close_the_row(nuiitivet_app: Any) -> None:
    parent, _children = _expandable()
    app = nuiitivet_app(ListGroup([parent]), size=SIZE)

    app.key("tab")
    assert parent._header.state.focused
    app.key("space")
    assert parent.expanded
    app.key("enter")
    assert not parent.expanded


def test_the_open_state_is_written_back_and_reported(nuiitivet_app: Any) -> None:
    opened = State(False)
    changes: list[bool] = []
    parent, _children = _expandable(expanded=opened, on_expanded_change=changes.append)
    app = nuiitivet_app(ListGroup([parent]), size=SIZE)

    _click(app, parent._header)
    assert (opened.value, parent.expanded, changes) == (True, True, [True])

    opened.value = False
    app.settle()
    assert (parent.expanded, changes) == (False, [True])

    parent.expanded = True
    assert (opened.value, changes) == (True, [True])


def test_a_read_only_open_state_is_shown_and_never_written(nuiitivet_app: Any) -> None:
    source = State(False)
    changes: list[bool] = []
    parent, _children = _expandable(
        expanded=source.map(lambda value: value), on_expanded_change=changes.append  # type: ignore[arg-type]
    )
    app = nuiitivet_app(ListGroup([parent]), size=SIZE)

    _click(app, parent._header)

    assert (source.value, parent.expanded, changes) == (False, False, [True])
    with pytest.raises(TypeError, match="read-only State"):
        parent.expanded = True


def test_the_arrow_keys_skip_the_items_of_a_closed_row(nuiitivet_app: Any) -> None:
    parent, children = _expandable(clickable=True)
    before = ListItem("Before", on_click=lambda: None)
    after = ListItem("After", on_click=lambda: None)
    rows = [before, parent._header, *children, after]
    app = nuiitivet_app(ListGroup([before, parent, after]), size=SIZE)

    app.key("tab")
    app.key("down")
    app.key("down")
    assert _focused(rows) == [4]

    parent.expanded = True
    app.settle()
    app.key("up")
    assert _focused(rows) == [3]
    app.key("up")
    app.key("up")
    assert _focused(rows) == [1]


def test_closing_the_row_moves_an_items_focus_to_it(nuiitivet_app: Any) -> None:
    opened = State(True)
    parent, children = _expandable(expanded=opened)
    app = nuiitivet_app(ListGroup([parent], selection=SingleSelection[str]()), size=SIZE)
    app.key("tab")
    app.key("down")
    app.key("down")
    assert children[1].state.focused

    opened.value = False
    app.settle()

    assert parent._header.state.focused
    assert parent._header.should_show_focus_ring


def test_the_items_of_a_row_are_selected_and_the_row_never_is(nuiitivet_app: Any) -> None:
    parent, children = _expandable(expanded=True)
    plain = ListItem("Plain", value="plain")
    group = ListGroup([plain, parent], selection=SingleSelection[str]())
    app = nuiitivet_app(group, size=SIZE)

    _click(app, children[0])
    assert group.value == "board"
    assert children[0].state.selected

    _click(app, parent._header)
    assert group.value == "board"
    assert not parent._header.state.selected
    assert parent._header._control is None
    assert isinstance(children[0]._control, RadioButton)


def test_an_item_of_a_closed_row_follows_the_selection(nuiitivet_app: Any) -> None:
    parent, children = _expandable()
    group = ListGroup([parent], selection=SingleSelection[str]())
    nuiitivet_app(group, size=SIZE)

    group.value = "markers"

    assert children[1].state.selected
    assert children[1]._control.value is True  # type: ignore[union-attr]


def test_an_open_row_and_its_items_stand_as_a_list_of_their_own(nuiitivet_app: Any) -> None:
    parent, children = _expandable(expanded=True)
    before, after = ListItem("Before"), ListItem("After")
    style = ListStyle.standard("full").copy_with(expanded_container_color=ColorRole.SURFACE_CONTAINER)
    nuiitivet_app(ListGroup([before, parent, after], style=style), size=SIZE)
    header = parent._header

    # Outer corners at the two ends of the open row, a gap between its rows.
    assert header.corner_radius == (16.0, 16.0, 4.0, 4.0)
    assert children[0].corner_radius == (4.0, 4.0, 4.0, 4.0)
    assert children[1].corner_radius == (4.0, 4.0, 16.0, 16.0)
    assert _rect(children[0])[1] - (_rect(header)[1] + _rect(header)[3]) == 2
    assert _rect(children[1])[1] - (_rect(children[0])[1] + _rect(children[0])[3]) == 2
    # The list's dividers run around the open row, not inside it: its own is below its last item.
    assert [item.paint_outsets()[3] for item in (before, header, children[0], children[1], after)] == [1, 0, 0, 0, 0]
    assert parent.paint_outsets() == (0, 0, 0, 1)
    assert [item.bgcolor for item in (before, header, children[0], after)] == [
        ColorRole.SURFACE,
        ColorRole.SURFACE_CONTAINER,
        ColorRole.SURFACE_CONTAINER,
        ColorRole.SURFACE,
    ]


def test_the_divider_below_an_open_row_is_drawn_outside_the_clip_of_its_items(nuiitivet_app: Any) -> None:
    parent, children = _expandable(expanded=True)
    nuiitivet_app(ListGroup([parent, ListItem("After")], style=ListStyle.standard("full")), size=SIZE)
    x, y, width, height = _rect(parent)
    canvas = _Canvas()

    from nuiitivet.material.lists import _paint_divider

    _paint_divider(parent, canvas, parent._style, x, y, width, height)

    assert canvas.rects == [(0.0, float(height), 400.0, 1.0)]
    assert height == 56 + 2 + 56 + 2 + 56


def test_an_open_row_without_items_still_looks_open(nuiitivet_app: Any) -> None:
    parent = ExpandableListItem("Empty", [], expanded=True)
    style = ListStyle.standard().copy_with(expanded_container_color=ColorRole.SURFACE_CONTAINER)
    nuiitivet_app(ListGroup([parent], style=style), size=SIZE)

    assert parent._header.bgcolor == ColorRole.SURFACE_CONTAINER


def test_the_row_is_not_selected_by_a_selection_that_holds_none(nuiitivet_app: Any) -> None:
    parent, _children = _expandable()
    selection = MultiSelection(State(frozenset({None})))  # type: ignore[arg-type]
    nuiitivet_app(ListGroup([parent], selection=selection), size=SIZE)

    assert not parent._header.state.selected
    assert parent._header.bgcolor == ColorRole.SURFACE


def test_a_key_in_the_frame_of_the_opening_meets_the_new_rows(nuiitivet_app: Any) -> None:
    parent, children = _expandable(clickable=True)
    after = ListItem("After", on_click=lambda: None)
    group = ListGroup([parent, after])
    app = nuiitivet_app(group, size=SIZE)
    app.key("tab")
    assert parent._header.state.focused

    # No layout between the two: the open state alone has to re-place the rows.
    parent.expanded = True
    group.on_key_event("down")

    assert children[0].state.focused


def test_an_item_of_a_closing_row_takes_no_click(nuiitivet_app: Any) -> None:
    clicks: list[str] = []
    child = ListItem("Board", on_click=lambda: clicks.append("board"))
    parent = ExpandableListItem("Supplies", [child], expanded=True)
    app = nuiitivet_app(ListGroup([parent]), size=SIZE)
    x, y, _w, _h = _rect(child)

    # Closed, and still on screen while the items shrink away.
    parent.expanded = False
    app.click(x=x + 8, y=y + 8)

    assert clicks == []
    assert not child.state.focused


def test_a_disabled_row_that_closes_hands_an_items_focus_to_the_list(nuiitivet_app: Any) -> None:
    opened = State(True)
    parent, children = _expandable(clickable=True, expanded=opened, disabled=True)
    group = ListGroup([parent])
    app = nuiitivet_app(group, size=SIZE)
    app.key("tab")
    assert children[0].state.focused

    opened.value = False
    app.settle()

    assert not children[0].state.focused
    assert group._focus_node.state.focused


def test_a_new_place_in_an_ordinary_list_is_taken_at_once(nuiitivet_app: Any) -> None:
    names = State(["a", "b", "c"])
    built: dict[str, ListItem] = {}

    def build(name: str, _index: int) -> ListItem:
        built[name] = ListItem(name)
        return built[name]

    app = nuiitivet_app(ListGroup.builder(names, build, key_fn=lambda name, _index: name), size=SIZE)
    assert built["b"].corner_radius == (4.0, 4.0, 4.0, 4.0)

    names.value = ["b", "c"]
    app.settle()

    # No morph: only a parent that opens or closes animates a row's corners.
    assert built["b"].corner_radius == (16.0, 16.0, 4.0, 4.0)


def test_a_closed_row_takes_the_corners_of_its_place_in_the_list(nuiitivet_app: Any) -> None:
    parent, _children = _expandable()
    nuiitivet_app(ListGroup([ListItem("Before"), parent]), size=SIZE)

    assert parent._header.corner_radius == (4.0, 4.0, 16.0, 16.0)
    assert parent._header.bgcolor == ColorRole.SURFACE


def test_the_chevrons_background_follows_the_expand_tokens(nuiitivet_app: Any) -> None:
    parent, _children = _expandable()
    nuiitivet_app(ListGroup([parent]), size=SIZE)
    closed, opened = parent._header._plates
    assert closed is not None and opened is not None

    assert closed.bgcolor == ColorRole.SURFACE
    assert opened.bgcolor == ColorRole.SURFACE_CONTAINER
    assert parent._header._chevron.style.color == ColorRole.ON_SURFACE  # type: ignore[union-attr]
    assert (_rect(closed)[2], _rect(closed)[3]) == (36, 44)
    # 16dp of trailing space after the chevron's background.
    assert _rect(parent._header)[2] - (_rect(closed)[0] + _rect(closed)[2]) == 16


@pytest.mark.asyncio
async def test_the_items_open_with_an_animation(nuiitivet_app: Any) -> None:
    parent, children = _expandable()
    after = ListItem("After")
    app = nuiitivet_app(ListGroup([parent, after]), size=SIZE)
    closed_at = _rect(after)[1]

    _click(app, parent._header)

    full = closed_at + 2 + 56 + 2 + 56
    assert _rect(after)[1] < full
    await app.wait_for(lambda: closed_at < _rect(after)[1] < full)
    await app.wait_for(lambda: _rect(after)[1] == full)
    await app.wait_for(lambda: abs(parent._header._openness.value - 1.0) < 0.001)


def test_a_disabled_row_stays_as_it_is(nuiitivet_app: Any) -> None:
    parent, children = _expandable(clickable=True, expanded=True, disabled=True)
    app = nuiitivet_app(ListGroup([parent]), size=SIZE)
    x, y, _w, _h = _rect(parent._header)

    app.click(x=x + 8, y=y + 8)
    assert parent.expanded

    # The keyboard passes the row and reaches its items.
    app.key("tab")
    assert children[0].state.focused


def test_the_row_follows_its_open_state_after_a_remount(nuiitivet_app: Any) -> None:
    opened = State(False)
    parent, children = _expandable(expanded=opened)
    group = ListGroup([parent])
    holder = Column([group])
    app = nuiitivet_app(holder, size=SIZE)

    holder.remove_child(group)
    app.settle()
    holder.add_child(group)
    app.settle()
    opened.value = True
    app.settle()

    assert group._column.list_items() == [parent._header, *children]
    assert parent._header._openness.target == 1.0


def test_an_expandable_item_takes_list_items_only() -> None:
    with pytest.raises(TypeError, match="ExpandableListItem.items takes ListItem, got Text"):
        ExpandableListItem("A", [Text("x")])  # type: ignore[list-item]
    inner, _children = _expandable()
    with pytest.raises(TypeError, match="ExpandableListItem.items takes ListItem, got ExpandableListItem"):
        ExpandableListItem("A", [inner])  # type: ignore[list-item]
    with pytest.raises(TypeError, match="ExpandableListItem takes one leading element"):
        ExpandableListItem("A", [], leading_icon="wifi", leading_avatar="AB")


def test_the_items_of_a_row_are_held_to_the_lists_checks() -> None:
    parent = ExpandableListItem("A", [ListItem("no value")])

    with pytest.raises(TypeError, match="ListItem.value is required"):
        ListGroup([parent], selection=SingleSelection[str]())


def test_an_expandable_item_outside_a_list_group_is_refused() -> None:
    parent, _children = _expandable()

    with pytest.raises(TypeError, match="ExpandableListItem must be placed in a ListGroup"):
        with mount(Column([parent])) as host:
            host.layout(400, 400)


def test_a_lazy_list_refuses_an_expandable_item(nuiitivet_app: Any, caplog: pytest.LogCaptureFixture) -> None:
    group = ListGroup.lazy(["a"], lambda name, _index: _expandable()[0])

    nuiitivet_app(VerticalScrollable(group, width=VIEW, height=VIEW), size=(VIEW, VIEW), callback_errors="off")

    # A builder that raises is logged and its row left out, as in every builder.
    assert "ListGroup.lazy does not take ExpandableListItem" in caplog.text
    assert group._column.list_items() == []


def test_a_builder_list_takes_an_expandable_item(nuiitivet_app: Any) -> None:
    built: list[ExpandableListItem] = []

    def build(name: str, _index: int) -> ExpandableListItem:
        built.append(ExpandableListItem(name, [ListItem(f"{name} child")], expanded=True))
        return built[-1]

    group = ListGroup.builder(["a", "b"], build)
    nuiitivet_app(group, size=SIZE)

    assert [str(item.label) for item in group._column.list_items()] == ["a", "a child", "b", "b child"]


def test_the_row_says_whether_it_is_open(nuiitivet_app: Any) -> None:
    parent, _children = _expandable()
    app = nuiitivet_app(ListGroup([parent]), size=SIZE)

    def said() -> list[tuple[SemanticsRole, Optional[str], Optional[bool]]]:
        entries = app.window.semantics_tree().entries
        return [(e.semantics.role, e.semantics.label, e.semantics.expanded) for e in entries.values()][:-1]

    assert said() == [(SemanticsRole.BUTTON, "Supplies", False)]

    parent.expanded = True
    app.settle()

    assert said()[0] == (SemanticsRole.BUTTON, "Supplies", True)
    assert [label for _role, label, _expanded in said()] == ["Supplies", "Board", "Markers"]


# --- Screen reader -------------------------------------------------------------


def _said(app: Any) -> list[tuple[SemanticsRole, Optional[str], Optional[ToggleState]]]:
    entries = app.window.semantics_tree().entries
    return [(entry.semantics.role, entry.semantics.label, entry.semantics.toggled) for entry in entries.values()][:-1]


def test_a_single_select_item_is_a_radio_button_in_a_radio_group(nuiitivet_app: Any) -> None:
    items = [ListItem(name, value=name) for name in ("a", "b")]
    app = nuiitivet_app(ListGroup(items, selection=SingleSelection("a")), size=SIZE)

    assert _said(app) == [
        (SemanticsRole.RADIO_BUTTON, "a", ToggleState.ON),
        (SemanticsRole.RADIO_BUTTON, "b", ToggleState.OFF),
        (SemanticsRole.RADIO_GROUP, None, None),
    ]


@pytest.mark.parametrize(("control", "role"), [("checkbox", SemanticsRole.CHECKBOX), ("switch", SemanticsRole.SWITCH)])
def test_a_multi_select_item_takes_the_role_of_its_control(
    nuiitivet_app: Any, control: Any, role: SemanticsRole
) -> None:
    items = [ListItem(name, value=name) for name in ("a", "b")]
    selection = MultiSelection(frozenset({"b"}), control=control)
    app = nuiitivet_app(ListGroup(items, selection=selection), size=SIZE)

    assert _said(app) == [(role, "a", ToggleState.OFF), (role, "b", ToggleState.ON)]


def test_an_action_item_is_a_button_named_by_its_texts(nuiitivet_app: Any) -> None:
    items = [
        ListItem("Wi-Fi", supporting_text="Home", on_click=lambda: None),
        ListItem("Version", trailing_text="1.2.3"),
    ]
    app = nuiitivet_app(ListGroup(items), size=SIZE)

    assert _said(app) == [
        (SemanticsRole.BUTTON, "Wi-Fi Home", None),
        (SemanticsRole.TEXT, "Version", None),
        (SemanticsRole.TEXT, "1.2.3", None),
    ]
