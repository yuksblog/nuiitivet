"""Shared :class:`MenuEntry` → ``NSMenu`` translation.

Builds native ``NSMenu`` trees from the surface-neutral menu model through
pyglet's bundled ``cocoapy`` (ctypes Objective-C bridge) — no new dependency.
Both native menu surfaces use it: the macOS global menu bar bridge
(``nuiitivet.menubar.nsmenu``) and the tray icon menu
(``nuiitivet.platform.tray_cocoa``), so every native surface renders the
model identically. ``key_equivalent`` is pure and imported and tested on
every platform; :class:`NSMenuBuilder`'s Objective-C imports happen lazily
and only on macOS.
"""

from __future__ import annotations

import logging
from dataclasses import replace
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from nuiitivet.common.logging_once import exception_once
from nuiitivet.input.codes import MOD_ALT, MOD_CTRL, MOD_META, MOD_SHIFT, resolve_modifiers
from nuiitivet.input.shortcut import Shortcut
from nuiitivet.observable import Disposable, StateBase, runtime

from .model import EntriesOrState, EntryPath, EntryReader, EntryState, MenuEntry, path_enabled, read_entries, read_value

logger = logging.getLogger(__name__)

# NSEvent modifier flags (stable Cocoa ABI values).
_NS_SHIFT = 1 << 17
_NS_CONTROL = 1 << 18
_NS_OPTION = 1 << 19
_NS_COMMAND = 1 << 20

#: Keys whose NSMenuItem key equivalent is a function-key code point.
_FUNCTION_KEY_CODEPOINTS: Dict[str, int] = {
    "up": 0xF700,
    "down": 0xF701,
    "left": 0xF702,
    "right": 0xF703,
    "home": 0xF729,
    "end": 0xF72B,
    "pageup": 0xF72C,
    "pagedown": 0xF72D,
    "delete": 0xF728,
}

#: Keys whose key equivalent is a control character.
_CONTROL_CHARACTERS: Dict[str, str] = {
    "escape": "\x1b",
    "enter": "\r",
    "tab": "\t",
    "space": " ",
    "backspace": "\x08",
}


def key_equivalent(shortcut: Shortcut) -> Tuple[str, int]:
    """Translate a :class:`Shortcut` to an ``NSMenuItem`` key equivalent.

    Returns:
        ``(key_equivalent, modifier_mask)`` — an empty key equivalent means
        the gesture has no macOS representation and the item gets no
        accelerator.
    """
    mods = resolve_modifiers(shortcut.modifiers)
    mask = 0
    if mods & MOD_SHIFT:
        mask |= _NS_SHIFT
    if mods & MOD_CTRL:
        mask |= _NS_CONTROL
    if mods & MOD_ALT:
        mask |= _NS_OPTION
    if mods & MOD_META:
        mask |= _NS_COMMAND

    key = shortcut.key
    if len(key) == 1:
        return key.lower(), mask
    if key.startswith("f") and key[1:].isdigit():
        number = int(key[1:])
        if 1 <= number <= 12:
            return chr(0xF704 + number - 1), mask
        return "", 0
    codepoint = _FUNCTION_KEY_CODEPOINTS.get(key)
    if codepoint is not None:
        return chr(codepoint), mask
    character = _CONTROL_CHARACTERS.get(key)
    if character is not None:
        return character, mask
    return "", 0


class _Level:
    """What the items of one ``NSMenu`` need for as long as they are in it."""

    def __init__(self, title: Optional[MenuEntry] = None, parents: EntryPath = ()) -> None:
        #: The entry whose ``enabled`` greys every item of the menu, if there is one.
        self.title = title
        #: The entries the menu is under, outermost first.
        self.parents = parents
        self.live = True
        self.tags: List[int] = []
        self.subscriptions: List[Disposable] = []
        #: Python-side references to the items, so nothing is collected while
        #: AppKit still points at it.
        self.retained: List[Any] = []
        self.submenus: List[_Level] = []


