"""Test NavigationRail widget."""

from enum import IntEnum
from typing import Any, Optional

import pytest

from nuiitivet._interaction.perception import describe_tree
from nuiitivet.dev.snapshot import path_of, restore_states, snapshot_states
from nuiitivet.layout.row import Row
from nuiitivet.material.badge import LargeBadge, SmallBadge
from nuiitivet.material.navigation_rail import NavigationRail, RailItem
from nuiitivet.material.interactive_widget import InteractiveWidget
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.testing import AppHarness, mount
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.interaction import FocusNode
from nuiitivet.observable.value import _StateValue


def test_navigation_rail_basic_creation():
    """NavigationRail should create with default settings."""
    items = [
        RailItem(icon="home", label="Home"),
        RailItem(icon="search", label="Search"),
        RailItem(icon="person", label="Profile"),
    ]
    rail = NavigationRail(children=items)

    assert rail.current_index == 0
    assert not rail.is_expanded
    assert len(rail._rail_items) == 3


def test_navigation_rail_with_initial_index():
    """NavigationRail should accept initial index."""
    items = [
        RailItem(icon="home", label="Home"),
        RailItem(icon="search", label="Search"),
        RailItem(icon="person", label="Profile"),
    ]
    rail = NavigationRail(children=items, index=1)

    assert rail.current_index == 1


def test_navigation_rail_expanded_mode():
    """NavigationRail should support expanded mode."""
    items = [
        RailItem(icon="home", label="Home"),
        RailItem(icon="search", label="Search"),
    ]
    rail = NavigationRail(children=items, expanded=True)

    assert rail.is_expanded


def test_navigation_rail_with_state_index():
    """NavigationRail should work with State index."""
    index_obs = _StateValue(0)
    items = [
        RailItem(icon="home", label="Home"),
        RailItem(icon="search", label="Search"),
        RailItem(icon="person", label="Profile"),
    ]
    rail = NavigationRail(children=items, index=index_obs)
    rail.mount(None)

    assert rail.current_index == 0

    # Change index via State
    index_obs.value = 2
    assert rail.current_index == 2


def test_navigation_rail_with_state_expanded():
    """NavigationRail should work with State expanded."""
    expanded_obs = _StateValue(False)
    items = [
        RailItem(icon="home", label="Home"),
        RailItem(icon="search", label="Search"),
    ]
    rail = NavigationRail(children=items, expanded=expanded_obs)
    rail.mount(None)

    assert not rail.is_expanded

    # Toggle expanded via State
    expanded_obs.value = True
    assert rail.is_expanded


def test_navigation_rail_rejects_readonly_state():
    """index/expanded are two-way, so a read-only (computed) State is rejected."""
    items = [
        RailItem(icon="home", label="Home"),
        RailItem(icon="search", label="Search"),
    ]
    # ``.map(...)`` yields a read-only ComputedState — the rail cannot write
    # its selection / expanded state back into it, so construction must fail.
    readonly_expanded = _StateValue(0).map(lambda w: w >= 600)
    with pytest.raises(TypeError):
        NavigationRail(children=items, expanded=readonly_expanded)

    readonly_index = _StateValue(0).map(lambda w: 1 if w else 0)
    with pytest.raises(TypeError):
        NavigationRail(children=items, index=readonly_index)


def test_navigation_rail_on_select_callback():
    """NavigationRail should fire on_select callback."""
    selected_index = []

    def on_select(idx: int):
        selected_index.append(idx)

    items = [
        RailItem(icon="home", label="Home"),
        RailItem(icon="search", label="Search"),
        RailItem(icon="person", label="Profile"),
    ]
    rail = NavigationRail(children=items, on_select=on_select)

    # Simulate item click
    rail._handle_item_click(1)

    assert len(selected_index) == 1
    assert selected_index[0] == 1
    assert rail.current_index == 1


def test_navigation_rail_index_validation():
    """NavigationRail should validate index bounds."""
    items = [
        RailItem(icon="home", label="Home"),
        RailItem(icon="search", label="Search"),
    ]
    rail = NavigationRail(children=items, index=10)

    # Index should be clamped
    assert rail.current_index == 1  # Max valid index


def test_navigation_rail_item_accepts_symbol_icon():
    """RailItem should accept a static Symbol icon, like IconButton."""
    from nuiitivet.material.symbols import Symbols

    item = RailItem(icon=Symbols.home, label="Home")

    assert item.icon_spec is Symbols.home


