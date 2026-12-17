"""Material Design 3 dropdown field: a text field that picks one value from a menu."""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial
from typing import Any, Callable, Generic, Optional, Sequence, TypeVar, cast

from nuiitivet.common.back_reference import back_reference, weak_method_call
from nuiitivet.input.cursor import MouseCursor
from nuiitivet.input.pointer import PointerEvent
from nuiitivet.material.menu import Menu, MenuDivider, MenuItem, SubMenuItem, return_focus_to_opener
from nuiitivet.material.styles.dropdown_field_style import DropdownFieldStyle
from nuiitivet.material.text_fields import TextField
from nuiitivet.modifiers.popup import popup
from nuiitivet.material.icon import IconLike
from nuiitivet.observable import ReadOnlyStateProtocol, State
from nuiitivet.observable.protocols import MutableStateBase, StateBase
from nuiitivet.rendering.padding import PaddingLike
from nuiitivet.rendering.sizing import SizingLike
from nuiitivet.theme.types import ColorSpec
from nuiitivet.widgeting.callbacks import invoke_event_handler
from nuiitivet.widgeting.widget import ComposableWidget, Widget
from nuiitivet.widgets.editable_text import EditableText
from nuiitivet.widgets.interaction import FocusNode, FocusSource
from nuiitivet.widgets.semantics import Semantics, SemanticsNode, SemanticsRole
from nuiitivet.widgets.text_editing import shortcut_held

T = TypeVar("T")

# The keys that open a closed dropdown, as the WAI-ARIA select-only combobox has them.
_OPEN_KEYS = frozenset({"enter", "space", "up", "down"})


@dataclass(frozen=True)
class DropdownOption(Generic[T]):
    """One choice of a :class:`DropdownField`.

    Attributes:
        label: The text the field and the menu show for it.
        value: What the field's ``value`` becomes when the user picks it.
    """

    label: str
    value: T


class _ChoiceText(EditableText):
    """The text of a dropdown's field: the chosen label, with no caret and no typing.

    The field is a button shaped as a text field, so it keeps a Tab stop and
    the focus, and nothing else of the editor: no text, IME or caret motion
    reaches it, a press opens the menu instead of placing a caret, and a
    drag selects nothing.
    """

    _DRAWS_CARET = False

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._field: Callable[[], Optional[_DropdownTextField]] = back_reference(None)

    def _create_focus_node(self) -> FocusNode:
        # No text, motion or IME handler: a printable key stays free for the
        # screen's shortcuts, as on any other button.
        return FocusNode(on_focus_change=self._handle_focus_change, on_key=self._handle_choice_key)

    def _create_semantics_node(self) -> SemanticsNode:
        return SemanticsNode(self._semantics, on_activate=self._activate)

    def _semantics(self) -> Optional[Semantics]:
        field = self._field()
        return Semantics(
            role=SemanticsRole.COMBO_BOX,
            label=self.semantics_label,
            value=self.value,
            expanded=field is not None and field._open,
            disabled=self.state.disabled,
        )

    def _default_mouse_cursor(self) -> Optional[MouseCursor]:
        return MouseCursor.DEFAULT

    def _publish_ime_caret(self) -> None:
        # Nothing is composed here, so no IME asks for a caret.
        return

    def _activate(self) -> None:
        field = self._field()
        if field is not None:
            field._press()

    def _handle_press(self, event: PointerEvent) -> None:
        self._activate()

    def _handle_drag_start(self, event: PointerEvent) -> None:
        return

    def _handle_drag_update(self, event: PointerEvent, dx: float, dy: float) -> None:
        return

    def _handle_drag_end(self, event: PointerEvent) -> None:
        return

    def _handle_choice_key(self, key: str, modifier_keys: int) -> bool:
        field = self._field()
        if field is None or shortcut_held(modifier_keys):
            return False
        return field._key(str(key).lower())