class NSMenuBuilder:
    """Builds native ``NSMenu`` trees from :class:`MenuEntry` entries.

    Owns everything a native menu needs beyond the model: the Objective-C
    action target, Python-side references keeping AppKit objects alive, and
    the subscriptions syncing State ``label`` / ``enabled`` / check
    changes into the items, and filling a menu again when a State of its
    entries changes. Shared by the global menu bar bridge and the tray
    icon so every native surface renders the model identically. ``activate``
    receives the :class:`MenuEntry` whose ``NSMenuItem`` fired, on the main
    thread. ``read`` says what an item shows. An entry with an intent has no
    State that tells when its handler changes, so AppKit asks about the items
    of its menu each time, before it opens the menu or matches a key
    equivalent (``validateMenuItem:``).
    """

    def __init__(
        self, activate: Callable[[MenuEntry], None], read: EntryReader = MenuEntry.resolved_state
    ) -> None:
        self._activate = activate
        self._read = read
        #: The entry of each item that fires, and the level it is in, by the item's tag.
        self._actions: Dict[int, Tuple[MenuEntry, _Level]] = {}
        self._next_tag = 0
        self._root = _Level()
        self._target: Any = None

    def new_menu(self, title: str, entries: EntriesOrState) -> Any:
        """Create an ``NSMenu`` titled ``title`` holding ``entries``, and following them if they are a State."""
        return self._new_menu(title, entries, self._root, _Level())

    def new_titled_menu(self, title: MenuEntry, entries: Sequence[MenuEntry], ns_item: Any) -> None:
        """Give ``ns_item``, a title of the menu bar, the menu of ``entries``, and make both follow ``title``.

        macOS opens a title whatever its item says, so a disabled ``title``
        shows as a menu that opens with every item greyed out.
        """
        from pyglet.libs.darwin.cocoapy import get_NSString

        menu = self._new_menu(title.resolved_label(), entries, self._root, _Level(title, (title,)))
        ns_item.setSubmenu_(menu)

        def rename(_dt: float = 0.0) -> None:
            for named in (ns_item, menu):
                named.setTitle_(get_NSString(title.resolved_label()))

        rename()
        if isinstance(title.label, StateBase):
            self._root.subscriptions.append(
                title.label.subscribe(lambda _value: runtime.clock.schedule_once(rename, 0.0))
            )

    def _new_menu(self, title: str, entries: EntriesOrState, parent: _Level, level: _Level) -> Any:
        """Create the menu of ``entries``, whose items belong to ``level``, for an item of ``parent``."""
        from pyglet.libs.darwin.cocoapy import ObjCClass, get_NSString

        menu = ObjCClass("NSMenu").alloc().initWithTitle_(get_NSString(title))
        parent.retained.append(menu)
        parent.submenus.append(level)
        self._fill(menu, read_entries(entries, "menu entries"), level)
        if isinstance(entries, StateBase):
            parent.subscriptions.append(entries.subscribe(self._refiller(menu, entries, level)))
        return menu

    def _refiller(self, menu: Any, entries: EntriesOrState, level: _Level) -> Callable[[Any], None]:
        """A State callback that fills ``menu`` again on the next clock tick, which runs on the main thread."""

        def refill(_dt: float = 0.0) -> None:
            if not level.live:
                return
            try:
                current = read_entries(entries, "menu entries")
                for _entry in MenuEntry.walk(current):  # An invalid submenu raises here, with the old items in place.
                    pass
                menu.removeAllItems()
                self._empty(level)
                self._fill(menu, current, level)
            except Exception:
                exception_once(logger, "nsmenu_refill_exc", "Filling a menu again raised")

        def on_change(_value: Any) -> None:
            runtime.clock.schedule_once(refill, 0.0)

        return on_change

    def _empty(self, level: _Level) -> None:
        """Drop what the items of ``level`` needed."""
        for submenu in level.submenus:
            submenu.live = False
            self._empty(submenu)
        for subscription in level.subscriptions:
            subscription.dispose()
        for tag in level.tags:
            self._actions.pop(tag, None)
        level.submenus, level.subscriptions, level.tags, level.retained = [], [], [], []

    def retain(self, *objs: Any) -> None:
        """Keep Python-side references alive for the builder's lifetime."""
        self._root.retained.extend(objs)

    def dispose(self) -> None:
        """Drop subscriptions and references; menus stay until replaced."""
        self._empty(self._root)
        self._target = None

    def _activated(self, tag: int) -> None:
        """An ``NSMenuItem`` fired (click or key equivalent)."""
        action = self._actions.get(tag)
        if action is None:
            return
        entry, level = action
        # The item follows a State on the next clock tick, so it may still show an entry disabled by now.
        if path_enabled((*level.parents, entry)):
            self._activate(entry)

    def _validate(self, ns_item: Any) -> bool:
        """AppKit is about to use ``ns_item``: bring it up to date and say if it is enabled."""
        action = self._actions.get(int(ns_item.tag()))
        if action is None:
            return True
        entry, level = action
        return self._show(entry, ns_item, level).enabled

    def _show(self, entry: MenuEntry, ns_item: Any, level: _Level) -> EntryState:
        """Give ``ns_item`` the label, the enabled state and the check of ``entry``, and return them."""
        from pyglet.libs.darwin.cocoapy import get_NSString

        state = self._read(entry)
        if level.title is not None and not read_value(level.title.enabled):
            state = replace(state, enabled=False)
        ns_item.setTitle_(get_NSString(state.label))
        ns_item.setEnabled_(state.enabled)
        if entry.submenu is None:
            ns_item.setState_(1 if state.checked else 0)
        return state

    def _fill(self, ns_menu: Any, entries: Sequence[MenuEntry], level: _Level) -> None:
        """Append ``entries`` (actions, separators, nested submenus) to the empty ``ns_menu``."""
        from pyglet.libs.darwin.cocoapy import ObjCClass, get_NSString, get_selector

        ns_menu.setAutoenablesItems_(_asks_before_use(entries))
        NSMenuItem = ObjCClass("NSMenuItem")

        for entry in entries:
            if entry.is_separator:
                ns_menu.addItem_(NSMenuItem.separatorItem())
                continue

            if entry.submenu is not None:
                holder = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                    get_NSString(entry.resolved_label()), None, get_NSString("")
                )
                level.retained.append(holder)
                below = _Level(parents=(*level.parents, entry))
                holder.setSubmenu_(self._new_menu(entry.resolved_label(), entry.submenu, level, below))
                self._show(entry, holder, level)
                ns_menu.addItem_(holder)
                self._observe(entry, holder, level)
                continue

            key, mask = ("", 0)
            if entry.shortcut is not None:
                key, mask = key_equivalent(entry.shortcut)
            ns_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                get_NSString(entry.resolved_label()),
                get_selector("nuiitivetMenuAction:"),
                get_NSString(key),
            )
            level.retained.append(ns_item)
            if mask:
                ns_item.setKeyEquivalentModifierMask_(mask)
            ns_item.setTarget_(self._ensure_target())
            tag, self._next_tag = self._next_tag, self._next_tag + 1
            ns_item.setTag_(tag)
            level.tags.append(tag)
            self._actions[tag] = (entry, level)
            self._show(entry, ns_item, level)
            ns_menu.addItem_(ns_item)
            self._observe(entry, ns_item, level)

    def _observe(self, entry: MenuEntry, ns_item: Any, level: _Level) -> None:
        """Wire the entry's State properties to the NSMenuItem's setters.

        States may fire off the UI thread; the setter is applied on the
        next clock tick, which runs on the main thread.
        """

        def apply(_dt: float = 0.0) -> None:
            try:
                self._show(entry, ns_item, level)
            except Exception:
                logger.debug("NSMenu item sync failed", exc_info=True)

        def on_change(_value: Any) -> None:
            runtime.clock.schedule_once(apply, 0.0)

        states = list(entry.live_states())
        if isinstance(entry.submenu, StateBase):
            states.append(entry.submenu)  # An entry with nothing in its submenu is disabled.
        if level.title is not None and isinstance(level.title.enabled, StateBase):
            states.append(level.title.enabled)
        for state in states:
            level.subscriptions.append(state.subscribe(on_change))

    def _ensure_target(self) -> Any:
        if self._target is None:
            target_class = _menu_target_class()
            self._target = target_class.alloc().init()
            self._target._builder = self  # read by nuiitivetMenuAction_
            self._root.retained.append(self._target)
        return self._target