def test_navigation_rail_item_accepts_state_icon():
    """RailItem should accept a State icon (Symbol or str)."""
    from nuiitivet.material.symbols import Symbols

    symbol_source = _StateValue(Symbols.home)
    str_source = _StateValue("search")

    symbol_item = RailItem(icon=symbol_source, label="Home")
    str_item = RailItem(icon=str_source, label="Search")

    assert symbol_item.icon_spec is symbol_source
    assert str_item.icon_spec is str_source


def test_navigation_rail_item_accepts_state_label():
    """RailItem should accept a State[str] label."""
    label_source = _StateValue("Home")

    item = RailItem(icon="home", label=label_source)

    assert item.label_spec is label_source


def test_navigation_rail_width_calculation():
    """NavigationRail should calculate width correctly."""
    items = [
        RailItem(icon="home", label="Home"),
        RailItem(icon="search", label="Search"),
    ]

    rail_collapsed = NavigationRail(children=items, expanded=False)
    assert rail_collapsed._calculate_width() == 96

    rail_expanded = NavigationRail(children=items, expanded=True)
    assert rail_expanded._calculate_width() == 220


def test_navigation_rail_custom_width():
    """A fixed width sets the expanded width (within the MD3 range)."""
    items = [
        RailItem(icon="home", label="Home"),
        RailItem(icon="search", label="Search"),
    ]
    # 280 is inside [220, 360], so it is used verbatim as the expanded width.
    rail = NavigationRail(children=items, expanded=True, width=280)

    assert rail._calculate_width() == 280
    # Collapsed always returns the collapsed container width, never the custom
    # expanded width.
    collapsed = NavigationRail(children=items, expanded=False, width=280)
    assert collapsed._calculate_width() == 96


def test_navigation_rail_no_menu_button():
    """NavigationRail should hide menu button when disabled."""
    items = [
        RailItem(icon="home", label="Home"),
        RailItem(icon="search", label="Search"),
    ]
    rail = NavigationRail(children=items, show_menu_button=False)

    assert not rail.show_menu_button


def test_navigation_rail_with_int_enum():
    """NavigationRail should work with IntEnum index."""

    class Section(IntEnum):
        HOME = 0
        SEARCH = 1
        PROFILE = 2

    index_obs = _StateValue(Section.HOME)
    items = [
        RailItem(icon="home", label="Home"),
        RailItem(icon="search", label="Search"),
        RailItem(icon="person", label="Profile"),
    ]
    rail = NavigationRail(children=items, index=index_obs)
    rail.mount(None)

    assert rail.current_index == 0

    index_obs.value = Section.PROFILE
    assert rail.current_index == 2


def test_navigation_rail_empty_children():
    """NavigationRail should handle empty children list."""
    rail = NavigationRail(children=[])

    assert rail.current_index == 0
    assert len(rail._rail_items) == 0


def test_navigation_rail_follows_its_states_after_a_remount():
    """An unmounted rail holds no subscription on its States; the next mount follows them again."""
    index_obs = _StateValue(0)
    expanded_obs = _StateValue(False)
    items = [
        RailItem(icon="home", label="Home"),
        RailItem(icon="search", label="Search"),
    ]
    rail = NavigationRail(children=items, index=index_obs, expanded=expanded_obs)
    rail.mount(None)
    rail.unmount()
    assert index_obs._subs == []
    assert expanded_obs._subs == []

    rail.mount(None)
    index_obs.value = 1
    expanded_obs.value = True

    assert rail.current_index == 1
    assert rail.is_expanded


def test_navigation_rail_with_style():
    """NavigationRail should accept style parameter."""
    from nuiitivet.material.styles.navigation_rail_style import NavigationRailStyle
    from nuiitivet.material.theme.color_role import ColorRole
    from nuiitivet.widgets.box import Box

    style = NavigationRailStyle(
        background=ColorRole.PRIMARY,
        indicator_color=ColorRole.SECONDARY,
        selected_icon_color=ColorRole.ON_SECONDARY,
    )

    items = [RailItem(icon="home", label="Home")]
    rail = NavigationRail(children=items, style=style)

    assert rail.style == style
    # Verify internal structure reflected the style (indirectly)
    # The first child should be a Box with background_color=ColorRole.PRIMARY
    assert len(rail.children) == 1
    box = rail.children[0]
    assert isinstance(box, Box)
    # Note: background_color usually stored as _background_color or similar, check Box implementation
    # or just trust the logic if prop check is hard.
    # Box typically exposes background_color as property or argument to constructor.
    assert box.bgcolor == ColorRole.PRIMARY


