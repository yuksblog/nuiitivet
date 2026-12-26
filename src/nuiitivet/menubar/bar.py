"""The in-app menu bar widget (the menu model's rendering everywhere but macOS).

Internal: apps register a model via ``Window(menu=...)`` and this widget is
created by the active slot (see ``slots.py``). Popups reuse the Material
``Menu`` machinery through a thin adapter, but their colors come from the
menu bar's own palette so a non-Material design system does not get
Material-colored popups.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Dict, List, Optional, Sequence, Tuple, TypeVar

from nuiitivet.common.logging_once import exception_once
from nuiitivet.input.shortcut import ShortcutBinding, ShortcutScope
from nuiitivet.layout.container import Container
from nuiitivet.layout.row import Row
from nuiitivet.layout.spacer import Spacer
from nuiitivet.material.interactive_widget import InteractiveWidget
from nuiitivet.material.menu import Menu, MenuDivider, MenuItem, SubMenuItem, return_focus_to_opener
from nuiitivet.material.styles.menu_style import MenuStyle
from nuiitivet.material.styles.text_style import TextStyle
from nuiitivet.material.symbols import Symbols
from nuiitivet.material.text import Text
from nuiitivet.modifiers.clickable import ClickableModifier
from nuiitivet.modifiers.key_shortcut import KeyShortcutModifier
from nuiitivet.observable import Disposable, StateBase
from nuiitivet.overlay.overlay import Overlay
from nuiitivet.overlay.overlay_position import OverlayPosition
from nuiitivet.rendering.sizing import Sizing
from nuiitivet.theme.theme import Theme
from nuiitivet.theme.type_scale import TypeScaleToken
from nuiitivet.widgeting.context_lookup import find_window
from nuiitivet.widgeting.widget import ComposableWidget, Widget
from nuiitivet.widgets.box import Box
from nuiitivet.widgets.interaction import FocusNode, FocusSource

from .controller import MenuBarController
from nuiitivet.menus import MenuEntry
from nuiitivet.menus.model import EntryReader, path_enabled

from .model import MenuBar
from .style import MenuBarStyle
from .theme_data import MenuBarThemeData

if TYPE_CHECKING:
    from nuiitivet.overlay.overlay_handle import OverlayHandle

logger = logging.getLogger(__name__)


class MenuBarWidget(ComposableWidget):
    """Renders a :class:`~nuiitivet.menubar.MenuBar` model as a horizontal bar.

    Created by the active menu bar slot; not part of the public API. Owns the
    open-popup state, the popup adapter, and the model's shortcut bindings
    (registered app-wide with ``ShortcutScope.MOUNT`` for as long as this bar
    is mounted).
    """

    def __init__(self, model: MenuBar) -> None:
        super().__init__()
        self._model = model
        #: The top-level entries the bar was built with.
        self._items: Tuple[MenuEntry, ...] = ()
        self._entry_subscriptions: List[Disposable] = []
        self._style = model.style or MenuBarStyle()
        self._palette = MenuBarThemeData()
        self._top_widgets: Dict[int, "_MenuBarTopItem"] = {}
        self._open_index: Optional[int] = None
        self._opened_from_keyboard = False
        self._handle: Optional["OverlayHandle[object]"] = None
        self._popup: Optional[Widget] = None
        #: The entry each item of the open menu shows, submenus included.
        self._shown_entries: Dict[Widget, MenuEntry] = {}
        self._open_subscriptions: List[object] = []

    # ---- Build -------------------------------------------------------------

    def build(self) -> Widget:
        # Reading the theme here registers this widget as a theme reader, so a
        # theme change rebuilds the bar with the new palette; the ColorSpec
        # tokens passed to children resolve at paint time for light/dark.
        theme = Theme.of(self)
        self._palette = self._style.merged_palette(theme.extension(MenuBarThemeData))

        self._items = self._model.resolved_items()
        self._top_widgets = {}
        children: List[Widget] = []
        for index, item in enumerate(self._items):
            if item.is_separator:
                continue
            top = _shows(_MenuBarTopItem(self, index, item, self._palette, self._style), item)
            self._top_widgets[index] = top
            children.append(top)
        if not children:
            return Spacer(width=0, height=0)

        row = Row(
            children=children,
            gap=self._style.item_gap,
            cross_alignment="center",
            height=Sizing.weight(),
        )
        pad = self._style.bar_horizontal_padding
        content = Container(
            child=row,
            width=Sizing.weight(),
            height=Sizing.weight(),
            padding=(pad, 0, pad, 0),
            alignment="center-left",
        )
        bar: Widget = Box(
            child=content,
            width=Sizing.weight(),
            height=Sizing.fixed(self._style.bar_height),
            background_color=self._palette.bar_background,
        )
        # The overlay never sees a click on the bar, so the bar closes the menu itself.
        bar = bar.modifier(ClickableModifier(self.close_menu, any_button=True))

        for binding in self._collect_bindings(self._items):
            bar = bar.modifier(KeyShortcutModifier(binding))
        return bar

    def _collect_bindings(
        self, items: Sequence[MenuEntry], parents: Tuple[MenuEntry, ...] = ()
    ) -> List[ShortcutBinding]:
        bindings: List[ShortcutBinding] = []
        for item in items:
            if item.is_separator:
                continue
            if item.submenu is not None:
                bindings.extend(self._collect_bindings(item.resolved_submenu(), (*parents, item)))
            elif item.shortcut is not None:
                bindings.append(
                    ShortcutBinding(item.shortcut, self._make_trigger(item, parents), ShortcutScope.MOUNT)
                )
        return bindings

    def _make_trigger(self, item: MenuEntry, parents: Tuple[MenuEntry, ...]):
        def fire() -> None:
            if path_enabled(parents) and self._entry_reader()(item).enabled:
                self.activate(item)

        return fire

    def on_mount(self) -> None:
        super().on_mount()
        self._follow_entries()

    def on_unmount(self) -> None:
        self._unfollow_entries()
        self._close(return_focus=False)
        super().on_unmount()

    # ---- Entries that come and go -----------------------------------------------

    def _follow_entries(self) -> None:
        states = MenuEntry.tree_entry_lists(self._model.items)
        self._unfollow_entries()
        self._entry_subscriptions = [state.subscribe(self._entries_changed) for state in states]

    def _unfollow_entries(self) -> None:
        subscriptions, self._entry_subscriptions = self._entry_subscriptions, []
        for subscription in subscriptions:
            subscription.dispose()

    def _entries_changed(self, _value: object) -> None:
        """Build the bar with the entries as they are now, and keep the open menu and the focus."""
        try:
            items = self._model.resolved_items()
            self._follow_entries()
        except Exception:
            exception_once(logger, "menubar_entries_exc", "Showing the changed entries of a menu bar raised")
            return
        before, open_index = self._items, self._open_index
        focused = self._focused_title()
        self.rebuild()
        if focused is not None:
            self._focus_title(before, *focused)
        if open_index is None:
            return
        self._open_index = place = _place_of(before[open_index], open_index, items)
        if place is not None and items[place].submenu is not None and items[place].resolved_enabled():
            self._refresh_open_menu()
            return
        self._close_without_title(before, open_index)

    def disable_title(self, title: "_MenuBarTopItem") -> None:
        """Disable ``title``, close its menu if it is open, and pass its focus to the title nearest to it."""
        focused = self._focused_title()
        title.disabled = True
        if focused is not None and self._top_widgets[focused[0]] is title:
            self._focus_title(self._items, *focused)
        index = self._open_index
        if index is not None and self._top_widgets.get(index) is title:
            self._close_without_title(self._items, index)

    def _close_without_title(self, before: Sequence[MenuEntry], index: int) -> None:
        """Close the menu of ``before[index]``, whose title is gone or disabled."""
        # The focus goes to the title that takes the place of the menu's.
        popup = self._popup
        returns_focus = self._opened_from_keyboard and isinstance(popup, Menu) and popup._holds_focus()
        self._close(return_focus=False)
        if returns_focus:
            self._focus_title(before, index, FocusSource.KEYBOARD)

    def _focused_title(self) -> Optional[Tuple[int, FocusSource]]:
        """The index of the title that holds the focus, and the source it was focused under."""
        window = find_window(self)
        for index, top in self._top_widgets.items():
            node = top.get_node(FocusNode)
            if window is not None and isinstance(node, FocusNode) and window._focused_node is node:
                return index, node.focus_source
        return None

    def _focus_title(self, before: Sequence[MenuEntry], index: int, source: FocusSource) -> None:
        """Focus the title of the entry that was ``before[index]``, or the one nearest to its place."""
        enabled = [at for at, top in self._top_widgets.items() if not top.disabled]
        if not enabled:
            return
        place = _place_of(before[index], index, self._items)
        node = self._top_widgets[
            place if place in enabled else min(enabled, key=lambda at: abs(at - index))
        ].get_node(FocusNode)
        if isinstance(node, FocusNode):
            node.request_focus(source)

    # ---- Activation ----------------------------------------------------------

    def activate(self, item: MenuEntry) -> None:
        """Activate an action item: close the menu, then run its command.

        The command itself (checked toggling, standard-item intents,
        ``on_select``) is the controller's shared activation path.
        """
        self.close_menu()
        controller = self._controller()
        if controller is not None:
            controller.activate(item)

    def _controller(self) -> Optional[MenuBarController]:
        window = find_window(self)
        return getattr(window, "_menubar_controller", None)

    def _entry_reader(self) -> EntryReader:
        controller = self._controller()
        return controller.entry_reader() if controller is not None else MenuEntry.resolved_state

    def contains(self, widget: Widget) -> bool:
        """True if ``widget`` is in this bar or in the menu it has open."""
        if isinstance(self._popup, Menu) and self._popup._contains(widget):
            return True
        current: Optional[Widget] = widget
        while current is not None:
            if current is self:
                return True
            current = getattr(current, "_parent", None)
        return False

    # ---- Popup management ------------------------------------------------------

    def toggle_menu(self, index: int, *, via_keyboard: bool = False) -> None:
        if self._open_index == index:
            self.close_menu()
        else:
            self.open_menu(index, via_keyboard=via_keyboard)

    def open_menu(self, index: int, *, via_keyboard: bool = False) -> None:
        """Open the popup for a top-level item (or activate an action item)."""
        self._open(index, from_keyboard=via_keyboard, focus_first=via_keyboard)

    def _open(
        self,
        index: int,
        *,
        from_keyboard: bool,
        focus_first: bool = False,
        replaced: Optional["_OpenMenu"] = None,
        autofocus: bool = True,
    ) -> None:
        """Open the popup for ``index``.

        ``focus_first`` focuses the first enabled item. ``replaced`` is what
        was open and focused in the popup this one replaces: the new popup
        opens the same submenus, and focuses the item of the same entry. When
        that entry is gone or disabled, it focuses the item in its place, or
        the enabled item nearest after it, else before it. ``autofocus=False``
        leaves the focus where it is, for a popup that replaces one that held
        no focus.
        """
        item = self._items[index]
        if item.is_separator or not item.resolved_enabled():
            return
        if item.submenu is None:
            self.activate(item)
            return

        # The menu opening next takes the focus.
        self._close(return_focus=False)

        try:
            overlay = Overlay.of(self, root=True)
        except RuntimeError:
            return

        top = self._top_widgets.get(index)
        if top is None:
            return

        entries = item.resolved_submenu()
        self._shown_entries = {}
        popup = _MenuBarPopup(self, self._build_popup_entries(entries, self._entry_reader()), autofocus=autofocus)
        focused = replaced.focused_among(entries) if replaced is not None else None
        popup._open_near(focused)
        # Set before the popup mounts: it takes the focus then, and contains() must know it.
        self._popup = popup
        position = OverlayPosition.anchored(
            lambda: self._title_rect(index),
            target_anchor="bottom-left",
            content_anchor="top-left",
            offset=(0.0, 0.0),
        )
        self._handle = overlay.show(
            popup,
            passthrough=False,
            dismiss_on_outside_tap=True,
            # The titles stay reachable under an open menu: hovering one switches menus.
            passthrough_rect=lambda: self.global_visual_rect,
            position=position,
        )
        self._open_index = index
        self._opened_from_keyboard = from_keyboard
        top.set_open(True)
        if focus_first:
            popup.focus_first_item()
        elif replaced is not None:
            # Shown on a mounted overlay, the item is mounted already.
            popup._materialize_in_place()
            if focused is not None:
                popup._focus_open_item(replaced.source)
            self._reopen_submenu(popup, replaced)
        self._subscribe_open_items(entries)

    def _title_rect(self, index: int) -> Optional[Tuple[float, float, float, float]]:
        top = self._top_widgets.get(index)
        return top.global_visual_rect if top is not None else None

    def close_menu(self) -> None:
        """Close the open popup, if any, and clear the bar's open state.

        The focus goes back to the menu's title, as in the WAI-ARIA menubar
        pattern, when the menu was opened from the keyboard or is closed by a
        key. A menu the pointer opened and closed leaves no focus behind.
        """
        self._close(return_focus=True)

    def _close(self, *, return_focus: bool) -> None:
        handle, self._handle = self._handle, None
        popup, self._popup = self._popup, None
        index, self._open_index = self._open_index, None
        from_keyboard, self._opened_from_keyboard = self._opened_from_keyboard, False
        if index is not None:
            top = self._top_widgets.get(index)
            if top is not None:
                top.set_open(False)
                if return_focus:
                    menu = popup if isinstance(popup, Menu) else None
                    return_focus_to_opener(top, menu, opened_from_keyboard=from_keyboard)
        self._dispose_open_subscriptions()
        if handle is not None:
            handle.close()

    def popup_gone(self, popup: Widget) -> None:
        """The popup left the tree: clear the bar's open state if the bar did not close it itself.

        An outside tap closes it, and so does the end of the overlay it is shown on.
        """
        if self._popup is popup:
            self._handle = None
            self.close_menu()

    def switch(self, direction: int) -> bool:
        """Open the adjacent top-level menu (popup Left/Right), wrapping."""
        if self._open_index is None:
            return False
        candidates = [
            index
            for index, item in enumerate(self._items)
            if item.submenu is not None and item.resolved_enabled()
        ]
        if len(candidates) < 2 or self._open_index not in candidates:
            return False
        at = candidates.index(self._open_index)
        self.open_menu(candidates[(at + direction) % len(candidates)], via_keyboard=True)
        return True

    def top_item_hovered(self, index: int) -> None:
        """Hover-switch: while a menu is open, hovering another title opens it."""
        if self._open_index is not None and self._open_index != index:
            item = self._items[index]
            if item.submenu is not None and item.resolved_enabled():
                self.open_menu(index)

    # ---- Live updates while open -------------------------------------------------

    def _subscribe_open_items(self, items: Sequence[MenuEntry]) -> None:
        """Refresh the open popup when a visible item's property changes."""

        def on_change(_value) -> None:
            self._refresh_open_menu()

        controller = self._controller()
        states = controller.live_states(items) if controller is not None else MenuEntry.tree_live_states(items)
        for state in states:
            self._open_subscriptions.append(state.subscribe(on_change))

    def _dispose_open_subscriptions(self) -> None:
        subscriptions, self._open_subscriptions = self._open_subscriptions, []
        for subscription in subscriptions:
            dispose = getattr(subscription, "dispose", None)
            if callable(dispose):
                dispose()

    def _refresh_open_menu(self) -> None:
        popup = self._popup
        if self._open_index is None or not isinstance(popup, Menu):
            return
        self._open(
            self._open_index,
            from_keyboard=self._opened_from_keyboard,
            replaced=self._describe(popup),
            autofocus=popup._holds_focus(),
        )

    def _describe(self, menu: Menu) -> "_OpenMenu":
        """What is open and focused in ``menu``, in terms of its entries."""
        focused: Optional[int] = None
        submenu: Optional[Tuple[int, _OpenMenu]] = None
        for position, item in enumerate(menu._focusable_items):
            if item.state.focused:
                focused = position
            shown = item._shown_submenu() if isinstance(item, SubMenuItem) else None
            if shown is not None:
                submenu = position, self._describe(shown)
                if shown._holds_item_focus():
                    focused = position
        entries = tuple(self._shown_entries[item] for item in menu._focusable_items)
        return _OpenMenu(entries, focused, menu._focused_source(), submenu)

    def _reopen_submenu(self, menu: Menu, replaced: "_OpenMenu") -> None:
        """Open the submenus of ``menu`` that were open in the menu it replaces, and focus the item that was focused."""
        if replaced.submenu is None:
            return
        position, description = replaced.submenu
        items = menu._focusable_items
        place = _place_of(replaced.entries[position], position, [self._shown_entries[item] for item in items])
        item = items[place] if place is not None else None
        if not isinstance(item, SubMenuItem) or item.disabled:
            return
        shown = item._reopen_submenu()
        if shown is None:
            return
        shown._materialize_in_place()
        focused = description.focused_among([self._shown_entries[item] for item in shown._focusable_items])
        if focused is not None:
            shown._open_near(focused)
            shown._focus_open_item(description.source)
        self._reopen_submenu(shown, description)

    # ---- Popup adapter ----------------------------------------------------------

    def _build_popup_entries(self, items: Sequence[MenuEntry], read: EntryReader) -> list:
        """Translate model items into Material Menu widgets, each showing what ``read`` says.

        The Material widgets' public API is unchanged; only their colors are
        supplied from the menu bar palette via the derived ``MenuStyle``.
        """
        # One checkable entry indents every label of its popup, so no label
        # moves when a check appears or moves.
        states = [read(item) for item in items]
        reserve_check = any(state.checked is not None for state in states)
        entries: list = []
        for item, state in zip(items, states):
            if item.is_separator:
                entries.append(MenuDivider())
                continue
            if item.submenu is not None:
                entries.append(
                    SubMenuItem(
                        state.label,
                        items=self._build_popup_entries(item.resolved_submenu(), read),
                        reserve_leading_icon=reserve_check,
                        disabled=not state.enabled,
                    )
                )
            else:
                entries.append(
                    MenuItem(
                        state.label,
                        on_click=self._make_popup_activate(item),
                        disabled=not state.enabled,
                        leading_icon=Symbols.check if state.checked else None,
                        reserve_leading_icon=reserve_check,
                        trailing_text=item.shortcut.display if item.shortcut is not None else None,
                    )
                )
            self._shown_entries[_shows(entries[-1], item)] = item
        return entries

    def _make_popup_activate(self, item: MenuEntry):
        def on_click() -> None:
            self.activate(item)

        return on_click

    def popup_style(self) -> MenuStyle:
        """Derive the popup ``MenuStyle`` from the menu bar palette."""
        palette = self._palette
        return MenuStyle(
            background=palette.popup_background,
            label_color=palette.popup_foreground,
            icon_color=palette.popup_foreground,
            trailing_text_color=palette.popup_accelerator,
            disabled_color=palette.popup_disabled_foreground,
            state_layer_color=palette.popup_state_layer,
            divider_color=palette.popup_divider,
            corner_radius=self._style.popup_corner_radius,
            min_width=self._style.popup_min_width,
        )


