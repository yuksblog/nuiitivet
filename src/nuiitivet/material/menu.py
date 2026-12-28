"""Material Design 3 Vertical Menu widgets."""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable, Sequence

from nuiitivet.rendering.padding import PaddingLike, parse_padding
from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.layout.measure import preferred_size as measure_preferred_size
from nuiitivet.layout.row import Row
from nuiitivet.layout.spacer import Spacer
from nuiitivet.material.divider import HorizontalDivider
from nuiitivet.material.icon import Icon, IconLike
from nuiitivet.material.interactive_widget import InteractiveWidget
from nuiitivet.material.styles.divider_style import DividerStyle
from nuiitivet.material.styles.icon_style import IconStyle
from nuiitivet.material.styles.menu_style import MenuStyle
from nuiitivet.material.theme.form_factor import density_shrink, form_factor_of
from nuiitivet.material.styles.text_style import TextStyle
from nuiitivet.theme.type_scale import TypeScale
from nuiitivet.material.symbols import Symbols
from nuiitivet.material.text import Text
from nuiitivet.observable import runtime
from nuiitivet.overlay.overlay import Overlay
from nuiitivet.overlay.overlay_position import OverlayPosition
from nuiitivet.material.theme.elevation import elevation_shadows
from nuiitivet.rendering.sizing import Sizing
from nuiitivet.theme.resolver import with_opacity
from nuiitivet.theme.theme import Theme
from nuiitivet.theme.types import ColorSpec
from nuiitivet.widgeting.context_lookup import find_window
from nuiitivet.widgets.interaction import (
    FocusNode,
    FocusScope,
    FocusSource,
    FocusTraversalPolicy,
    InteractionHostMixin,
)
from nuiitivet.widgets.semantics import Semantics, SemanticsNode, SemanticsRole
from nuiitivet.widgeting.callbacks import VoidCallback, invoke_event_handler
from nuiitivet.widgeting.shown import WorksWhileShown, stays_shown
from nuiitivet.widgeting.widget import Widget

if TYPE_CHECKING:
    from nuiitivet.input.pointer import PointerEvent
    from nuiitivet.overlay.overlay_handle import OverlayHandle


def _disabled_color(color: ColorSpec, disabled_color: ColorSpec, disabled: bool, *, opacity: float) -> ColorSpec:
    if disabled:
        return with_opacity(disabled_color, opacity)
    return color


_DENSITY_FLOOR = -3


class MenuDivider:
    """Sentinel that renders a horizontal divider inside a Menu."""


class _MenuTraversalPolicy(FocusTraversalPolicy):
    """Traversal policy for a Menu: the members are its enabled items.

    Tab and the arrow keys both rove them. Stepping past the last item (or before
    the first) is the boundary, and there a popup dismisses itself while an inline
    menu lets Tab escape to the next widget in the page.
    """

    def __init__(self, menu: "Menu") -> None:
        self._menu = menu

    def members(self) -> Sequence[MenuItem]:
        return [item for item in self._menu._focusable_items if not item.disabled]

    def current_index(self) -> int:
        focused = self._menu._focused_item()
        members = self.members()
        if focused is None or focused not in members:
            return -1
        return members.index(focused)

    def set_current(self, index: int) -> None:
        members = self.members()
        if 0 <= index < len(members):
            self._menu._focus_item(members[index])

    def on_boundary(self, direction: int) -> bool:
        # A popup menu is left by dismissing it. An inline menu stays put and is
        # a single Tab stop in the page, so Tab escapes to the next widget.
        if not self._menu._is_popup():
            return False
        self._menu._dismiss()
        return True


