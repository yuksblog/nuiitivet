"""Content kept mounted while off screen is out of the Tab sequence.

Three containers keep content mounted while the user cannot see it: a ``Deck``
holding the pages it is not showing, a ``Navigator`` holding covered routes, and
an overlay holding everything behind a modal. Tab must stop where the eye does,
focus already inside must be released when the content goes off screen, and a
modal must hand focus back when it closes.

The subtree-wide counterpart (``Collapsible``, ``visible()``) lives in
``test_focus_hidden_subtree.py``.
"""

from __future__ import annotations

import pytest

from nuiitivet.layout.column import Column
from nuiitivet.layout.deck import Deck
from nuiitivet.layout.for_each import ForEach
from nuiitivet.material.text import Text
from nuiitivet.modifiers.focus import focusable
from nuiitivet.navigation import Navigator
from nuiitivet.observable import State
from nuiitivet.observable.value import _StateValue
from nuiitivet.rendering.sizing import Sizing
from nuiitivet.runtime.shortcut_dispatch import is_foreground
from nuiitivet.testing import AppHarness
from nuiitivet.widgets.box import Box
from nuiitivet.widgets.clickable import Clickable
from nuiitivet.widgets.interaction import FocusNode, FocusSource

SHIFT = 1


def _focus_node(widget: Clickable) -> FocusNode:
    node = widget.get_node(FocusNode)
    assert isinstance(node, FocusNode)
    return node


@pytest.fixture
def mounted_app(nuiitivet_app):
    """Mount ``root`` on a harness, so async work can be awaited rather than guessed."""

    def build(root) -> AppHarness:
        return nuiitivet_app(root, size=(800, 600))

    return build


def _owners(app: AppHarness) -> list:
    return [node.owner for node in app.window._collect_focus_nodes()]


# --- Deck -----------------------------------------------------------------------


def test_deck_tab_visits_only_the_selected_page(mounted_app) -> None:
    before, after = Clickable(), Clickable()
    page0, page1a, page1b = Clickable(), Clickable(), Clickable()
    index = _StateValue(0)
    root = Column([before, Deck(children=[page0, Column([page1a, page1b])], index=index), after])
    app = mounted_app(root)

    assert _owners(app) == [before, page0, after]

    index.value = 1
    assert _owners(app) == [before, page1a, page1b, after]


def test_deck_shift_tab_walks_back_through_the_selected_page_only(mounted_app) -> None:
    before, after = Clickable(), Clickable()
    page0, page1 = Clickable(), Clickable()
    root = Column([before, Deck(children=[page0, page1], index=1), after])
    app = mounted_app(root)

    app.window.request_focus(_focus_node(after), FocusSource.KEYBOARD)
    app.window._dispatch_key_press("tab", SHIFT)
    assert page1.state.focused

    app.window._dispatch_key_press("tab", SHIFT)
    assert before.state.focused
    assert not page0.state.focused


def test_switching_deck_page_releases_the_focus_it_held(mounted_app) -> None:
    page0, page1 = Clickable(), Clickable()
    index = _StateValue(0)
    root = Column([Deck(children=[page0, page1], index=index)])
    app = mounted_app(root)

    app.window.request_focus(_focus_node(page0), FocusSource.KEYBOARD)
    index.value = 1
    app.settle()

    assert not page0.state.focused
    assert app.window._focused_node is None


def test_deck_over_a_for_each_follows_the_live_expanded_list(mounted_app) -> None:
    # The index addresses the post-expansion list, so traversal has to resolve it
    # on every call rather than caching the children it saw once.
    items = State(["a", "b", "c"])
    built: dict[str, Clickable] = {}

    def builder(item: str, _index: int) -> Clickable:
        widget = Clickable()
        built[item] = widget
        return widget

    deck = Deck(children=[ForEach(items, builder)], index=1)
    app = mounted_app(Column([deck]))
    deck.preferred_size()  # force the ForEach to expand

    assert _owners(app) == [built["b"]]

    items.value = ["x", "y", "z", "w"]
    deck.preferred_size()
    assert _owners(app) == [built["y"]]


