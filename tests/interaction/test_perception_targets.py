"""Tests for target resolution (``find_targets`` / ``find_target``)."""

from __future__ import annotations

from typing import Any, Optional

from nuiitivet._interaction.perception import (
    find_target,
    find_targets,
    is_on_screen,
    match_condition,
)


class _Node:
    """Fake widget with the parent links the outermost-wins rule walks."""

    def __init__(self, **identity: Any) -> None:
        self.children: list[_Node] = []
        self.built_child: Optional[_Node] = None
        self.parent: Optional[_Node] = None
        for name, value in identity.items():
            setattr(self, name, value)

    def add(self, *children: "_Node") -> "_Node":
        for child in children:
            child.parent = self
            self.children.append(child)
        return self


def test_find_targets_reports_every_distinct_match() -> None:
    first, second = _Node(label="Done"), _Node(label="Done")
    root = _Node().add(first, _Node(label="Cancel"), second)

    assert find_targets(root, label="Done") == [first, second]


def test_find_targets_collapses_a_match_inside_a_match() -> None:
    """A composite that surfaces the identity it composes into a child.

    No widget does this today -- a Material button holds no ``label`` of its own
    -- but the day one does, both it and its inner ``Text`` would answer to the
    same ``label=``, and a caller means the button.
    """
    inner = _Node(text="Save")
    button = _Node(label="Save").add(inner)
    root = _Node().add(button)

    assert find_targets(root, label="Save") == [button]


def test_find_targets_matches_key_or_label_independently() -> None:
    by_key = _Node(key="submit")
    by_label = _Node(label="Submit")
    root = _Node().add(by_key, by_label)

    assert find_targets(root, key="submit", label="Submit") == [by_key, by_label]


def test_find_targets_without_an_identifier_is_empty() -> None:
    assert find_targets(_Node(key="submit")) == []
    assert find_targets(None, key="submit") == []


def test_find_target_returns_the_outermost_first_match() -> None:
    inner = _Node(text="Save")
    button = _Node(label="Save").add(inner)
    root = _Node().add(_Node(label="Cancel"), button, _Node(label="Save"))

    assert find_target(root, label="Save") is button
    assert find_target(root, label="Nothing") is None


class _Pages(_Node):
    """Fake ``Deck``: every page mounted, only the selected one on screen."""

    def __init__(self, selected: int) -> None:
        super().__init__()
        self.selected = selected

    def focus_traversal_children(self) -> list[_Node]:
        return [self.children[self.selected]]


def test_find_targets_skips_a_page_that_is_not_on_screen() -> None:
    shown, hidden = _Node(label="Save"), _Node(label="Save")
    root = _Node().add(_Pages(selected=0).add(shown, hidden))

    assert find_targets(root, label="Save") == [shown]
    assert find_targets(root, label="Save", include_hidden=True) == [shown, hidden]


def test_match_condition_counts_only_what_is_on_screen() -> None:
    root = _Node().add(_Pages(selected=0).add(_Node(), _Node(key="later")))

    assert match_condition(root, key="later") is False
    assert match_condition(root, key="later", present=False) is True


def test_is_on_screen_follows_the_selected_page() -> None:
    shown, hidden = _Node(key="a"), _Node(key="b")
    root = _Node().add(_Pages(selected=0).add(shown, hidden))

    assert is_on_screen(root, shown) is True
    assert is_on_screen(root, hidden) is False


def test_is_on_screen_walks_down_when_the_parent_link_disagrees() -> None:
    """A child whose ``parent`` is not the node that lists it is still found."""
    stray = _Node(key="stray")
    root = _Node()
    root.children.append(stray)

    assert is_on_screen(root, stray) is True


class _Faulty(_Node):
    """A container whose narrowing hook raises."""

    def focus_traversal_children(self) -> list[_Node]:
        raise IndexError("rebuild in progress")


def test_a_raising_narrowing_hook_hides_nothing() -> None:
    inside = _Node(key="inside")
    root = _Node().add(_Faulty().add(inside))

    assert find_targets(root, key="inside") == [inside]