class MenuItem(InteractiveWidget):
    """Material Design 3 menu item widget."""

    def __init__(
        self,
        label: str,
        *,
        on_click: Callable[[], None] | None = None,
        disabled: bool = False,
        leading_icon: IconLike | None = None,
        reserve_leading_icon: bool = False,
        trailing_icon: IconLike | None = None,
        trailing_text: str | None = None,
        padding: PaddingLike = 0,
        key: str | None = None,
    ) -> None:
        """Initialize MenuItem.

        The item height is MD3-fixed (list-item token), so it is not a
        constructor parameter; customize it via ``MenuStyle.item_height``
        (SIZE_POLICY: MD3 fixes the axis -> style only).

        Args:
            label: Item label. In a menu too narrow for it, it is cut with an
                ellipsis; the icons and ``trailing_text`` stay whole.
            on_click: Click callback.
            disabled: Whether this item is disabled.
            leading_icon: Optional leading icon.
            reserve_leading_icon: Whether the item keeps the leading icon's
                space when ``leading_icon`` is None. Its label then starts
                where the label of an item with an icon starts.
            trailing_icon: Optional trailing icon, such as a submenu arrow.
            trailing_text: Optional trailing text, such as a keyboard shortcut.
                Giving it together with ``trailing_icon`` raises ``TypeError``.
            padding: Insets from the allocated rect to the item.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        if trailing_icon is not None and trailing_text is not None:
            raise TypeError("MenuItem takes trailing_icon or trailing_text, not both")
        self.label = label
        self.leading_icon = leading_icon
        self._reserve_leading_icon = reserve_leading_icon
        self.trailing_icon = trailing_icon
        self.trailing_text = trailing_text
        self._menu_style: MenuStyle = MenuStyle.standard()
        self._owner_menu: Menu | None = None
        self._selected = False
        self._leading_icon_widget: Icon | None = None
        self._label_widget: Text | None = None
        self._trailing_text_widget: Text | None = None
        self._trailing_icon_widget: Icon | None = None
        self._content_row: Row | None = None
        self._content_container: Container | None = None
        self._content_icon_size: int | None = None

        # The item height is MD3-fixed, so the fixed sizing carries the padding band.
        _l, pad_top, _r, pad_bottom = parse_padding(padding if padding is not None else 0)
        resolved_height = Sizing.fixed(self._menu_style.item_height + pad_top + pad_bottom)

        super().__init__(
            child=Text(label),
            on_click=on_click,
            on_hover=self._handle_hover_change,
            on_press=self._handle_press,
            on_release=self._handle_release,
            disabled=disabled,
            state_layer_color=self._menu_style.state_layer_color,
            width=Sizing.weight(),
            height=resolved_height,
            background_color=None,
            padding=padding if padding is not None else 0,
            corner_radius=0,
            # The enclosing Menu's FocusScope moves focus between the items; the
            # global Tab sequence must not stop on them (WAI-ARIA menu pattern).
            traversable=False,
            key=key,
        )
        self._build_content(self._menu_style)
        self._apply_style(self._menu_style)

    def _bind_menu_style(self, style: MenuStyle) -> None:
        self._apply_structure_style(style)
        self._menu_style = style
        self._apply_style(style)

    def _set_selected(self, selected: bool) -> None:
        self._selected = bool(selected)
        self._apply_style(self._menu_style)

    def _apply_disabled(self, value: bool) -> None:
        super()._apply_disabled(value)
        # Clickable.__init__ sets the first value before the content exists;
        # __init__ applies the style itself once the content is built.
        if self._label_widget is not None:
            self._apply_style(self._menu_style)

    def _semantics(self) -> Semantics | None:
        return Semantics(
            role=SemanticsRole.MENU_ITEM,
            selected=True if self._selected else None,
            disabled=self.disabled,
        )

    def preferred_size(self, max_width: int | None = None, max_height: int | None = None) -> tuple[int, int]:
        width, height = super().preferred_size(max_width=max_width, max_height=max_height)
        if self.width_sizing.kind != "fixed":
            # One spacing more than the row holds, which the label takes when it needs the room.
            # Else the label and the trailing text of the widest item stand two spacings apart.
            width += int(self._menu_style.item_spacing)
            if max_width is not None:
                width = min(width, int(max_width))
        return (width, height)

    def _build_content(self, style: MenuStyle) -> None:
        children: list[Widget] = []
        if self.leading_icon is not None:
            self._leading_icon_widget = Icon(self.leading_icon, size=style.icon_size)
            children.append(self._leading_icon_widget)
        elif self._reserve_leading_icon:
            children.append(Spacer(width=style.icon_size))

        # The label takes the space the icons and the trailing text leave, so it is what gives way.
        self._label_widget = Text(
            self.label,
            type_scale=TypeScale.LABEL_LARGE,
            width=Sizing.weight(),
            overflow="ellipsis",
            soft_wrap=False,
        )
        children.append(self._label_widget)

        if self.trailing_icon is not None:
            self._trailing_icon_widget = Icon(self.trailing_icon, size=style.icon_size)
            children.append(self._trailing_icon_widget)
        elif self.trailing_text is not None:
            self._trailing_text_widget = Text(self.trailing_text, type_scale=TypeScale.LABEL_LARGE)
            children.append(self._trailing_text_widget)

        self._content_row = Row(
            children=children,
            width=Sizing.weight(),
            gap=style.item_spacing,
            cross_alignment="center",
        )
        self._content_container = Container(
            child=self._content_row,
            width=Sizing.weight(),
            height=Sizing.weight(),
            padding=(style.item_horizontal_padding, 0, style.item_horizontal_padding, 0),
            alignment="center-left",
        )

        self.clear_children()
        self.add_child(self._content_container)
        self._content_icon_size = int(style.icon_size)

    def _clear_content_refs(self) -> None:
        self._leading_icon_widget = None
        self._label_widget = None
        self._trailing_text_widget = None
        self._trailing_icon_widget = None
        self._content_row = None
        self._content_container = None
        self._content_icon_size = None

    def _rebuild_content(self, style: MenuStyle) -> None:
        self._clear_content_refs()
        self._build_content(style)

    def _apply_structure_style(self, style: MenuStyle) -> None:
        if self._content_container is None or self._content_row is None or self._label_widget is None:
            self._build_content(style)
            return

        if self._content_icon_size != int(style.icon_size):
            self._rebuild_content(style)
            return

        next_padding = (
            style.item_horizontal_padding,
            0,
            style.item_horizontal_padding,
            0,
        )
        if self._content_container.padding != next_padding:
            self._content_container.padding = next_padding

        if self._content_row.gap != style.item_spacing:
            self._content_row.gap = style.item_spacing

    def _apply_style(self, style: MenuStyle) -> None:
        self._HOVER_OPACITY = float(style.hover_alpha)
        self._FOCUS_OPACITY = float(style.focus_alpha)
        self._PRESS_OPACITY = float(style.pressed_alpha)
        self.corner_radius = float(style.state_layer_corner_radius)

        self.height_sizing = Sizing.fixed(style.item_height + self.padding[1] + self.padding[3])

        foreground = style.selected_foreground if self._selected else style.label_color
        self.state_layer_color = foreground if style.state_layer_color is None else style.state_layer_color
        icon_color = style.selected_foreground if self._selected else style.icon_color
        trailing_text_color = style.selected_foreground if self._selected else style.trailing_text_color

        # Expressive vibrant tokens use a stronger icon color while hovered/focused/pressed.
        if (
            not self._selected
            and not self.disabled
            and style.interactive_icon_color is not None
            and (self.state.hovered or self.should_show_focus_ring or self.state.pressed)
        ):
            icon_color = style.interactive_icon_color

        if self.disabled and self._selected:
            foreground = with_opacity(foreground, float(style.disabled_opacity))
            icon_color = with_opacity(icon_color, float(style.disabled_opacity))
            trailing_text_color = with_opacity(trailing_text_color, float(style.disabled_opacity))
        else:
            foreground = _disabled_color(
                foreground,
                style.disabled_color,
                self.disabled,
                opacity=float(style.disabled_opacity),
            )
            icon_color = _disabled_color(
                icon_color,
                style.disabled_color,
                self.disabled,
                opacity=float(style.disabled_opacity),
            )
            trailing_text_color = _disabled_color(
                trailing_text_color,
                style.disabled_color,
                self.disabled,
                opacity=float(style.disabled_opacity),
            )

        self.bgcolor = style.selected_background if self._selected else None
        if self._selected and self.disabled and style.selected_disabled_background_opacity is not None:
            self.bgcolor = with_opacity(style.selected_background, float(style.selected_disabled_background_opacity))

        # Each recoloured child replays its last recording until it is invalidated itself.
        if self._leading_icon_widget is not None:
            self._leading_icon_widget._style = IconStyle(color=icon_color)
            self._leading_icon_widget.invalidate()

        if self._label_widget is not None:
            self._label_widget._style = TextStyle(color=foreground)
            self._label_widget.invalidate()

        if self._trailing_text_widget is not None:
            self._trailing_text_widget._style = TextStyle(color=trailing_text_color)
            self._trailing_text_widget.invalidate()

        if self._trailing_icon_widget is not None:
            self._trailing_icon_widget._style = IconStyle(color=icon_color)
            self._trailing_icon_widget.invalidate()

        self.invalidate()

    def on_mount(self) -> None:
        super().on_mount()
        if self._owner_menu is not None:
            self._owner_menu._item_mounted(self)

    def _get_active_state_layer_opacity(self) -> float:
        """Paint the focus state layer for the keyboard-focused item.

        The base class only layers hover/press; a menu roves with the arrow keys,
        so the focused item needs the MD3 focus layer to show where it is.
        """
        opacity = super()._get_active_state_layer_opacity()
        if opacity <= 0.0 and self.should_show_focus_ring:
            return self._FOCUS_OPACITY
        return opacity

    def _handle_hover_change(self, _hovered: bool) -> None:
        self._apply_style(self._menu_style)

    def _handle_press(self, _event: PointerEvent) -> None:
        self._apply_style(self._menu_style)

    def _handle_release(self, _event: PointerEvent) -> None:
        self._apply_style(self._menu_style)

    def _on_focused(self, focused: bool, source: FocusSource) -> None:
        # Focus can also arrive from a click, so tell the menu rather than let its
        # roving index go stale.
        if focused and self._owner_menu is not None:
            self._owner_menu._on_item_focused(self)
        self._apply_style(self._menu_style)


class SubMenuItem(WorksWhileShown, MenuItem):
    """Material Design 3 submenu item that expands a nested menu."""

    def __init__(
        self,
        label: str,
        items: list[MenuItem | "SubMenuItem" | MenuDivider],
        *,
        leading_icon: IconLike | None = None,
        reserve_leading_icon: bool = False,
        disabled: bool = False,
        padding: PaddingLike = 0,
        key: str | None = None,
    ) -> None:
        """Initialize SubMenuItem.

        Args:
            label: Item label, cut with an ellipsis in a menu too narrow for it.
            items: Submenu entries.
            leading_icon: Optional leading icon.
            reserve_leading_icon: Whether the item keeps the leading icon's
                space when ``leading_icon`` is None. Its label then starts
                where the label of an item with an icon starts.
            disabled: Whether this item is disabled.
            padding: Insets from the allocated rect to the item.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        self._submenu_items = list(items)
        self._submenu_handle: OverlayHandle[object] | None = None
        self._submenu_tick: Callable[[float], None] | None = None
        self._submenu: Menu | None = None
        self._parent_dismiss: VoidCallback | None = None
        self._submenu_pinned = False
        self._submenu_held = False
        self._focused_beside: MenuItem | None = None
        self._suppress_reopen = False

        super().__init__(
            label,
            on_click=self._on_self_click,
            disabled=disabled,
            leading_icon=leading_icon,
            reserve_leading_icon=reserve_leading_icon,
            trailing_icon=Symbols.chevron_right,
            padding=padding,
            key=key,
        )

    def _on_self_click(self) -> None:
        if self.disabled:
            return
        # A click can pin the submenu open with the pointer already inside the
        # item, so it may be the event that has to start the poll.
        self._arm_submenu_tick()
        if self._submenu_pinned:
            self._submenu_pinned = False
            self._close_submenu(suppress_reopen=True)
            return
        if self._submenu_handle is not None:
            self._submenu_pinned = True
            self._suppress_reopen = False
            return
        self._submenu_pinned = True
        self._suppress_reopen = False
        self._open_submenu()

    def _is_submenu_interacting(self) -> bool:
        """True while the submenu, or one open inside it, is hovered, focused or pressed."""
        submenu = self._submenu
        if submenu is None:
            return False
        if submenu.state.hovered or submenu.state.focused or submenu.state.pressed:
            return True
        for item in submenu._focusable_items:
            if item.state.hovered or item.state.focused or item.state.pressed:
                return True
            if isinstance(item, SubMenuItem) and item._submenu_handle is not None and item._is_submenu_interacting():
                return True
        return False

    def _is_sibling_interacting(self) -> bool:
        """True once the user moved to another item since :meth:`_reopen_submenu`."""
        items = self._owner_menu._focusable_items if self._owner_menu is not None else []
        return any(
            item is not self and (item.state.hovered or (item.state.focused and item is not self._focused_beside))
            for item in items
        )

    def _bind_parent_dismiss(self, on_dismiss: VoidCallback | None) -> None:
        self._parent_dismiss = on_dismiss
        if self._submenu is not None:
            self._submenu.on_dismiss = self._chained_dismiss

    def _bind_menu_style(self, style: MenuStyle) -> None:
        super()._bind_menu_style(style)
        if self._submenu is not None:
            # The submenu takes the parent's style as given, baseline numbers
            # intact, and applies the density itself; ``style`` is the parent's
            # dense one, pushed so the two surfaces match at once.
            owner = self._owner_menu
            self._submenu._adopt_style(owner.style if owner is not None else style)
            self._submenu._apply_menu_style(style)

    def _handle_hover_change(self, hovered: bool) -> None:
        super()._handle_hover_change(hovered)
        if hovered:
            self._arm_submenu_tick()

    def _on_focused(self, focused: bool, source: FocusSource) -> None:
        super()._on_focused(focused, source)
        if focused:
            self._arm_submenu_tick()

    def _arm_submenu_tick(self) -> None:
        """Start polling the interaction state, unless already polling.

        Deliberately *not* called from ``on_mount``: a menu can mount before the
        backend installs a UI clock, as in ``render_to_png()``, so the tick would
        land on the fallback thread clock and stay there for the life of the
        process — opening the submenu off the UI thread. Every caller here is a
        pointer or focus event, which can only arrive once the loop is running.
        """
        if self._submenu_tick is not None:
            return
        self._submenu_tick = self._tick_submenu_visibility
        runtime.clock.schedule_interval(self._tick_submenu_visibility, 1.0 / 30.0)

    def _cancel_submenu_tick(self) -> None:
        """Stop polling. No-op when not armed."""
        if self._submenu_tick is None:
            return
        runtime.clock.unschedule(self._submenu_tick)
        self._submenu_tick = None

    def _tick_submenu_visibility(self, _dt: float) -> None:
        self._update_submenu_visibility()
        if self._is_submenu_idle():
            self._cancel_submenu_tick()

    def _is_submenu_idle(self) -> bool:
        """True when nothing can change until a fresh pointer or focus event.

        The poll exists to notice that an interaction *ended* — the pointer left
        the item and the submenu, say — which no single event reports. Once
        everything is closed and untouched there is nothing left to notice, and
        the arming hooks bring the poll back.
        """
        if self._submenu_handle is not None or self._submenu_pinned or self._suppress_reopen:
            return False
        if self.state.hovered or self._is_submenu_interacting():
            return False
        return not self.state.focused

    def _update_submenu_visibility(self) -> None:
        if self.disabled:
            self._close_submenu()
            return

        pointer_interacting = self.state.hovered or self._is_submenu_interacting()
        keyboard_focused = self.state.focused and self.should_show_focus_ring

        if self._submenu_held:
            if not pointer_interacting and not keyboard_focused and not self._is_sibling_interacting():
                return
            self._submenu_held = False

        # Click pin should be released when pointer leaves both this item and submenu.
        if self._submenu_pinned and not pointer_interacting and not keyboard_focused:
            self._submenu_pinned = False

        if self._suppress_reopen:
            # Suppression outlives whatever still designates the item: walking out
            # with Left leaves the item keyboard-focused, and a deliberate close
            # that the very next tick undoes is no close at all. Right re-enters
            # by clearing the flag itself.
            if pointer_interacting or keyboard_focused:
                return
            # Lift suppression once nothing designates the item, so hover can open again.
            self._suppress_reopen = False
            if not self._submenu_pinned:
                return

        if pointer_interacting or keyboard_focused or self._submenu_pinned:
            self._open_submenu()
        else:
            self._close_submenu()

    def on_unmount(self) -> None:
        self._cancel_submenu_tick()
        self._close_submenu()
        super().on_unmount()

    def _on_staying_changed(self, staying: bool) -> None:
        """Close the submenu as the item starts to be hidden; the poll would open it again under a still pointer."""
        if not staying:
            self._cancel_submenu_tick()
            self._close_submenu()
            self._suppress_reopen = False
            # No leave may come: the next move over the item then counts as the pointer arriving.
            self._pointer_node._clear_state_if_needed()

    def _ensure_submenu(self) -> Menu:
        if self._submenu is None:
            # A submenu also opens on hover, which must not steal the keyboard
            # focus: it is focused only when the user walks into it with Right.
            self._submenu = Menu(
                items=self._submenu_items,
                on_dismiss=self._chained_dismiss,
                style=self._menu_style,
                autofocus=False,
                parent_item=self,
            )
        return self._submenu

    def _rect_provider(self) -> tuple[float, float, float, float] | None:
        return self.global_visual_rect

    def _open_submenu(self) -> None:
        if self._submenu_handle is None and self._rect_provider() is not None and stays_shown(self):
            self._show_submenu()

    def _shown_submenu(self) -> Menu | None:
        """The submenu while it is open, else ``None``."""
        return self._submenu if self._submenu_handle is not None else None

    def _reopen_submenu(self) -> Menu | None:
        """Open the submenu at once, on an item that took the place of one whose submenu was open.

        A pointer at rest hovers no item of a menu built under it, so the
        submenu is held open until the item, the submenu or another item of the
        menu is hovered or focused. The item focused by now does not count.
        """
        self._focused_beside = self._owner_menu._focused_item() if self._owner_menu is not None else None
        self._arm_submenu_tick()
        self._submenu_held = True
        self._show_submenu()
        return self._shown_submenu()

    def _show_submenu(self) -> None:
        try:
            overlay = Overlay.of(self, root=True)
        except RuntimeError:
            return

        submenu = self._ensure_submenu()
        position = OverlayPosition.anchored(
            self._rect_provider,
            target_anchor="top-right",
            content_anchor="top-left",
            offset=(0.0, 0.0),
        )
        self._submenu_handle = overlay.show(submenu, passthrough=True, position=position)

    def _close_submenu(self, *, suppress_reopen: bool = False) -> None:
        if self._submenu_handle is not None:
            self._submenu_handle.close()
            self._submenu_handle = None
        if suppress_reopen:
            self._suppress_reopen = True
        self._submenu_pinned = False
        self._submenu_held = False

    def _chained_dismiss(self) -> None:
        self._close_submenu(suppress_reopen=True)
        if self._parent_dismiss is not None:
            invoke_event_handler(
                self._parent_dismiss,
                error_key="sub_menu_item_on_dismiss",
                error_msg="Menu on_dismiss raised",
                owner_name=type(self).__name__,
            )