_W = TypeVar("_W", bound=Widget)


def _shows(widget: _W, entry: MenuEntry) -> _W:
    """``widget``, given the construction site the dev runner recorded on ``entry``, the entry it shows.

    A jump from the widget then opens the ``MenuEntry(...)`` call. Nothing is
    copied when no site was recorded.
    """
    site = getattr(entry, "_source_site", None)
    if site is not None:
        setattr(widget, "_source_site", site)
    return widget


def _place_of(entry: MenuEntry, index: int, entries: Sequence[MenuEntry]) -> Optional[int]:
    """The index in ``entries`` of the one ``entry`` stands for now, or ``None`` when it is gone.

    A State that maps its value to entries makes new ones at each change, so an
    entry with the same label counts as the same, the one still at ``index``
    first.
    """
    for at, candidate in enumerate(entries):
        if candidate is entry:
            return at
    label = entry.resolved_label()
    same = [at for at, candidate in enumerate(entries) if candidate.resolved_label() == label]
    return min(same, key=lambda at: abs(at - index)) if same else None


@dataclass(frozen=True)
class _OpenMenu:
    """What was open and focused in a menu that a new one replaces.

    Positions count the entries without the separators. ``focused`` is the item
    that held the focus, or the one whose submenu did.
    """

    entries: Tuple[MenuEntry, ...]
    focused: Optional[int]
    source: FocusSource
    submenu: Optional[Tuple[int, "_OpenMenu"]]

    def focused_among(self, entries: Sequence[MenuEntry]) -> Optional[int]:
        """The position in ``entries`` that takes the focus: the same entry, else the one in its place."""
        if self.focused is None:
            return None
        items = [entry for entry in entries if not entry.is_separator]
        if not items:
            return None
        place = _place_of(self.entries[self.focused], self.focused, items)
        return place if place is not None else min(self.focused, len(items) - 1)