def _asks_before_use(entries: Sequence[MenuEntry]) -> bool:
    """Whether AppKit asks about each item of the menu of ``entries`` before using it."""
    return any(entry.intent is not None for entry in entries)


_MENU_TARGET_CLASS: Any = None
# The implementation class MUST stay referenced for the lifetime of the
# process: the ObjCSubclass it holds owns the ctypes trampolines behind the
# registered IMPs, and letting it be collected leaves the Objective-C class
# pointing at freed function pointers (a segfault on the first menu click).
_MENU_TARGET_IMPLEMENTATION: Any = None


def _menu_target_class() -> Any:
    """Define (once) the Objective-C class receiving menu item actions."""
    global _MENU_TARGET_CLASS, _MENU_TARGET_IMPLEMENTATION
    if _MENU_TARGET_CLASS is not None:
        return _MENU_TARGET_CLASS

    from pyglet.libs.darwin.cocoapy import ObjCClass, ObjCSubclass

    class _Implementation:
        NuiitivetMenuTarget = ObjCSubclass("NSObject", "NuiitivetMenuTarget")

        @NuiitivetMenuTarget.method("v@")
        def nuiitivetMenuAction_(self, sender: Any) -> None:
            # cocoapy hands '@' arguments in as ObjCInstance already.
            builder: Optional[NSMenuBuilder] = getattr(self, "_builder", None)
            if builder is not None:
                builder._activated(int(sender.tag()))

        @NuiitivetMenuTarget.method("B@")
        def validateMenuItem_(self, item: Any) -> bool:
            builder: Optional[NSMenuBuilder] = getattr(self, "_builder", None)
            try:
                return builder is None or builder._validate(item)
            except Exception:
                exception_once(logger, "nsmenu_validate_exc", "Validating a menu item raised")
                return False

    _MENU_TARGET_IMPLEMENTATION = _Implementation
    _MENU_TARGET_CLASS = ObjCClass("NuiitivetMenuTarget")
    return _MENU_TARGET_CLASS