def test_rail_item_with_style():
    """RailItem should accept style parameter."""
    from nuiitivet.material.styles.navigation_rail_style import NavigationRailStyle
    from nuiitivet.material.theme.color_role import ColorRole

    style = NavigationRailStyle(
        icon_color=ColorRole.ERROR,
    )

    item = RailItem(icon="settings", label="Settings", style=style)
    assert item.style == style


def test_rail_item_interactive_inheritance():
    """Verify RailItem uses InteractiveWidget for MD3 visual effects."""
    items = [RailItem(icon="home", label="Home")]
    rail = NavigationRail(children=items)

    # Force UI build
    if not rail._item_buttons:
        rail._rebuild_ui()

    button = rail._item_buttons[0]
    assert isinstance(button, InteractiveWidget)


def test_rail_item_is_focusable_but_not_a_tab_stop():
    """The rail is the Tab stop; its items hold focus only via the rail's scope."""
    items = [RailItem(icon="home", label="Home")]
    rail = NavigationRail(children=items)

    # Force UI build
    if not rail._item_buttons:
        rail._rebuild_ui()

    button = rail._item_buttons[0]
    node = button.get_node(FocusNode)
    assert isinstance(node, FocusNode)
    assert node.traversable is False


def test_rail_item_selection_state():
    """Verify state.selected updates."""
    items = [
        RailItem(icon="home", label="Home"),
        RailItem(icon="settings", label="Settings"),
    ]
    rail = NavigationRail(children=items, index=0)

    # Force UI build
    if not rail._item_buttons:
        rail._rebuild_ui()

    btn1 = rail._item_buttons[0]
    btn2 = rail._item_buttons[1]

    # Initial state
    assert btn1.state.selected is True
    assert btn2.state.selected is False

    # Change selection via internal handler (simulating click)
    rail._handle_item_click(1)

    assert btn1.state.selected is False
    assert btn2.state.selected is True


# ---------------------------------------------------------------------------
# Badge tests
# ---------------------------------------------------------------------------


def test_rail_item_badge_states_are_none_by_default():
    """RailItem should have no badge States by default."""
    item = RailItem(icon="home", label="Home")
    assert item.small_badge_state is None
    assert item.large_badge_state is None


def test_rail_item_small_badge_state_stored():
    """RailItem should store the provided small_badge State."""
    small_obs: _StateValue[bool] = _StateValue(True)
    item = RailItem(icon="home", label="Home", small_badge=small_obs)
    assert item.small_badge_state is small_obs


def test_rail_item_large_badge_state_stored():
    """RailItem should store the provided large_badge State."""
    large_obs: _StateValue[Optional[str]] = _StateValue("5")
    item = RailItem(icon="home", label="Home", large_badge=large_obs)
    assert item.large_badge_state is large_obs


def test_rail_item_button_no_badge_when_not_provided():
    """_RailItemButton should have no badge widget when no State given."""
    items = [RailItem(icon="home", label="Home")]
    rail = NavigationRail(children=items)

    button = rail._item_buttons[0]
    assert button._badge_widget is None


def test_rail_item_button_small_badge_created():
    """_RailItemButton should create SmallBadge when small_badge is True."""
    small_obs: _StateValue[bool] = _StateValue(True)
    items = [RailItem(icon="home", label="Home", small_badge=small_obs)]
    rail = NavigationRail(children=items)

    button = rail._item_buttons[0]
    assert isinstance(button._badge_widget, SmallBadge)


def test_rail_item_button_large_badge_created():
    """_RailItemButton should create LargeBadge when large_badge has text."""
    large_obs: _StateValue[Optional[str]] = _StateValue("5")
    items = [RailItem(icon="home", label="Home", large_badge=large_obs)]
    rail = NavigationRail(children=items)

    button = rail._item_buttons[0]
    assert isinstance(button._badge_widget, LargeBadge)
    assert button._badge_widget.text == "5"


