"""``describe_tree`` lists what is on screen: the widgets a click or a ``wait_for`` can reach."""

from __future__ import annotations

from typing import Any

from nuiitivet._interaction.perception import describe_tree, find_targets
from nuiitivet.layout.collapsible import Collapsible
from nuiitivet.layout.column import Column
from nuiitivet.layout.deck import Deck
from nuiitivet.modifiers.visible import visible
from nuiitivet.navigation.navigator import Navigator
from nuiitivet.observable import State
from nuiitivet.overlay.overlay import Overlay
from nuiitivet.testing import mount
from nuiitivet.widgets.text import TextBase as Text


def _labels(node: dict[str, Any]) -> list[str]:
    """Every ``label`` in a description, depth-first."""
    found = [node["label"]] if "label" in node else []
    for child in node.get("children", ()):
        found += _labels(child)
    return found


def _types(node: dict[str, Any]) -> list[str]:
    """Every ``type`` in a description, depth-first."""
    found = [node["type"]]
    for child in node.get("children", ()):
        found += _types(child)
    return found


def test_a_page_a_deck_does_not_show_is_left_out() -> None:
    with mount(Deck(children=[Text("SHOWN"), Text("HIDDEN")], index=0)) as host:
        host.layout(300, 200)

        assert _labels(describe_tree(host.root)) == ["SHOWN"]


def test_a_route_under_the_top_one_is_left_out() -> None:
    navigator = Navigator(Text("FIRST"))
    with mount(navigator) as host:
        host.layout(300, 200)
        navigator.push(Text("SECOND"))
        host.settle()
        host.layout(300, 200)
        host.settle()

        assert _labels(describe_tree(host.root)) == ["SECOND"]


def test_include_hidden_lists_every_mounted_widget() -> None:
    with mount(Deck(children=[Text("SHOWN"), Text("HIDDEN")], index=0)) as host:
        host.layout(300, 200)

        assert _labels(describe_tree(host.root, include_hidden=True)) == ["SHOWN", "HIDDEN"]


def test_an_overlay_showing_nothing_is_left_out() -> None:
    overlay = Overlay()
    with mount(Column(children=[Text("CONTENT"), overlay])) as host:
        host.layout(300, 200)

        assert "Overlay" not in _types(describe_tree(host.root))
        assert "Overlay" in _types(describe_tree(host.root, include_hidden=True))


def test_it_lists_what_a_target_search_reaches() -> None:
    deck = Deck(children=[Column(children=[Text("A"), Text("B")]), Text("C")], index=0)
    with mount(deck) as host:
        host.layout(300, 200)

        listed = _labels(describe_tree(host.root))

        assert listed == ["A", "B"]
        assert all(find_targets(host.root, label=text) for text in listed)
        assert find_targets(host.root, label="C") == []


def test_what_visible_false_hides_is_left_out_and_comes_back_when_shown() -> None:
    shown = State(False)
    column = Column(children=[Text("KEPT"), Text("GONE").modifier(visible(shown))])
    with mount(column) as host:
        host.layout(300, 200)
        host.settle()

        assert _labels(describe_tree(host.root)) == ["KEPT"]
        assert find_targets(host.root, label="GONE") == []
        assert find_targets(host.root, label="GONE", include_hidden=True)

        shown.value = True
        host.settle()

        assert _labels(describe_tree(host.root)) == ["KEPT", "GONE"]


def test_what_a_closed_collapsible_holds_is_left_out() -> None:
    column = Column(children=[Text("KEPT"), Collapsible(Text("FOLDED"), opened=False)])
    with mount(column) as host:
        host.layout(300, 200)
        host.settle()

        assert _labels(describe_tree(host.root)) == ["KEPT"]
        assert find_targets(host.root, label="FOLDED") == []