class _DropdownTextField(TextField):
    """The field of a :class:`DropdownField`: a :class:`TextField` that opens a menu instead of taking text.

    It looks focused while its menu is open, though the focus is in the menu,
    and its arrow takes the focus colour with it.
    """

    _EDITABLE_TYPE = _ChoiceText
    _open = False

    def __init__(
        self,
        text: ReadOnlyStateProtocol[str],
        *,
        is_open: State[bool],
        on_press: Callable[[], None],
        on_key: Callable[[str], bool],
        focused_trailing_icon_color: Callable[[], ColorSpec],
        **kwargs: Any,
    ) -> None:
        super().__init__(
            text,
            trailing_icon=is_open.map(lambda opened: "arrow_drop_up" if opened else "arrow_drop_down"),
            **kwargs,
        )
        self._on_press = on_press
        self._on_key = on_key
        self._focused_trailing_icon_color = focused_trailing_icon_color
        cast(_ChoiceText, self._editable)._field = back_reference(self)
        self._observe(is_open, self._apply_open)

    def _apply_open(self, opened: bool) -> None:
        self._open = bool(opened)
        self._update_label_state()
        self.invalidate()

    def _shows_focused(self) -> bool:
        return self._open or super()._shows_focused()

    def _icon_tint(self, icon: Widget) -> Optional[ColorSpec]:
        tint = super()._icon_tint(icon)
        if tint is None and icon is self.trailing_icon and self._shows_focused():
            return self._focused_trailing_icon_color()
        return tint

    def _default_mouse_cursor(self) -> Optional[MouseCursor]:
        return MouseCursor.DEFAULT

    def _handle_press(self, event: PointerEvent) -> None:
        self._press()

    def _press(self) -> None:
        if not self.disabled:
            self._on_press()

    def _key(self, key: str) -> bool:
        if self.disabled:
            return False
        return self._on_key(key)