def test_rail_item_button_small_badge_false_hides_widget():
    """_RailItemButton should clear badge widget when small_badge becomes False."""
    small_obs: _StateValue[bool] = _StateValue(True)
    items = [RailItem(icon="home", label="Home", small_badge=small_obs)]
    rail = NavigationRail(children=items)
    rail.mount(None)

    button = rail._item_buttons[0]
    assert button._badge_widget is not None

    small_obs.value = False
    assert button._badge_widget is None


def test_rail_item_button_large_badge_none_hides_widget():
    """_RailItemButton should clear badge widget when large_badge becomes None."""
    large_obs: _StateValue[Optional[str]] = _StateValue("3")
    items = [RailItem(icon="home", label="Home", large_badge=large_obs)]
    rail = NavigationRail(children=items)
    rail.mount(None)

    button = rail._item_buttons[0]
    assert button._badge_widget is not None

    large_obs.value = None
    assert button._badge_widget is None


def test_rail_item_large_badge_takes_precedence():
    """large_badge takes precedence over small_badge when both are provided."""
    small_obs: _StateValue[bool] = _StateValue(True)
    large_obs: _StateValue[Optional[str]] = _StateValue("42")
    items = [RailItem(icon="home", label="Home", small_badge=small_obs, large_badge=large_obs)]
    rail = NavigationRail(children=items)

    button = rail._item_buttons[0]
    assert isinstance(button._badge_widget, LargeBadge)
    assert button._badge_widget.text == "42"


def test_rail_item_badge_layout_small():
    """Badge rect is computed using MD3 small badge stick offsets (top-right of icon)."""
    small_obs: _StateValue[bool] = _StateValue(True)
    items = [RailItem(icon="home", label="Home", small_badge=small_obs)]
    rail = NavigationRail(children=items)

    button = rail._item_buttons[0]
    button.layout(96, 72)

    assert button._badge_rect is not None
    _bx, _by, bw, bh = button._badge_rect
    # SmallBadge default is 6x6 per MD3 spec.
    assert bw > 0 and bh > 0


def test_rail_item_badge_layout_large():
    """Badge rect is computed using MD3 large badge stick offsets (top-right of icon)."""
    large_obs: _StateValue[Optional[str]] = _StateValue("3")
    items = [RailItem(icon="home", label="Home", large_badge=large_obs)]
    rail = NavigationRail(children=items)

    button = rail._item_buttons[0]
    button.layout(96, 72)

    assert button._badge_rect is not None
    _bx, _by, bw, bh = button._badge_rect
    assert bw > 0 and bh > 0


def test_rail_item_follows_its_badges_after_a_remount():
    """An unmounted item holds no subscription on its badge States; the next mount follows them again."""
    small_obs: _StateValue[bool] = _StateValue(False)
    large_obs: _StateValue[Optional[str]] = _StateValue(None)
    items = [RailItem(icon="home", label="Home", small_badge=small_obs, large_badge=large_obs)]
    rail = NavigationRail(children=items)
    rail.mount(None)
    rail.unmount()
    assert small_obs._subs == []
    assert large_obs._subs == []

    rail.mount(None)
    large_obs.value = "3"

    button = rail._item_buttons[0]
    assert isinstance(button._badge_widget, LargeBadge)


def test_rail_item_badge_is_its_last_child_and_mounts_and_leaves_with_it() -> None:
    """The badge is the item's last child; a replaced badge is unmounted and unlinked."""
    large_obs: _StateValue[Optional[str]] = _StateValue("3")
    rail = NavigationRail(children=[RailItem(icon="home", label="Home", large_badge=large_obs)])

    with mount(rail) as host:
        host.layout(200, 400)
        button = rail._item_buttons[0]
        old = button._badge_widget
        assert old is not None
        assert button.children[-1] is old
        assert old._parent is button and old._app is not None

        large_obs.value = "4"

        new = button._badge_widget
        assert new is not None and new is not old
        assert button.children[-1] is new and old not in button.children
        assert new._parent is button and new._app is not None
        assert old._parent is None and old._app is None

        large_obs.value = None

        assert button._badge_widget is None and new not in button.children


