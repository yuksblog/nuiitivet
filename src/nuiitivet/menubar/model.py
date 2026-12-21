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

from typing import Optional, Sequence, Tuple

from nuiitivet.menus import MenuEntry

from .style import MenuBarStyle


class MenuBar:
    """The application menu bar model: the root of the declarative menu tree.

    Registered on a window (``Window(menu=nv.MenuBar([...]))``) and replaced
    wholesale via ``window.menu = ...``. Structure is not observable — entry
    *properties* (label / enabled / the check) may be States, but adding
    or removing entries means assigning a new model.
    """

    def __init__(
        self,
        items: Sequence[MenuEntry],
        *,
        style: Optional[MenuBarStyle] = None,
    ) -> None:
        """Initialize MenuBar.

        Args:
            items: Top-level entries. Bar entries are usually submenus
                (``MenuEntry("File", submenu=[...])``); a plain action entry is
                allowed and activates directly on click, unless it has an
                ``intent``.
            style: Optional per-instance style; ``None`` follows the theme.

        Raises:
            TypeError: If an item is not a MenuEntry.
            ValueError: If a top-level entry has an ``intent``.
        """
        entries = tuple(items)
        for entry in entries:
            if not isinstance(entry, MenuEntry):
                raise TypeError("MenuBar items must be MenuEntry instances.")
            if entry.intent is not None:
                raise ValueError(f"The top-level entry {entry.resolved_label()!r} has an intent; put it in a submenu.")
        self.items: Tuple[MenuEntry, ...] = entries
        self.style = style