class DropdownField(ComposableWidget, Generic[T]):
    """A Material Design 3 dropdown field: a text field that picks one value from a menu.

    The field shows the chosen option's label, with the floating label and
    the look of a :class:`TextField`, and takes no typing. A click on it, or
    Enter, Space, Down or Up while it has the focus, opens a menu of the
    options below it (above when there is no room), as wide as the field,
    with the chosen option marked. Opened from the keyboard, the chosen
    option has the focus and the arrow keys move through the options.
    Picking one closes the menu and returns the focus to the field; Escape
    closes it with no change. A menu opened from the keyboard also returns
    the focus to the field when a click outside closes it. The field is one
    Tab stop, and assistive technology hears a combo box.

    A State passed as ``value`` is written when the user picks an option,
    unless it is read-only: the field then shows what it holds, and the
    choice reaches the application through ``on_change`` alone.

    MD3 reference: the exposed dropdown menu, read-only (``md.comp.*-select``).
    """

    @classmethod
    def editable_parameters(cls) -> dict[str, type]:
        """``style`` is picked from :class:`DropdownFieldStyle`'s presets."""
        return {"style": DropdownFieldStyle}

    def __init__(
        self,
        options: Sequence[DropdownOption[T]] | ReadOnlyStateProtocol[Sequence[DropdownOption[T]]],
        *,
        value: T | None | ReadOnlyStateProtocol[T | None] = None,
        on_change: Optional[Callable[[T], None]] = None,
        label: str | ReadOnlyStateProtocol[str] | None = None,
        leading_icon: IconLike | None = None,
        supporting_text: str | ReadOnlyStateProtocol[str | None] | None = None,
        is_error: bool | ReadOnlyStateProtocol[bool] = False,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        width: SizingLike = 200,
        padding: PaddingLike = 0,
        style: Optional[DropdownFieldStyle] = None,
        key: Optional[str] = None,
    ) -> None:
        """Initialize DropdownField.

        Args:
            options: The choices, in menu order, or a State of them. A change
                rebuilds the menu, and the field shows the label of the
                option that now holds ``value``.
            value: The ``value`` of the chosen option, ``None`` for none, or a
                State of it. A value no option holds shows an empty field; it
                is kept, not cleared.
            on_change: Called with the ``value`` of the option the user picks,
                when it differs from the current one. Never called for a
                change made by code.
            label: Floating label text.
            leading_icon: Icon displayed before the text.
            supporting_text: Supporting text displayed below the field.
            is_error: Whether the field is in its error state.
            disabled: Whether the field takes no input. A disabled field
                does not open its menu, and paints in the style's
                ``disabled_*`` colours.
            width: Width specification of the field. The menu takes the same
                width.
            padding: Insets from the allocated rect to the field.
            style: Visual style. Defaults to the theme's text field and menu
                styles.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        super().__init__(padding=padding, key=key)
        self._user_style = style
        self._on_change = on_change

        self._options_source: Optional[ReadOnlyStateProtocol[Sequence[DropdownOption[T]]]] = (
            cast("ReadOnlyStateProtocol[Sequence[DropdownOption[T]]]", options)
            if isinstance(options, StateBase)
            else None
        )
        initial_options = (
            self._options_source.value
            if self._options_source is not None
            else cast("Sequence[DropdownOption[T]]", options)
        )
        self._options: tuple[DropdownOption[T], ...] = tuple(initial_options)

        self._external: Optional[ReadOnlyStateProtocol[T | None]] = (
            cast("ReadOnlyStateProtocol[T | None]", value) if isinstance(value, StateBase) else None
        )
        self._internal: State[T | None] = State(
            self._external.value if self._external is not None else cast("T | None", value)
        )

        self._is_open: State[bool] = State(False)
        self._was_open = False
        self._opened_from_keyboard = False
        # The next close: True refocuses the field, False leaves the focus, None follows the menu rule.
        self._close_refocus: Optional[bool] = None
        # The chosen option's label: what the field shows.
        self._text: State[str] = State(self._label_of(self.value))

        self._field = _DropdownTextField(
            self._text,
            is_open=self._is_open,
            on_press=weak_method_call(self._toggle),
            on_key=weak_method_call(self._handle_key),
            focused_trailing_icon_color=weak_method_call(self._focused_trailing_icon_color),
            label=label,
            leading_icon=leading_icon,
            supporting_text=supporting_text,
            is_error=is_error,
            disabled=disabled,
            width=width,
            style=style.field if style is not None else None,
        )

        self._items: list[MenuItem] = []
        self._menu = Menu(
            self._build_items(),
            on_dismiss=weak_method_call(self._dismiss),
            style=style.menu if style is not None else None,
        )
        self._menu._width_source = weak_method_call(self._field_width)

        if self._options_source is not None:
            self._observe(self._options_source, self._apply_options)
        self._observe(self._source, self._apply_value)
        self._observe(self._is_open, self._apply_open)
        if isinstance(disabled, StateBase):
            self._observe(cast("ReadOnlyStateProtocol[bool]", disabled), self._apply_disabled)

    @property
    def value(self) -> T | None:
        """The ``value`` of the chosen option, ``None`` for none."""
        return self._source.value

    @value.setter
    def value(self, new_value: T | None) -> None:
        if self._external is None:
            self._internal.value = new_value
        elif isinstance(self._external, MutableStateBase):
            self._external.value = new_value
        else:
            raise TypeError("DropdownField was given a read-only State; change its source instead")

    @property
    def style(self) -> DropdownFieldStyle:
        """The style in effect: the caller's, else the theme's, else the default."""
        if self._user_style is not None:
            return self._user_style
        from nuiitivet.widgeting.context_lookup import is_premature_lookup

        if is_premature_lookup(self):
            return DropdownFieldStyle.default()
        from nuiitivet.theme.theme import Theme

        return DropdownFieldStyle.from_theme(Theme.of(self))

    def _own_tokens(self) -> DropdownFieldStyle:
        # The theme holds no tokens of the dropdown's own: it styles the field
        # and the menu, which read it themselves. Reading it here would rebuild
        # this widget on a theme change and wrap the field and the menu it keeps
        # across builds a second time.
        return self._user_style if self._user_style is not None else DropdownFieldStyle.default()

    @property
    def _source(self) -> ReadOnlyStateProtocol[T | None]:
        return self._external if self._external is not None else self._internal

    def _label_of(self, value: T | None) -> str:
        if value is None:
            return ""
        for option in self._options:
            if option.value == value:
                return option.label
        return ""

    def _build_items(self) -> list[MenuItem | SubMenuItem | MenuDivider]:
        self._items = [
            MenuItem(option.label, on_click=partial(weak_method_call(self._pick), index))
            for index, option in enumerate(self._options)
        ]
        self._mark_chosen()
        return list(self._items)

    def _mark_chosen(self) -> None:
        current = self.value
        chosen: Optional[MenuItem] = None
        for option, item in zip(self._options, self._items):
            selected = current is not None and option.value == current
            item._set_selected(selected)
            if selected and chosen is None:
                chosen = item
        self._menu_open_item(chosen)

    def _menu_open_item(self, item: Optional[MenuItem]) -> None:
        menu = getattr(self, "_menu", None)
        if menu is not None:
            menu._open_item = item

    def _apply_options(self, options: Sequence[DropdownOption[T]]) -> None:
        self._options = tuple(options)
        self._menu.items = self._build_items()
        self._menu._rematerialize()
        self._text.value = self._label_of(self.value)
        if not self._options:
            # An empty menu has nothing to focus or pick; it never opens either.
            self._close(refocus=True)

    def _apply_value(self, value: T | None) -> None:
        self._text.value = self._label_of(value)
        self._mark_chosen()

    def _apply_disabled(self, disabled: bool) -> None:
        if disabled:
            # No focus back: the field's own observer may not have disabled it yet.
            self._close(refocus=False)

    def _apply_open(self, opened: bool) -> None:
        """Track how the menu opened, and return the focus to the field as it closes.

        A close this widget made follows its ``refocus``. Any other one, such
        as an outside tap or a write of the open state, follows
        :func:`~nuiitivet.material.menu.return_focus_to_opener`.
        """
        was_open, self._was_open = self._was_open, bool(opened)
        refocus, self._close_refocus = self._close_refocus, None
        if opened:
            if not was_open:
                self._opened_from_keyboard = self._input_source() is FocusSource.KEYBOARD
            return
        from_keyboard, self._opened_from_keyboard = self._opened_from_keyboard, False
        if not was_open or refocus is False:
            return
        if refocus:
            self._focus_field(self._input_source())
        else:
            return_focus_to_opener(self._field._editable, self._menu, opened_from_keyboard=from_keyboard)

    def _field_width(self) -> Optional[int]:
        rect = self._field.layout_rect
        return int(rect[2]) if rect is not None else None

    def _focused_trailing_icon_color(self) -> ColorSpec:
        return self._own_tokens().focused_trailing_icon_color

    def _input_source(self) -> FocusSource:
        app = getattr(self, "_app", None)
        source = getattr(app, "_last_input_source", None)
        return source if isinstance(source, FocusSource) else FocusSource.KEYBOARD

    def _focus_field(self, source: FocusSource) -> None:
        node = self._field._editable.get_node(FocusNode)
        if isinstance(node, FocusNode):
            node.request_focus(source)

    def _open(self) -> None:
        if self._field.disabled or not self._options:
            return
        self._mark_chosen()
        self._is_open.value = True

    def _close(self, *, refocus: bool) -> None:
        if not self._is_open.value:
            return
        self._close_refocus = refocus
        self._is_open.value = False

    def _toggle(self) -> None:
        """A press on the field: focus it as a pointer would, and open or close the menu."""
        if self._is_open.value:
            self._close(refocus=True)
            return
        self._focus_field(FocusSource.POINTER)
        self._open()

    def _handle_key(self, key: str) -> bool:
        if self._is_open.value:
            if key == "escape":
                self._close(refocus=True)
                return True
            return False
        if key in _OPEN_KEYS:
            self._open()
            return True
        return False

    def _dismiss(self) -> None:
        """The menu dismissed itself: Escape, or Tab past its last item."""
        self._close(refocus=True)

    def _pick(self, index: int) -> None:
        if not 0 <= index < len(self._options):
            return
        chosen = self._options[index].value
        self._close(refocus=True)
        if chosen == self.value:
            return
        if self._external is None or isinstance(self._external, MutableStateBase):
            self.value = chosen
        if self._on_change is not None:
            invoke_event_handler(
                self._on_change,
                chosen,
                error_key="dropdown_field_on_change",
                error_msg="DropdownField on_change raised",
                owner_name=type(self).__name__,
            )

    def build(self) -> Widget:
        """Build the field with its menu anchored below it."""
        return self._field.modifier(
            popup(
                self._menu,
                is_open=self._is_open,
                anchor_passthrough=True,
                target_anchor="bottom-left",
                content_anchor="top-left",
                offset=(0.0, self._own_tokens().menu_gap),
            )
        )


__all__ = ["DropdownField", "DropdownOption"]
