"""Application menu bar model.

The menu bar is declarative data registered on a window (``Window(menu=...)``),
not widgets in the tree: on macOS the global menu bar lives outside the
window, and ``NSMenu`` renders labels, accelerators and check marks — not
widget subtrees. The entries themselves are the surface-neutral
:class:`~nuiitivet.menus.MenuEntry` model.

Lives in the framework-common ``menubar`` package (not under ``material``):
the menu bar is not a Material Design component, so like the scrollbar it is
a generic widget whose palette arrives through the generic theme seam.
"""

from __future__ import annotations

from typing import Optional, Tuple

from nuiitivet.menus import MenuEntry
from nuiitivet.menus.model import EntriesOrState, hold_entries, read_entries
from nuiitivet.observable.wrapper import _untracked

from .style import MenuBarStyle


class MenuBar:
    """The application menu bar model: the root of the declarative menu tree.

    Registered on a window for its whole life (``Window(menu=nv.MenuBar([...]))``).
    What changes while the app runs is a State: an entry's label, enabled or
    check, and the entries of a menu or of the bar itself.
    """

    def __init__(
        self,
        items: EntriesOrState,
        *,
        style: Optional[MenuBarStyle] = None,
    ) -> None:
        """Initialize MenuBar.

        Args:
            items: Top-level entries; a sequence, or a State of one that adds
                and removes them. The bar takes no space while there are none.
                Bar entries are usually submenus
                (``MenuEntry("File", submenu=[...])``); a plain action entry is
                allowed and activates directly on click, unless it has an
                ``intent``.
            style: Optional per-instance style; ``None`` follows the theme.

        Raises:
            TypeError: If an item is not a MenuEntry.
            ValueError: If a top-level entry has an ``intent``.
        """
        self.items: EntriesOrState = hold_entries(items)
        self.style = style
        _untracked(self.resolved_items)

    def resolved_items(self) -> Tuple[MenuEntry, ...]:
        """The top-level entries now (reads the State if there is one).

        Raises:
            TypeError: If an item is not a MenuEntry.
            ValueError: If a top-level entry has an ``intent``.
        """
        entries = read_entries(self.items, "MenuBar items")
        for entry in entries:
            if entry.intent is not None:
                raise ValueError(f"The top-level entry {entry.resolved_label()!r} has an intent; put it in a submenu.")
        return entries
