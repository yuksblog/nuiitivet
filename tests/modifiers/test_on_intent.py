"""on_intent() as a modifier: what it puts on the widget."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List

import pytest

from nuiitivet.input.shortcut import ShortcutScope
from nuiitivet.material.text import Text
from nuiitivet.modifiers.key_shortcut import key_shortcut
from nuiitivet.modifiers.on_intent import on_intent
from nuiitivet.widgets.interaction import IntentNode, InteractionRegion


@dataclass(frozen=True)
class Save:
    pass


@dataclass(frozen=True)
class SaveAs(Save):
    pass


def _node(widget: Any) -> IntentNode:
    assert isinstance(widget, InteractionRegion)
    node = widget.get_node(IntentNode)
    assert isinstance(node, IntentNode)
    return node


def test_applied_twice_one_handler_runs() -> None:
    seen: List[str] = []
    region = Text("x").modifier(on_intent(Save, lambda _: seen.append("first")))
    again = region.modifier(on_intent(Save, lambda _: seen.append("second")))
    assert again is region
    node = _node(again)
    binding = node.match(Save(), ShortcutScope.FOREGROUND)
    assert binding is not None
    node.trigger(binding, Save())
    assert seen == ["second"]


def test_it_shares_the_region_of_another_input_modifier() -> None:
    region = Text("x").modifier(key_shortcut("Accel+S", on_trigger=lambda: None))
    assert region.modifier(on_intent(Save, lambda _: None)) is region


def test_it_matches_its_class_and_scope_only() -> None:
    node = _node(Text("x").modifier(on_intent(Save, lambda _: None, scope=ShortcutScope.FOCUS)))
    assert node.match(Save(), ShortcutScope.FOCUS) is not None
    assert node.match(Save(), ShortcutScope.FOREGROUND) is None
    assert node.match(SaveAs(), ShortcutScope.FOCUS) is None


def test_one_widget_handles_an_intent_in_each_scope() -> None:
    seen: List[str] = []
    node = _node(
        Text("x").modifier(
            on_intent(Save, lambda _: seen.append("pane"), scope=ShortcutScope.FOCUS)
            | on_intent(Save, lambda _: seen.append("app"), scope=ShortcutScope.MOUNT)
        )
    )
    for scope in (ShortcutScope.FOCUS, ShortcutScope.MOUNT):
        binding = node.match(Save(), scope)
        assert binding is not None
        node.trigger(binding, Save())
    assert seen == ["pane", "app"]


def test_an_instance_in_place_of_the_class_is_refused() -> None:
    wrong: Any = Save()
    with pytest.raises(TypeError, match="takes the intent's class"):
        on_intent(wrong, lambda _: None)
