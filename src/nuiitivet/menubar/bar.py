"""The in-app menu bar widget (the menu model's rendering everywhere but macOS).

Internal: apps register a model via ``Window(menu=...)`` and this widget is
created by the active slot (see ``slots.py``). Popups reuse the Material
``Menu`` machinery through a thin adapter, but their colors come from the
menu bar's own palette so a non-Material design system does not get
Material-colored popups.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Dict, List, Optional, Sequence

from nuiitivet.input.shortcut import ShortcutBinding, ShortcutScope
from nuiitivet.layout.container import Container
from nuiitivet.layout.row import Row
from nuiitivet.material.interactive_widget import InteractiveWidget
from nuiitivet.material.menu import Menu, MenuDivider, MenuItem, SubMenuItem, return_focus_to_opener
from nuiitivet.material.styles.menu_style import MenuStyle
from nuiitivet.material.styles.text_style import TextStyle
from nuiitivet.material.symbols import Symbols
from nuiitivet.material.text import Text
from nuiitivet.modifiers.clickable import ClickableModifier
from nuiitivet.modifiers.key_shortcut import KeyShortcutModifier
from nuiitivet.observable import StateBase
from nuiitivet.overlay.overlay import Overlay
from nuiitivet.overlay.overlay_position import OverlayPosition
from nuiitivet.rendering.sizing import Sizing
from nuiitivet.theme.theme import Theme
from nuiitivet.theme.type_scale import TypeScaleToken
from nuiitivet.widgeting.widget import ComposableWidget, Widget
from nuiitivet.widgets.box import Box
from nuiitivet.widgets.interaction import FocusSource

from .controller import MenuBarController
from nuiitivet.menus import MenuEntry
from nuiitivet.menus.model import EntryReader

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
        self._style = model.style or MenuBarStyle()
        self._palette = MenuBarThemeData()
        self._top_widgets: Dict[int, "_MenuBarTopItem"] = {}
        self._open_index: Optional[int] = None
        self._opened_from_keyboard = False
        self._handle: Optional["OverlayHandle[object]"] = None
        self._popup: Optional[Widget] = None
        self._open_subscriptions: List[object] = []

    # ---- Build -------------------------------------------------------------

    def build(self) -> Widget:
        # Reading the theme here registers this widget as a theme reader, so a
        # theme change rebuilds the bar with the new palette; the ColorSpec
        # tokens passed to children resolve at paint time for light/dark.
        theme = Theme.of(self)
        self._palette = self._style.merged_palette(theme.extension(MenuBarThemeData))

        self._top_widgets = {}
        children: List[Widget] = []
        for index, item in enumerate(self._model.items):
            if item.is_separator:
                continue
            top = _MenuBarTopItem(self, index, item, self._palette, self._style)
            self._top_widgets[index] = top
            children.append(top)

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
        bar = ClickableModifier(self.close_menu, any_button=True).apply(bar)

        for binding in self._collect_bindings(self._model.items):
            bar = KeyShortcutModifier(binding).apply(bar)
        return bar

    def _collect_bindings(self, items: Sequence[MenuEntry]) -> List[ShortcutBinding]:
        bindings: List[ShortcutBinding] = []
        for item in items:
            if item.is_separator:
                continue
            if item.submenu is not None:
                bindings.extend(self._collect_bindings(item.submenu))
            elif item.shortcut is not None:
                bindings.append(
                    ShortcutBinding(item.shortcut, self._make_trigger(item), ShortcutScope.MOUNT)
                )
        return bindings

    def _make_trigger(self, item: MenuEntry):
        def fire() -> None:
            if self._entry_reader()(item).enabled:
                self.activate(item)

        return fire

    def on_unmount(self) -> None:
        self._close(return_focus=False)
        super().on_unmount()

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
        from nuiitivet.widgeting.context_lookup import find_window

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
        rebuilt_from: Optional[int] = None,
        rebuilt_source: FocusSource = FocusSource.KEYBOARD,
        autofocus: bool = True,
    ) -> None:
        """Open the popup for ``index``.

        ``focus_first`` focuses the first enabled item. ``rebuilt_from`` is the
        position of the item that held the focus in the popup this one
        replaces; the new popup focuses the item at that position, or the
        enabled item nearest after it, else before it, under
        ``rebuilt_source``, the source the replaced item was focused under.
        ``autofocus=False`` leaves the focus where it is, for a popup that
        replaces one that held no focus.
        """
        item = self._model.items[index]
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
        if top is None or top.global_visual_rect is None:
            return

        entries = self._build_popup_entries(item.submenu, self._entry_reader())
        popup = _MenuBarPopup(self, entries, autofocus=autofocus)
        popup._open_near(rebuilt_from)
        # Set before the popup mounts: it takes the focus then, and contains() must know it.
        self._popup = popup
        position = OverlayPosition.anchored(
            lambda: top.global_visual_rect,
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
        elif rebuilt_from is not None:
            # Shown on a mounted overlay, the item is mounted already.
            popup._focus_open_item(rebuilt_source)
        self._subscribe_open_items(item.submenu)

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
        """The popup left the tree: sync the bar state on a real dismissal.

        An unmount alone is not a dismissal: the popup also leaves the tree when
        the overlay's own host does, with the entry still open. Only an entry
        whose result is settled (``handle.done()``: the outside tap) has
        actually closed under us.
        """
        if self._popup is popup and self._handle is not None and self._handle.done():
            self._handle = None
            self.close_menu()

    def switch(self, direction: int) -> bool:
        """Open the adjacent top-level menu (popup Left/Right), wrapping."""
        if self._open_index is None:
            return False
        candidates = [
            index
            for index, item in enumerate(self._model.items)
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
            item = self._model.items[index]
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
        if self._open_index is None:
            return
        popup = self._popup
        rebuilt_from: Optional[int] = None
        rebuilt_source = FocusSource.KEYBOARD
        held_focus = False
        if isinstance(popup, Menu) and popup._holds_focus():
            held_focus = True
            rebuilt_from = popup._focused_position()
            rebuilt_source = popup._focused_source()
        self._open(
            self._open_index,
            from_keyboard=self._opened_from_keyboard,
            rebuilt_from=rebuilt_from,
            rebuilt_source=rebuilt_source,
            autofocus=held_focus,
        )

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
            elif item.submenu is not None:
                entries.append(
                    SubMenuItem(
                        state.label,
                        items=self._build_popup_entries(item.submenu, read),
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
        self._open_background = palette.bar_open_background
        label = item.label if isinstance(item.label, StateBase) else item.resolved_label()
        text = Text(
            label,
            style=TextStyle(color=palette.bar_foreground),
            type_scale=TypeScaleToken.from_size(style.label_size),
        )
        pad = style.item_horizontal_padding
        super().__init__(
            child=Container(
                child=text,
                height=Sizing.weight(),
                padding=(pad, 0, pad, 0),
                alignment="center",
            ),
            on_click=lambda: bar.toggle_menu(index),
            on_hover=self._handle_hover,
            disabled=not item.resolved_enabled(),
            state_layer_color=palette.bar_state_layer,
            height=Sizing.weight(),
            corner_radius=style.item_corner_radius,
        )
        if isinstance(item.enabled, StateBase):
            # Held by this widget, so no subscription outlives its mount.
            self._observe(item.enabled, self._apply_enabled)

    def _apply_enabled(self, enabled: bool) -> None:
        self.disabled = not bool(enabled)

    def _handle_hover(self, hovered: bool) -> None:
        if hovered:
            self._bar.top_item_hovered(self._index)

    def set_open(self, is_open: bool) -> None:
        """Highlight the title while its menu is open."""
        self.bgcolor = self._open_background if is_open else None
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