def test_deck_over_a_for_each_keeps_its_sizing_and_painting(mounted_app) -> None:
    # Regression guard for the rejected fix: wrapping each Deck child would have
    # swallowed the ForEach expansion, leaving the page empty.
    from nuiitivet.rendering.sizing import Sizing
    from nuiitivet.widgets.box import Box

    items = State([1, 2, 3])
    deck = Deck(children=[ForEach(items, lambda _i, _n: Box(width=Sizing.fixed(20), height=Sizing.fixed(10)))], index=1)
    mounted_app(Column([deck]))

    assert deck.preferred_size() == (20, 10)
    assert len(deck.focus_traversal_children()) == 1


# --- Navigator ------------------------------------------------------------------


def test_navigator_tab_visits_only_the_top_route(mounted_app) -> None:
    home, pushed = Clickable(), Clickable()
    navigator = Navigator(Column([home]))
    app = mounted_app(Column([navigator]))
    navigator.rebuild()

    assert _owners(app) == [home]

    navigator.push(Column([pushed]))
    assert _owners(app) == [pushed]


def test_pushing_a_route_releases_the_focus_the_covered_one_held(mounted_app) -> None:
    home, pushed = Clickable(), Clickable()
    navigator = Navigator(Column([home]))
    app = mounted_app(Column([navigator]))
    navigator.rebuild()

    app.window.request_focus(_focus_node(home), FocusSource.KEYBOARD)
    navigator.push(Column([pushed]))
    app.settle()

    assert not home.state.focused
    assert app.window._focused_node is None


async def test_popping_a_route_makes_the_uncovered_one_traversable_again(mounted_app) -> None:
    home, pushed = Clickable(), Clickable()
    navigator = Navigator(Column([home]))
    app = mounted_app(Column([navigator]))
    navigator.rebuild()
    navigator.push(Column([pushed]))
    assert _owners(app) == [pushed]

    navigator.pop()
    await app.idle()

    assert _owners(app) == [home]


# --- Modal overlay --------------------------------------------------------------


async def test_tab_stays_inside_a_blocking_overlay_entry(mounted_app) -> None:
    background, dialog_a, dialog_b = Clickable(), Clickable(), Clickable()
    root = Column([background])
    app = mounted_app(root)

    app.window.overlay.show(Column([dialog_a, dialog_b]), backdrop=True)
    await app.idle()

    assert _owners(app) == [dialog_a, dialog_b]

    # Tab wraps within the dialog instead of crossing back to the background.
    app.window.request_focus(_focus_node(dialog_b), FocusSource.KEYBOARD)
    app.window._dispatch_key_press("tab")
    assert dialog_a.state.focused
    assert not background.state.focused


async def test_opening_a_modal_moves_focus_into_it(mounted_app) -> None:
    background, dialog = Clickable(), Clickable()
    root = Column([background])
    app = mounted_app(root)
    app.window.request_focus(_focus_node(background), FocusSource.KEYBOARD)

    app.window.overlay.show(Column([dialog]), backdrop=True)
    await app.idle()

    assert not background.state.focused
    assert dialog.state.focused


async def test_closing_a_modal_restores_focus_to_the_invoker(mounted_app) -> None:
    background, dialog = Clickable(), Clickable()
    root = Column([background])
    app = mounted_app(root)
    app.window.request_focus(_focus_node(background), FocusSource.KEYBOARD)

    handle = app.window.overlay.show(Column([dialog]), backdrop=True)
    await app.idle()

    handle.close()
    await app.idle()

    assert not dialog._mounted
    assert background.state.focused
    assert app.window._focused_node is _focus_node(background)


async def test_closing_a_modal_clears_focus_when_the_invoker_is_gone(mounted_app) -> None:
    background, dialog = Clickable(), Clickable()
    root = Column([background])
    app = mounted_app(root)
    app.window.request_focus(_focus_node(background), FocusSource.KEYBOARD)

    handle = app.window.overlay.show(Column([dialog]), backdrop=True)
    await app.idle()

    root.remove_child(background)
    handle.close()
    await app.idle()

    assert app.window._focused_node is None
    assert not background.state.focused


async def test_a_passthrough_entry_does_not_trap_focus(mounted_app) -> None:
    background, toast = Clickable(), Clickable()
    root = Column([background])
    app = mounted_app(root)
    app.window.request_focus(_focus_node(background), FocusSource.KEYBOARD)

    app.window.overlay.show(Column([toast]), passthrough=True)
    await app.idle()

    assert background.state.focused
    assert _owners(app) == [background, toast]