class _MenuBarTopItem(InteractiveWidget):
    """One top-level bar entry: a clickable title that opens its popup."""

    def __init__(
        self,
        bar: MenuBarWidget,
        index: int,
        item: MenuEntry,
        palette: MenuBarThemeData,
        style: MenuBarStyle,
    ) -> None:
        self._bar = bar
        self._index = index
        self._item = item
        self._palette = palette
        label = item.label if isinstance(item.label, StateBase) else item.resolved_label()
        disabled = not item.resolved_enabled()
        self._text = Text(
            label,
            style=self._text_style(disabled),
            type_scale=TypeScaleToken.from_size(style.label_size),
        )
        pad = style.item_horizontal_padding
        super().__init__(
            child=Container(
                child=self._text,
                height=Sizing.weight(),
                padding=(pad, 0, pad, 0),
                alignment="center",
            ),
            on_click=lambda: bar.toggle_menu(index),
            on_hover=self._handle_hover,
            disabled=disabled,
            state_layer_color=palette.bar_state_layer,
            height=Sizing.weight(),
            corner_radius=style.item_corner_radius,
        )
        if isinstance(item.enabled, StateBase):
            # Held by this widget, so no subscription outlives its mount.
            self._observe(item.enabled, self._apply_enabled)

    def _text_style(self, disabled: bool) -> TextStyle:
        return TextStyle(color=self._palette.bar_disabled_foreground if disabled else self._palette.bar_foreground)

    def _apply_enabled(self, _enabled: bool) -> None:
        disabled = not self._item.resolved_enabled()
        if disabled and not self.disabled:
            self._bar.disable_title(self)
        else:
            self.disabled = disabled

    def _apply_disabled(self, value: bool) -> None:
        super()._apply_disabled(value)
        # The text replays its last recording until it is invalidated itself.
        self._text._style = self._text_style(self.disabled)
        self._text.invalidate()

    def _handle_hover(self, hovered: bool) -> None:
        if hovered:
            self._bar.top_item_hovered(self._index)

    def set_open(self, is_open: bool) -> None:
        """Highlight the title while its menu is open."""
        self.bgcolor = self._palette.bar_open_background if is_open else None
        self.invalidate()

    def on_key_event(self, key: str, modifier_keys: int = 0) -> bool:
        if self.disabled:
            return False
        if key == "down":
            self._bar.open_menu(self._index, via_keyboard=True)
            return True
        if key in ("enter", "space"):
            self._bar.toggle_menu(self._index, via_keyboard=True)
            return True
        return super().on_key_event(key, modifier_keys)


class _MenuBarPopup(Menu):
    """The top-level popup: a Material Menu that also walks the bar.

    Unconsumed Left/Right at the top popup level switch to the adjacent
    top-level menu — ``Menu`` itself only consumes them for entering and
    leaving a submenu.
    """

    def __init__(self, bar: MenuBarWidget, entries: list, *, autofocus: bool = True) -> None:
        self._bar = bar
        super().__init__(entries, on_dismiss=bar.close_menu, style=bar.popup_style(), autofocus=autofocus)

    def on_key_event(self, key: str, modifier_keys: int = 0) -> bool:
        if super().on_key_event(key, modifier_keys):
            return True
        key_name = str(key).lower()
        if key_name == "left":
            return self._bar.switch(-1)
        if key_name == "right":
            return self._bar.switch(1)
        return False

    def on_unmount(self) -> None:
        super().on_unmount()
        self._bar.popup_gone(self)