class Menu(InteractiveWidget):
    """Material Design 3 vertical menu popup surface.

    The menu is a focus traversal group. Opening a popup moves the focus onto the
    menu surface, with no item current — nothing is highlighted, as in a desktop
    menu — unless it was opened from the keyboard, which focuses the first enabled
    item. Up/Down rove the items (wrapping), Tab/Shift+Tab rove them too (without
    wrapping) and dismiss the popup once they step past the end, Right/Left walk
    into and out of a submenu, and Escape dismisses.

    An inline menu (one placed in the page rather than shown as an overlay) is a
    single Tab stop instead: Tab enters it, roves it, and leaves it for the next
    widget rather than dismissing anything.
    """

    @classmethod
    def editable_parameters(cls) -> dict[str, type]:
        """``style`` is picked from :class:`MenuStyle`'s presets."""
        return {"style": MenuStyle}

    def __init__(
        self,
        items: list[MenuItem | SubMenuItem | MenuDivider],
        *,
        on_dismiss: VoidCallback | None = None,
        style: MenuStyle | None = None,
        autofocus: bool = True,
        parent_item: "SubMenuItem | None" = None,
        padding: PaddingLike = 0,
        key: str | None = None,
    ) -> None:
        """Initialize Menu.

        Args:
            items: Flat menu entries list.
            on_dismiss: Called when the user dismisses a popup menu from the
                keyboard: Escape, or Tab past its last item. The menu stays
                open until the app closes it here. Without it, Escape closes
                the popup through the overlay.
            style: Optional menu style override.
            autofocus: Whether opening the menu focuses its first enabled item.
            parent_item: The SubMenuItem this menu expands from, if it is a submenu.
            padding: Insets from the allocated rect to the menu surface.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        self.items = list(items)
        self.on_dismiss = on_dismiss
        # Held in a local for everything below ``super().__init__()``: reads that
        # run before the widget is attached must not go through an accessor that
        # could reach for the theme, which is not resolvable yet. The preset is
        # what ``MenuStyle.from_theme`` falls back to, so an unthemed app sees
        # no change; a themed one adopts its style on the first measure.
        effective_style = style or MenuStyle.default()
        #: The style the caller passed, or ``None`` to follow the theme.
        self._user_style: MenuStyle | None = style
        self._applied_style: MenuStyle = effective_style
        self._autofocus = bool(autofocus)
        self._autofocus_pending = False
        self._parent_item = parent_item
        self._focus_index = -1
        self._focusable_items: list[MenuItem] = []
        # Set by the menu's owner, through the calls at the end of the class.
        self._width_source: Callable[[], int | None] | None = None
        self._open_position: int | None = None

        _shadows = elevation_shadows(effective_style.elevation)

        children = self._materialize_children(effective_style)
        self._column = self._build_column(children, effective_style)

        super().__init__(
            child=self._column,
            on_click=None,
            state_layer_color=effective_style.state_layer_color,
            background_color=effective_style.background,
            corner_radius=effective_style.corner_radius,
            shadows=_shadows,
            # The menu is one group, not a row of stops: Tab neither lands on the
            # surface nor on the items, it leaves the menu (see the scope below).
            traversable=False,
            padding=padding if padding is not None else 0,
            key=key,
        )

        # Tab roves the items like everywhere else in the framework: it is the key
        # the user presses to be given the focus, so the first Tab must land on an
        # item, not close the menu. Only stepping past the last item is a boundary
        # (see _MenuTraversalPolicy.on_boundary). The arrow keys wrap; Tab does not.
        self._focus_scope = FocusScope(_MenuTraversalPolicy(self))
        self.add_node(self._focus_scope)

        # Menu surface itself should not paint state layers.
        self._HOVER_OPACITY = 0.0
        self._PRESS_OPACITY = 0.0
        self._FOCUS_OPACITY = 0.0

    def _create_semantics_node(self) -> SemanticsNode:
        # The surface is no control: a press on it does nothing.
        return SemanticsNode(self._semantics)

    def _semantics(self) -> Semantics | None:
        return Semantics(role=SemanticsRole.MENU)

    def _create_focus_node(self) -> FocusNode:
        # The window takes Escape as a back action, before any key handler sees
        # it, and hands it to the overlay. A popup menu with an on_dismiss claims
        # it instead, so Escape reaches on_dismiss as Tab past the end does. A
        # submenu leaves it to the overlay, which closes the submenu alone.
        return FocusNode(
            traversable=self._traversable,
            on_focus_change=self._handle_focus_change,
            on_key=self.on_key_event,
            claims_back=self._claims_back,
            on_back=self._dismiss,
        )

    def _claims_back(self) -> bool:
        return self.on_dismiss is not None and self._parent_item is None and self._is_popup()

    def on_mount(self) -> None:
        super().on_mount()
        # A popup is entered by opening it, so it is no Tab stop at all. An inline
        # menu is part of the page, and WAI-ARIA makes it a single stop: Tab lands
        # on the menu, the scope focuses an item, and the arrows take over.
        node = self.get_node(FocusNode)
        if isinstance(node, FocusNode):
            node.traversable = not self._is_popup()

        # Opening a popup moves the focus into the menu, but onto the surface: no
        # item is current yet. Arrow keys, Escape and Tab all reach the menu from
        # there, while Enter has nothing to activate — which is what the user sees,
        # since nothing is highlighted. A keyboard-opened menu goes on to focus its
        # first item in _item_mounted.
        if self._autofocus and self._is_popup() and not self._holds_focus():
            self._focus_surface()

    def on_unmount(self) -> None:
        # A closed menu must not keep the focus: the instance is reused when it is
        # shown again (the popup holds on to it), and a stale focused item would
        # both hold the app's focus and suppress the focus-on-open.
        if self._holds_focus():
            self._clear_focus()
        super().on_unmount()

    @property
    def should_show_focus_ring(self) -> bool:
        """Never ring the surface: it holds the focus, but the items show where it is."""
        return False

    # --- Theme integration ----------------------------------------------------

    @property
    def style(self) -> MenuStyle:
        """The style in effect: the caller's or the parent menu's, else the theme's, with the MD3 baseline numbers."""
        if self._user_style is not None:
            return self._user_style
        return MenuStyle.from_theme(Theme.of(self))

    @property
    def _dense(self) -> MenuStyle:
        """:attr:`style` with the form factor's density applied: what the menu measures with.

        A menu has no ``build()``, so it reads the theme where the style is
        consumed -- :meth:`preferred_size`. The read registers a dependency, so
        a theme change re-measures the menu and lands back here with the new
        value. The container visuals and the items' styles are derived from it
        rather than re-derived on every read, so they are re-applied whenever
        the resolved style has moved.
        """
        resolved = self.style
        shrink = density_shrink(resolved.density, form_factor_of(self).menu, _DENSITY_FLOOR)
        if shrink:
            # ``density=0`` marks the step as applied: a submenu adopts this style.
            resolved = resolved.copy_with(item_height=resolved.item_height - shrink, density=0)
        if resolved != self._applied_style:
            self._apply_menu_style(resolved)
        return resolved

    def _materialize_in_place(self) -> None:
        """Mount the items with the style the first layout would give them.

        That layout mounts the items again when the density differs from the
        baseline, which closes a submenu and drops a focus given to an item
        before it. The menu must be mounted.
        """
        _ = self._dense

    def _adopt_style(self, style: MenuStyle) -> None:
        """Take ``style`` as this menu's explicit style.

        A submenu is styled by the menu it hangs off rather than by the theme
        directly: the parent has already resolved one, and the two surfaces
        must match.
        """
        self._user_style = style

    def _apply_menu_style(self, style: MenuStyle) -> None:
        """Push ``style`` onto the surface and rebuild the items with it."""
        # Recorded first: rebuilding the items reads ``self.style`` again, and
        # that read must not re-enter this method.
        self._applied_style = style

        self.state_layer_color = style.state_layer_color
        self.bgcolor = style.background
        self.corner_radius = style.corner_radius
        self.shadows = elevation_shadows(style.elevation)
        self._rematerialize()

    def _focus_surface(self) -> None:
        """Move the focus into the menu without making any item current."""
        node = self.get_node(FocusNode)
        if isinstance(node, FocusNode):
            self._focus_index = -1
            node.request_focus(self._open_focus_source())

    def _clear_focus(self) -> None:
        """Blur whatever this menu has focused and forget the roving position."""
        app = getattr(self, "_app", None)
        if app is not None:
            app.request_focus(None)
        else:
            nodes = [self.get_node(FocusNode)] + [item.get_node(FocusNode) for item in self._focusable_items]
            for node in nodes:
                if isinstance(node, FocusNode):
                    node.release_focus()

        self._focus_index = -1

    def _is_popup(self) -> bool:
        """True when the menu is shown as an overlay entry rather than placed inline.

        Only a popup takes focus when it appears: an inline menu is just part of
        the page, and stealing focus at startup would be wrong.
        """
        return self.find_ancestor(Overlay) is not None

    def focus_first_item(self) -> bool:
        """Focus the first enabled item.

        Returns False if the menu has no enabled item, or if it is not mounted
        yet: a widget's ``on_mount`` runs before its children's, so in that case
        the request is latched and :meth:`_item_mounted` completes it.
        """
        item = self._first_enabled_item()
        if item is None:
            return False
        if getattr(item, "_app", None) is None:
            self._autofocus_pending = True
            return False

        self._autofocus_pending = False
        self._focus_item(item)
        return True

    def _first_enabled_item(self) -> MenuItem | None:
        for item in self._focusable_items:
            if not item.disabled:
                return item
        return None

    def _holds_item_focus(self) -> bool:
        """True if one of this menu's items holds the focus, or a submenu of one does."""
        for item in self._focusable_items:
            if item.state.focused:
                return True
            if isinstance(item, SubMenuItem) and item._submenu is not None and item._submenu._holds_item_focus():
                return True
        return False

    def _item_mounted(self, item: MenuItem) -> None:
        """Make the open item current when the menu was opened from the keyboard.

        Opening with the pointer leaves the focus on the surface (see ``on_mount``):
        nothing is highlighted, exactly as in a desktop menu, and the arrow keys pick
        the first item from there. Recomposition re-mounts the items while the menu
        is already open, hence the check that no item has the focus yet — a remount
        must not yank focus back from a submenu the user walked into.
        """
        if self._holds_item_focus():
            return

        if self._autofocus_pending:
            # An explicit request (walking into a submenu with Right) that arrived
            # before the items existed: it names the first item, not the open one.
            if item is self._first_enabled_item():
                self._autofocus_pending = False
                self._focus_item(item)
            return

        if item is not self._keyboard_open_item():
            return
        if self._autofocus and self._is_popup() and self._open_focus_source() is FocusSource.KEYBOARD:
            self._focus_item(item)

    def _keyboard_open_item(self) -> MenuItem | None:
        """The item a menu opened from the keyboard focuses: the one :meth:`_open_at` named, else the first."""
        position = self._open_position
        if position is not None and 0 <= position < len(self._focusable_items):
            item = self._focusable_items[position]
            if not item.disabled:
                return item
        return self._first_enabled_item()

    def _rematerialize(self) -> None:
        self.clear_children()
        self._column = self._build_column(self._materialize_children(self._applied_style), self._applied_style)
        self.add_child(self._column)
        self.invalidate()

    @staticmethod
    def _build_column(children: list[Widget], style: MenuStyle) -> Column:
        """Stack the entries with the MD3 vertical inset inside the surface."""
        vertical = int(style.container_vertical_padding)
        return Column(
            children=children,
            width=Sizing.weight(),
            gap=0,
            cross_alignment="start",
            padding=(0, vertical, 0, vertical),
        )

    def _materialize_children(self, style: MenuStyle) -> list[Widget]:
        """Build the entry widgets for ``style``.

        Takes the style rather than reading :attr:`style`: ``__init__`` calls
        this before ``super().__init__()``, where the theme cannot be resolved
        at all.
        """
        out: list[Widget] = []
        self._focusable_items = []

        divider_style = DividerStyle(color=style.divider_color)

        for entry in self.items:
            if isinstance(entry, MenuDivider):
                out.append(
                    Container(
                        width=Sizing.weight(),
                        padding=(0, style.divider_vertical_padding, 0, style.divider_vertical_padding),
                        child=HorizontalDivider(style=divider_style),
                    )
                )
                continue

            entry._owner_menu = self
            entry._bind_menu_style(style)
            if isinstance(entry, SubMenuItem):
                entry._bind_parent_dismiss(self.on_dismiss)
            out.append(
                Container(
                    width=Sizing.weight(),
                    padding=(style.item_horizontal_inset, 0, style.item_horizontal_inset, 0),
                    child=entry,
                )
            )
            self._focusable_items.append(entry)

        return out

    def preferred_size(self, max_width: int | None = None, max_height: int | None = None) -> tuple[int, int]:
        vertical = int(self._dense.container_vertical_padding) * 2
        pl, pt, pr, pb = self.padding
        measure_max_width = int(self._dense.max_width)
        if max_width is not None:
            measure_max_width = min(measure_max_width, max(0, int(max_width) - pl - pr))

        content_width = 0
        content_height = 0

        for child in self._column.children_snapshot():
            w, h = measure_preferred_size(child, max_width=measure_max_width)
            content_width = max(content_width, int(w))
            content_height += int(h)

        matched = self._width_source() if self._width_source is not None else None
        if matched is not None:
            resolved_width = int(matched) + pl + pr
        else:
            resolved_width = (
                max(int(self._dense.min_width), min(int(self._dense.max_width), int(content_width))) + pl + pr
            )
        resolved_height = int(content_height) + vertical + pt + pb

        if max_width is not None:
            resolved_width = min(resolved_width, int(max_width))
        if max_height is not None:
            resolved_height = min(resolved_height, int(max_height))

        return (resolved_width, resolved_height)

    def on_key_event(self, key: str, modifier_keys: int = 0) -> bool:
        key_name = str(key).lower()

        if key_name == "escape":
            self._dismiss()
            return True

        if key_name == "down":
            return self._move_focus(1)

        if key_name == "up":
            return self._move_focus(-1)

        if key_name == "right":
            return self._enter_submenu()

        if key_name == "left":
            return self._leave_submenu()

        if key_name in ("enter", "space"):
            item = self._focused_item()
            if item is not None:
                return item.on_key_event(key_name, modifier_keys)
            return False

        return False

    def _dismiss(self) -> None:
        """Dismiss the menu (Escape, or Tab leaving the scope)."""
        if self.on_dismiss is not None:
            invoke_event_handler(
                self.on_dismiss,
                error_key="menu_on_dismiss",
                error_msg="Menu on_dismiss raised",
                owner_name=type(self).__name__,
            )

    def _move_focus(self, direction: int) -> bool:
        """Rove one enabled item up (-1) or down (+1), wrapping at the ends."""
        return self._focus_scope.move(1 if direction >= 0 else -1, wrap=True)

    def _enter_submenu(self) -> bool:
        """Open the focused SubMenuItem's submenu and focus its first item."""
        item = self._focused_item()
        if not isinstance(item, SubMenuItem) or item.disabled:
            return False

        submenu = item._ensure_submenu()
        item._arm_submenu_tick()
        item._submenu_pinned = True
        item._suppress_reopen = False
        item._open_submenu()
        # If hover already opened the submenu it is mounted and this focuses it
        # now; otherwise the request is latched until its items mount.
        submenu.focus_first_item()
        return True

    def _leave_submenu(self) -> bool:
        """Close this submenu and return focus to the SubMenuItem that opened it."""
        item = self._parent_item
        if item is None:
            return False

        owner = item._owner_menu
        if owner is not None:
            owner._focus_item(item)
        item._close_submenu(suppress_reopen=True)
        return True

    def _focused_item(self) -> MenuItem | None:
        """Return the item that currently holds focus, if any."""
        if 0 <= self._focus_index < len(self._focusable_items):
            return self._focusable_items[self._focus_index]
        return None

    def _focus_item(self, item: MenuItem) -> None:
        """Focus ``item`` and make it the menu's current row.

        Items are only ever made current by the keyboard — the arrow keys, Tab into
        an inline menu, or opening the menu from the keyboard — so the focus is
        keyboard-driven by construction and the item shows a focus ring.
        """
        self._set_focus_index(self._focusable_items.index(item))

    def _on_item_focused(self, item: MenuItem) -> None:
        """Sync the roving index when an item gains focus on its own (e.g. a click).

        Only the index: re-requesting the focus here would announce a keyboard
        source and ring an item the user just clicked.
        """
        self._focus_index = self._focusable_items.index(item)

    def _open_focus_source(self) -> FocusSource:
        """How the user opened the menu, as far as the app can tell.

        Focus-on-open must not make a mouse-opened menu come up with its first item
        wearing a keyboard focus ring. The item still takes focus — the arrow keys
        need somewhere to start — it just does not look keyboard-driven until the
        user actually drives it with the keyboard.
        """
        window = find_window(self)
        return window.last_input_source if window is not None else FocusSource.KEYBOARD

    def _set_focus_index(self, index: int, source: FocusSource = FocusSource.KEYBOARD) -> None:
        # Roving is focus, not selection: the focused item paints the MD3 focus
        # state layer (see MenuItem._get_active_state_layer_opacity), while
        # ``selected`` stays reserved for a genuinely selected entry.
        self._focus_index = index

        focus_node = self._focusable_items[index].get_node(FocusNode)
        if isinstance(focus_node, FocusNode):
            focus_node.request_focus(source)

    # --- What its owner, such as a dropdown or the menu bar, asks of the menu ---

    def _match_width(self, source: Callable[[], int | None]) -> None:
        """Take the width ``source`` returns in place of the style's bounds; ``None`` from it keeps them."""
        self._width_source = source

    def _replace_items(self, items: list[MenuItem | SubMenuItem | MenuDivider]) -> None:
        """Show ``items`` in place of the menu's entries."""
        self.items = list(items)
        self._rematerialize()

    def _choose(self, position: int | None) -> None:
        """Mark the item at ``position`` selected, and every other item not; ``None`` marks none.

        A position counts the items without the dividers. A menu opened from
        the keyboard then focuses the chosen item, as :meth:`_open_at` says.
        """
        for index, item in enumerate(self._focusable_items):
            item._set_selected(index == position)
        self._open_at(position)

    def _open_at(self, position: int | None) -> None:
        """Make the item at ``position`` the one a menu opened from the keyboard focuses.

        A position counts the items without the dividers, and outlives a
        change of the items. ``None``, a position past the last item or a
        disabled item leaves it to the first enabled item.
        """
        self._open_position = position

    def _open_near(self, position: int | None) -> None:
        """Like :meth:`_open_at`, but a disabled item names the next enabled item, else the previous one.

        A menu rebuilt in place of one whose focused item was disabled calls
        it, so the focus moves as it does off an item disabled in place.
        """
        items = self._focusable_items
        if position is not None and 0 <= position < len(items) and items[position].disabled:
            after = [index for index in range(position + 1, len(items)) if not items[index].disabled]
            before = [index for index in range(position - 1, -1, -1) if not items[index].disabled]
            candidates = after + before
            position = candidates[0] if candidates else None
        self._open_at(position)

    def _focus_open_item(self, source: FocusSource = FocusSource.KEYBOARD) -> None:
        """Focus the item a menu opened from the keyboard focuses, if it is mounted, under ``source``."""
        item = self._keyboard_open_item()
        if item is not None and getattr(item, "_app", None) is not None:
            self._set_focus_index(self._focusable_items.index(item), source)

    def _focused_source(self) -> FocusSource:
        """The source the current item was last focused under; the keyboard while no item is current."""
        item = self._focused_item()
        node = item.get_node(FocusNode) if item is not None else None
        return node.focus_source if isinstance(node, FocusNode) else FocusSource.KEYBOARD

    def _focused_position(self) -> int | None:
        """The position of the item that holds the focus, counted without the dividers; ``None`` for none."""
        if 0 <= self._focus_index < len(self._focusable_items):
            return self._focus_index
        return None

    def _contains(self, widget: Widget) -> bool:
        """True if ``widget`` is in this menu or in a submenu it has built."""
        current: Widget | None = widget
        while current is not None:
            if current is self:
                return True
            current = getattr(current, "_parent", None)
        return any(
            item._submenu is not None and item._submenu._contains(widget)
            for item in self.items
            if isinstance(item, SubMenuItem)
        )

    def _holds_focus(self) -> bool:
        """True if the focus is anywhere in this menu — the surface included."""
        return self.state.focused or self._holds_item_focus()


def return_focus_to_opener(opener: InteractionHostMixin, menu: Menu | None, *, opened_from_keyboard: bool) -> None:
    """Focus ``opener`` as the popup ``menu`` it opened closes.

    The focus returns, as in the WAI-ARIA menu button pattern, when the menu
    was opened from the keyboard or is closed by a key, and only while the
    closing menu holds the focus or nothing does. It takes the source of the
    input that closed the menu, so a click leaves no focus ring. A menu the
    pointer opened and closed leaves no focus behind.

    Args:
        opener: The widget that opened the menu, holding a :class:`FocusNode`.
        menu: The closing menu, or ``None`` when there is none to ask.
        opened_from_keyboard: Whether the keyboard opened the menu.
    """
    window = find_window(opener)
    if window is None:
        return
    source = window.last_input_source
    if not opened_from_keyboard and source is not FocusSource.KEYBOARD:
        return
    # An outside tap arrives after the menu's unmount, which cleared the focus.
    if window._focused_node is not None and not (menu is not None and menu._holds_focus()):
        return
    node = opener.get_node(FocusNode)
    if isinstance(node, FocusNode):
        node.request_focus(source)


__all__ = ["Menu", "MenuDivider", "MenuItem", "SubMenuItem"]