async def test_an_entry_that_lets_its_anchor_through_does_not_trap_focus(mounted_app) -> None:
    anchor, suggestion = Clickable(), Clickable()
    root = Column([anchor])
    app = mounted_app(root)
    app.window.request_focus(_focus_node(anchor), FocusSource.KEYBOARD)

    app.window.overlay.show(Column([suggestion]), passthrough_rect=lambda: anchor.global_layout_rect)
    await app.idle()

    assert anchor.state.focused
    assert _owners(app) == [anchor, suggestion]


async def test_an_entry_above_a_modal_keeps_the_focus(mounted_app) -> None:
    background, anchor, suggestion = Clickable(), Clickable(), Clickable()
    app = mounted_app(Column([background]))
    app.window.overlay.show(Column([anchor]), backdrop=True)
    await app.idle()
    assert anchor.state.focused

    app.window.overlay.show(Column([suggestion]), passthrough_rect=lambda: anchor.global_layout_rect)
    app.window.request_focus(_focus_node(suggestion), FocusSource.KEYBOARD)
    await app.idle()

    assert suggestion.state.focused
    # Tab reaches the modal and the entry above it, never the content behind.
    assert _owners(app) == [anchor, suggestion]


async def test_an_entry_above_a_modal_is_in_the_foreground(mounted_app) -> None:
    background, anchor, suggestion = Clickable(), Clickable(), Clickable()
    app = mounted_app(Column([background]))
    app.window.overlay.show(Column([anchor]), backdrop=True)
    app.window.overlay.show(Column([suggestion]), passthrough_rect=lambda: anchor.global_layout_rect)
    await app.idle()

    assert is_foreground(suggestion)
    assert is_foreground(anchor)
    assert not is_foreground(background)


async def test_a_modal_keeps_the_focus_its_content_took_as_it_opened(mounted_app) -> None:
    background, first, second = Clickable(), Clickable(), Clickable()
    root = Column([background])
    app = mounted_app(root)
    app.window.request_focus(_focus_node(background), FocusSource.KEYBOARD)

    app.window.overlay.show(Column([first, second]), backdrop=True)
    app.window.request_focus(_focus_node(second), FocusSource.KEYBOARD)
    await app.idle()

    assert second.state.focused
    assert not first.state.focused


async def test_closing_a_modal_whose_content_focused_itself_restores_the_invoker(mounted_app) -> None:
    background, first, second = Clickable(), Clickable(), Clickable()
    app = mounted_app(Column([background]))
    app.window.request_focus(_focus_node(background), FocusSource.KEYBOARD)
    await app.idle()

    handle = app.window.overlay.show(Column([first, second]), backdrop=True)
    app.window.request_focus(_focus_node(first), FocusSource.KEYBOARD)
    app.window.request_focus(_focus_node(second), FocusSource.KEYBOARD)
    await app.idle()
    assert second.state.focused

    handle.close()
    await app.idle()

    assert app.window._focused_node is _focus_node(background)


def test_a_settle_lays_out_what_the_focus_it_moved_changed(mounted_app) -> None:
    focused = State(False)
    field = Box(width=Sizing.fixed(100), height=Sizing.fixed(40)).modifier(
        focusable(on_focus_change=lambda value, _source: setattr(focused, "value", value))
    )
    label = Text(focused.map(lambda value: "focused" if value else "idle"), key="label")
    app = mounted_app(Column([Clickable()]))

    app.window.overlay.show(Column([field, label]), backdrop=True)
    app.settle()
    moved = app.get(key="label").rect

    app.settle()
    assert focused.value
    assert app.get(key="label").rect == moved


async def test_nested_modals_hand_focus_back_one_layer_at_a_time(mounted_app) -> None:
    background, outer, inner = Clickable(), Clickable(), Clickable()
    root = Column([background])
    app = mounted_app(root)
    app.window.request_focus(_focus_node(background), FocusSource.KEYBOARD)

    outer_handle = app.window.overlay.show(Column([outer]), backdrop=True)
    await app.idle()
    assert outer.state.focused

    inner_handle = app.window.overlay.show(Column([inner]), backdrop=True)
    await app.idle()
    assert inner.state.focused
    assert _owners(app) == [inner]

    inner_handle.close()
    await app.idle()
    assert outer.state.focused

    outer_handle.close()
    await app.idle()
    assert background.state.focused