def test_a_click_on_a_rail_item_badge_selects_the_item() -> None:
    """A press on the badge reaches the item under it."""

    def build() -> Widget:
        return NavigationRail(
            children=[
                RailItem(icon="home", label="Home"),
                RailItem(icon="search", label="Search", large_badge=_StateValue("3"), key="rail-2"),
            ],
            key="rail",
        )

    with AppHarness(build, size=(800, 600)) as app:
        rail = app.get(key="rail").widget
        badge = rail._item_buttons[1]._badge_widget
        rect = badge.global_layout_rect
        assert rect is not None

        app.click(x=rect[0] + rect[2] / 2, y=rect[1] + rect[3] / 2)

        assert rail.current_index == 1


def test_rail_item_key_reaches_the_tree_and_click_selects_it() -> None:
    """The widget the rail mounts for an item carries the item's key."""

    def build() -> Widget:
        return NavigationRail(
            children=[RailItem(icon="home", label="Home"), RailItem(icon="search", label="Search", key="rail-2")],
            key="rail",
        )

    with AppHarness(build, size=(800, 600)) as app:
        rail = app.get(key="rail").widget
        assert app.get(key="rail-2").widget is rail._item_buttons[1]

        app.click(key="rail-2")

        assert rail.current_index == 1


def test_keyed_rail_item_keeps_its_state_when_a_reload_inserts_an_item_before_it() -> None:
    """Hot reload matches a keyed rail item by its key, not by its position."""
    old_label = _StateValue("Search")
    old = NavigationRail(
        children=[RailItem(icon="home", label="Home"), RailItem(icon="search", label=old_label, key="search")]
    )
    old_label.value = "Find"
    snapshot = snapshot_states(old)

    inserted_label = _StateValue("Starred")
    new_label = _StateValue("Search")
    new = NavigationRail(
        children=[
            RailItem(icon="home", label="Home"),
            RailItem(icon="star", label=inserted_label),
            RailItem(icon="search", label=new_label, key="search"),
        ]
    )
    restore_states(new, snapshot)

    assert new_label.value == "Find"
    assert inserted_label.value == "Starred"
    assert path_of(new, new._item_buttons[2]) == path_of(old, old._item_buttons[1])


def _described_item_buttons(node: dict[str, Any]) -> list[dict[str, Any]]:
    """The ``describe_tree`` nodes of every rail item button under ``node``."""
    found = [node] if node.get("type") == "_RailItemButton" else []
    for child in node.get("children", []):
        found.extend(_described_item_buttons(child))
    return found


def test_two_rails_from_one_item_list_colour_their_own_icons() -> None:
    """Each rail draws an item's icon in the colour of its own selection."""
    items = [RailItem(icon="home", label="Home"), RailItem(icon="settings", label="Settings")]
    first = NavigationRail(children=items, index=0)
    second = NavigationRail(children=items, index=1)

    with mount(Row([first, second])) as host:
        host.layout(800, 600)

        first_home = first._item_buttons[0]._icon_widget
        second_home = second._item_buttons[0]._icon_widget
        assert first_home is not second_home
        assert first_home.style.color == ColorRole.ON_SECONDARY_CONTAINER
        assert second_home.style.color == ColorRole.ON_SURFACE_VARIANT

        buttons = _described_item_buttons(describe_tree(host.root))
        assert len(buttons) == 4
        for button in buttons:
            assert [child["type"] for child in button.get("children", [])].count("Icon") == 1


def test_item_icon_size_follows_the_rail_style() -> None:
    """An item without a style of its own draws its icon at the rail style's size."""
    from nuiitivet.material.styles.navigation_rail_style import NavigationRailStyle

    rail = NavigationRail(children=[RailItem(icon="home", label="Home")], style=NavigationRailStyle(icon_size=32))

    assert rail._item_buttons[0]._icon_widget._size == 32


def test_unmounting_one_rail_leaves_the_other_rails_state_icon_live() -> None:
    """A rail keeps its icons mounted after another rail of the same items is gone."""
    symbol = _StateValue("home")
    items = [RailItem(icon=symbol, label="Home"), RailItem(icon="settings", label="Settings")]
    first = NavigationRail(children=items)
    second = NavigationRail(children=items)
    row = Row([first, second])

    with mount(row) as host:
        host.layout(800, 600)
        row.remove_child(first)
        host.settle()

        icon = second._item_buttons[0]._icon_widget
        assert icon._app is not None

        symbol.value = "search"
        host.settle()

        assert icon.name == "search"
