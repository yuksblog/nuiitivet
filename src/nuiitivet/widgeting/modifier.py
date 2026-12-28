from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .widget import Widget


class ModifierElement:
    """Individual modifier element that can wrap or modify a widget."""

    def apply(self, widget: "Widget") -> "Widget":
        """Return ``widget`` changed in place, or a new widget that wraps it.

        The element decides which, by the widget it is given.
        ``Widget.modifier()`` calls it. Called by hand, it leaves a modifier
        applied later unable to find the widget inside the wrapper: a
        ``cursor()``, a ``defer_pointer()``, a ``semantics()``, and a
        ``clickable()`` or a ``key_shortcut()`` that must not run while the
        widget is hidden.
        """
        raise NotImplementedError

    def __or__(self, other: "ModifierElement") -> "Modifier":
        """Support | operator to combine two modifier elements into a Modifier chain."""
        modifier = Modifier()
        modifier = modifier.then(self)
        return modifier.then(other)


def _apply_element(element: ModifierElement, widget: "Widget") -> "Widget":
    """Apply ``element``, and link a wrapper it returns to ``widget``."""
    result = element.apply(widget)
    # A chain links its own wrappers, one by one.
    if result is not widget and not isinstance(element, Modifier):
        result._wrapped_widget = widget
    return result


class Modifier(ModifierElement):
    """A chain of elements, each applied to what the one before returned."""

    def __init__(self) -> None:
        self._modifiers: list[ModifierElement] = []

    def then(self, element: ModifierElement) -> "Modifier":
        """Chain another modifier element."""
        new_modifier = Modifier()
        new_modifier._modifiers = self._modifiers + [element]
        return new_modifier

    def __or__(self, element: ModifierElement) -> "Modifier":
        """Support | operator for chaining."""
        return self.then(element)

    def apply(self, widget: "Widget") -> "Widget":
        """Apply all modifier elements to a widget."""
        result = widget
        for element in self._modifiers:
            result = _apply_element(element, result)
        return result
