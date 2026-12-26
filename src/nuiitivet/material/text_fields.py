"""Material Design 3 Text Field.

This module provides the unified :class:`TextField` widget. The visual
variant (filled, outlined) is expressed entirely through the ``style``
argument; use :meth:`TextFieldStyle.filled` or :meth:`TextFieldStyle.outlined`
to obtain the standard M3 presets.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Optional, Tuple, Type, Union, TYPE_CHECKING, cast

from nuiitivet.input.cursor import MouseCursor
from nuiitivet.input.pointer import PointerEvent
from nuiitivet.widgeting.widget import Widget
from nuiitivet.observable import ReadOnlyStateProtocol, StateBase
from nuiitivet.rendering.sizing import SizingLike
from nuiitivet.widgets.input_filter import InputFilterLike
from nuiitivet.widgeting.callbacks import StrCallback, invoke_event_handler
from nuiitivet.widgets.interaction import FocusChangeCallback, FocusNode, FocusSource
from nuiitivet.widgets.semantics import SemanticsNode
from nuiitivet.material.styles.text_field_style import TextFieldStyle
from nuiitivet.rendering.skia import (
    draw_round_rect,
    get_default_font_fallbacks,
    get_skia,
    make_font,
    make_paint,
    make_rect,
    make_text_blob,
    make_tint_paint,
    get_typeface,
)
from nuiitivet.theme.resolver import resolve_color_to_rgba
from nuiitivet.theme.types import ColorSpec
from nuiitivet.widgets.editable_text import EditableText
from nuiitivet.common.back_reference import back_reference
from nuiitivet.common.logging_once import exception_once
from nuiitivet.material.buttons import IconButton
from nuiitivet.material.interactive_widget import InteractiveWidget
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.material.theme.form_factor import default_form_factor, density_shrink, form_factor_of
from nuiitivet.animation import Animatable, RgbaTupleConverter
from nuiitivet.material.motion import EXPRESSIVE_DEFAULT_EFFECTS
from nuiitivet.widgeting.paint_reach import DrawnReach, KeptReach, drawn_outsets
from nuiitivet.widgeting.paint_replay import replay_safe

if TYPE_CHECKING:
    from nuiitivet.material.symbols import Symbol
    from nuiitivet.theme.theme import Theme


_logger = logging.getLogger(__name__)

_DENSITY_FLOOR = -5
# A filled field shorter than this has no room for a floating label.
_MIN_FLOATING_LABEL_HEIGHT = 52

_Symbol: Optional[Type["Symbol"]] = None
try:
    from nuiitivet.material.symbols import Symbol as _ImportedSymbol

    _Symbol = _ImportedSymbol
except Exception:
    _Symbol = None


class _FieldIconButton(IconButton):
    """A tappable icon in a text field or a search bar: Tab reaches it, and a press focuses the field's text.

    A click on a clear or a show-password icon would otherwise take the focus
    from the field's text, and the user's next keystroke would go nowhere.
    """

    _text: Optional[Callable[[], Optional[EditableText]]] = None

    def focus_text_on_press(self, text: EditableText) -> None:
        """Make a press focus *text*, the field's own text, when it does not hold the focus."""
        self._text = back_reference(text)

    def request_focus_from_pointer(self) -> None:
        """Focus the field's text, as a pointer focus, unless it or this icon holds the focus.

        A focus Tab gave this icon becomes a pointer focus, which hides the ring.
        """
        node = self.get_node(FocusNode)
        if isinstance(node, FocusNode) and node.state.focused:
            node.request_focus(FocusSource.POINTER)
            return
        text = self._text() if self._text is not None else None
        if text is not None and not text.state.focused:
            text.request_focus_from_pointer()

    def keeps_focus_on_press(self) -> bool:
        """A press here leaves the focus in the field's text."""
        return True


def _focus_text_on_icon_press(text: EditableText, *icons: Optional[Widget]) -> None:
    """Make a press on each tappable icon of *icons* focus *text*."""
    for icon in icons:
        if isinstance(icon, _FieldIconButton):
            icon.focus_text_on_press(text)


def _build_text_field_icon(
    icon: Any,
    *,
    arg_name: str,
    on_tap: Optional[Callable[[], None]] = None,
) -> Optional[Widget]:
    """Build the widget rendered for a leading / trailing text-field icon.

    A *decorative* icon (``on_tap is None``) is a plain :class:`Icon`: it
    carries no state layer, hover, focus, or press feedback, matching the MD3
    text-field icon tokens which only model a tinted, non-interactive glyph.

    A *tappable* icon (``on_tap`` supplied) is upgraded to a standard
    :class:`IconButton` that a press does not focus; the press focuses the
    field's text instead (``_focus_text_on_icon_press``). MD3 has no icon
    state-layer token in the text-field set; per the Flutter / Compose
    implementations an interactive text-field icon is a standard icon button,
    so it brings its own hover (8%), focus (10%), and pressed state layers plus
    keyboard focusability.
    """
    if icon is None:
        return None

    if isinstance(icon, Widget):
        raise TypeError(
            f"{arg_name} does not accept Widget instances. " "Pass a Symbol/str (or a State of them)."
        )

    ok = (
        isinstance(icon, str)
        or (_Symbol is not None and isinstance(icon, _Symbol))
        or (hasattr(icon, "subscribe") and hasattr(icon, "value"))
    )
    if not ok:
        raise TypeError(f"{arg_name} must be a Symbol/str (or a State of them). " f"Got: {type(icon)!r}")

    if on_tap is not None:
        button = _FieldIconButton(icon, on_click=on_tap)
        # A disabled field tints its icons, so the button must not dim itself on top.
        button.disabled_opacity = 1.0
        return button

    from nuiitivet.material.icon import Icon

    return Icon(icon, size=24, padding=0)


class TextField(InteractiveWidget):
    """A Material Design 3 text field; ``style`` picks filled or outlined.

    A State passed as ``value`` holds the field's value, the same as
    for every other input widget: it is displayed, and edits are written
    back to it. A read-only State (``.map(...)``, a computed value)
    has nowhere to write, so it displays only -- pair it with
    ``disabled=True`` to make that visible to the user.

    For a field that hands its text over once the user is done: `deferred`.
    """

    _drawn_reach: Optional[KeptReach] = None

    # The class of the inner text; a field that takes no typing builds a subclass.
    _EDITABLE_TYPE: Type[EditableText] = EditableText

    @classmethod
    def editable_parameters(cls) -> dict[str, type]:
        """``style`` is picked from :class:`TextFieldStyle`'s presets."""
        return {"style": TextFieldStyle}

    def __init__(
        self,
        value: Union[str, ReadOnlyStateProtocol[str]] = "",
        *,
        on_change: Optional[StrCallback] = None,
        on_user_edit: Optional[StrCallback] = None,
        on_submit: Optional[StrCallback] = None,
        on_focus_change: Optional[FocusChangeCallback] = None,
        input_filter: Optional[InputFilterLike] = None,
        multiline: bool = False,
        min_lines: Optional[int] = None,
        max_lines: Optional[int] = None,
        label: str | ReadOnlyStateProtocol[str] | None = None,
        leading_icon: Symbol | str | ReadOnlyStateProtocol[Symbol] | ReadOnlyStateProtocol[str] | None = None,
        on_tap_leading_icon: Optional[Callable[[], None]] = None,
        trailing_icon: (
            Symbol | str | ReadOnlyStateProtocol[Symbol] | ReadOnlyStateProtocol[str] | None
        ) = None,
        on_tap_trailing_icon: Optional[Callable[[], None]] = None,
        obscure_text: bool | ReadOnlyStateProtocol[bool] = False,
        supporting_text: str | ReadOnlyStateProtocol[str | None] | None = None,
        is_error: bool | ReadOnlyStateProtocol[bool] = False,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        width: SizingLike = 200,
        padding: Union[int, Tuple[int, int], Tuple[int, int, int, int]] = 0,
        style: Optional[TextFieldStyle] = None,
        key: Optional[str] = None,
    ):
        """Initialize TextField.

        Args:
            value: Initial text, or the State holding the field's value.
                Edits are written back to a writable State.
            on_change: Callback invoked with the text as it changes, by the
                user or by code, for a side effect of the change. The State
                bound to *value* is already updated without it, and carries
                the same signal: the two are announced together, so neither
                reports the provisional text of an unconfirmed IME
                composition.
            on_user_edit: Callback invoked with the text the user produced by
                typing, an IME composition, a paste or a delete, and never for
                an assignment by code. Unlike *on_change*, it reports the
                provisional text of an unconfirmed composition too.
            on_submit: Callback invoked with the text when the user presses
                Enter. Fires on every press, including a repeat on an unchanged
                value, and never on focus loss -- it reports a request to act,
                not a value settling. To react to the user leaving the field,
                use *on_focus_change*. Setting it takes Enter from the screen's
                shortcuts, such as a dialog's default action. Shift+Enter never
                submits.
            on_focus_change: Callback invoked as focus arrives and leaves,
                with ``(focused, source)`` -- the same signature as the
                ``focusable()`` modifier. This is where blur-triggered work
                belongs: validating once the user has left, saving an inline
                edit, finishing a half-typed value. It can arrive more than
                once with ``focused=True`` for a single acquisition, because
                the *source* is re-announced when the user switches from
                keyboard to pointer; ``focused=False`` arrives once.
            input_filter: Rule applied to text as the user types it -- see
                :mod:`nuiitivet.widgets.input_filter`. It governs what is
                typeable; whether a finished value is acceptable belongs in
                *is_error* / *supporting_text*, and reshaping a finished
                value belongs in *on_submit*.
            multiline: Whether the text takes several lines. It wraps at the
                width, and Shift+Enter breaks the line; Enter still submits.
                The resting label and the icons sit in the first row, laid
                out as a single-line field. ``input_filter=deny(r"\\n")``
                keeps a wrapping field to one paragraph.
            min_lines: Lines shown when the text has fewer, at least 1;
                ``None`` is 1. Only with *multiline*.
            max_lines: Lines shown before the field scrolls the caret's line
                into view, at least *min_lines*; ``None`` grows without bound.
                Neither bounds the text's own line count. Only with
                *multiline*.
            label: Floating label text. A filled field shorter than 52dp shows it
                only while the field is empty.
            leading_icon: Icon displayed before the text.
            on_tap_leading_icon: Callback invoked when the leading icon is
                tapped. With it the icon is a standard icon button -- hover,
                focus and pressed feedback, a Tab stop -- and a click on it
                focuses the field's text, without a focus ring, so typing
                goes on in the field; without it the icon is a plain glyph.
            trailing_icon: Icon displayed after the text.
            on_tap_trailing_icon: Callback invoked when the trailing icon is
                tapped; the icon changes as for *on_tap_leading_icon*.
            obscure_text: Whether each character shows as a bullet, as in a
                password field, or the State holding it. A show-password
                icon binds the same State. Not with *multiline*.
            supporting_text: Supporting text displayed below the field.
            is_error: Whether the field is in its error state. This is a
                visual axis of the whole field -- outline, label, cursor and
                supporting text all change -- and is independent of what
                *supporting_text* says, so a field can be flagged without a
                message and carry a message without being flagged.
            disabled: Whether the field takes no input. A disabled field
                paints in the style's ``disabled_*`` colours, over *is_error*.
            width: Width specification.
            padding: Insets from the allocated rect to the field container.
            style: Custom style configuration.
            key: Stable widget identity for dev-bridge targeting and hot reload.

        Raises:
            ValueError: *min_lines* or *max_lines* without *multiline* or
                out of range, or *obscure_text* with *multiline*.
        """
        if not multiline and (min_lines is not None or max_lines is not None):
            raise ValueError("min_lines and max_lines need multiline=True")
        initial_obscure_text = bool(obscure_text.value if isinstance(obscure_text, StateBase) else obscure_text)
        if multiline and initial_obscure_text:
            raise ValueError("obscure_text cannot be combined with multiline=True")
        super().__init__(
            key=key,
            width=width,
            padding=padding,
            state_layer_color=ColorRole.ON_SURFACE,
            disabled=False,  # Set initial disabled state below
            # The TextField itself does not host a FocusNode. The focus
            # subject is the inner EditableText; mirroring it here would
            # cause focus ping-pong between two FocusNodes during pointer
            # press handling and produce stale ``_focus_from_pointer``
            # state. The visual focus indicator (ring / state layer) reads
            # the editable's focus state directly via
            # ``should_show_focus_ring``. Pointer presses are routed to the
            # editable in ``_handle_press`` below; keyboard Tab traversal
            # collects the editable's FocusNode directly because the
            # TextField has none.
            focusable=False,
        )

        self._label_source: ReadOnlyStateProtocol[str] | None = None
        self._supporting_text_source: ReadOnlyStateProtocol[str | None] | None = None
        self._is_error_source: ReadOnlyStateProtocol[bool] | None = None
        self._disabled_source: ReadOnlyStateProtocol[bool] | None = None

        label_value: str | None
        if hasattr(label, "subscribe") and hasattr(label, "value"):
            self._label_source = cast("ReadOnlyStateProtocol[str]", label)
            try:
                label_value = str(self._label_source.value)
            except Exception:
                label_value = None
        else:
            label_value = str(label) if label is not None else None

        supporting_text_value: str | None
        if hasattr(supporting_text, "subscribe") and hasattr(supporting_text, "value"):
            self._supporting_text_source = cast("ReadOnlyStateProtocol[str | None]", supporting_text)
            try:
                v = self._supporting_text_source.value
                supporting_text_value = str(v) if v is not None else None
            except Exception:
                supporting_text_value = None
        else:
            supporting_text_value = str(supporting_text) if supporting_text is not None else None

        initial_is_error: bool
        if hasattr(is_error, "subscribe") and hasattr(is_error, "value"):
            self._is_error_source = cast("ReadOnlyStateProtocol[bool]", is_error)
            try:
                initial_is_error = bool(self._is_error_source.value)
            except Exception:
                initial_is_error = False
        else:
            initial_is_error = bool(is_error)

        initial_disabled: bool
        if hasattr(disabled, "subscribe") and hasattr(disabled, "value"):
            self._disabled_source = cast("ReadOnlyStateProtocol[bool]", disabled)
            try:
                initial_disabled = bool(self._disabled_source.value)
            except Exception:
                initial_disabled = False
        else:
            initial_disabled = bool(disabled)

        self.label = label_value
        self._on_tap_leading_icon = on_tap_leading_icon
        self._on_tap_trailing_icon = on_tap_trailing_icon

        if on_tap_leading_icon is not None and leading_icon is None:
            raise ValueError("on_tap_leading_icon requires leading_icon to be provided")
        if on_tap_trailing_icon is not None and trailing_icon is None:
            raise ValueError("on_tap_trailing_icon requires trailing_icon to be provided")

        # A tap callback upgrades the icon to a standard IconButton (state
        # layers + keyboard focus); a decorative icon stays a plain Icon.
        self.leading_icon = _build_text_field_icon(
            leading_icon, arg_name="leading_icon", on_tap=on_tap_leading_icon
        )
        self.trailing_icon = _build_text_field_icon(
            trailing_icon, arg_name="trailing_icon", on_tap=on_tap_trailing_icon
        )
        self.supporting_text = supporting_text_value
        self.is_error = initial_is_error

        self._user_style = style
        self._dense_style: Optional[Tuple[TextFieldStyle, int, TextFieldStyle]] = None

        self._on_change = on_change
        self._on_submit = on_submit
        self._on_focus_change = on_focus_change

        # EditableText
        style = self._dense
        self._editable = self._EDITABLE_TYPE(
            value=value,
            on_change=self._handle_editable_change,
            # Passed straight through: nothing in the field reacts to it.
            on_user_edit=on_user_edit,
            on_focus_change=self._on_editable_focus_change,
            # Only forward a handler when there is something to submit to.
            # EditableText claims Enter iff it has an on_submit, and declines it
            # otherwise so the key can reach a shortcut — a dialog's default
            # action. Wrapping unconditionally would claim Enter and drop it.
            on_submit=self._handle_editable_submit if on_submit is not None else None,
            input_filter=input_filter,
            multiline=multiline,
            min_lines=1 if min_lines is None else min_lines,
            max_lines=max_lines,
            text_color=style.disabled_text_color if initial_disabled else style.text_color,
            cursor_color=style.error_cursor_color if self.is_error else style.cursor_color,
            selection_color=style.selection_color,
            font_size=16,  # BodyLarge
            disabled=initial_disabled,
            obscure_text=initial_obscure_text,
        )
        self._editable.semantics_label = self.label
        self._editable.defers_mouse_cursor = True
        if isinstance(obscure_text, StateBase):
            self._observe(obscure_text, self._set_obscure_text)
        _focus_text_on_icon_press(self._editable, self.leading_icon, self.trailing_icon)

        # Tab follows child order: leading icon, then the text, then trailing icon.
        if self.leading_icon is not None:
            self.add_child(self.leading_icon)
        self.add_child(self._editable)
        if self.trailing_icon is not None:
            self.add_child(self.trailing_icon)

        # Animation state
        has_text = bool(self._editable.value)
        # Each of these is subscribed on mount, not here: an Animatable that is
        # running holds its ticker on the clock, so a bare subscribe left every
        # unmounted TextField reachable and repainting. See on_mount below.
        self._label_progress = Animatable(
            1.0 if has_text else 0.0,
            motion=EXPRESSIVE_DEFAULT_EFFECTS,
        )

        # Indicator Animations
        init_ind_width = style.indicator_width
        self._anim_indicator_width = Animatable(
            float(init_ind_width),
            motion=EXPRESSIVE_DEFAULT_EFFECTS,
        )

        init_ind_spec = style.disabled_indicator_color if initial_disabled else style.indicator_color
        init_ind_color = resolve_color_to_rgba(init_ind_spec, theme=None)
        self._anim_indicator_color = Animatable.vector(
            init_ind_color,
            converter=RgbaTupleConverter(),
            motion=EXPRESSIVE_DEFAULT_EFFECTS,
        )

        init_label_spec = style.disabled_label_color if initial_disabled else style.label_color
        init_label_color = resolve_color_to_rgba(init_label_spec, theme=None)
        self._anim_label_color = Animatable.vector(
            init_label_color,
            converter=RgbaTupleConverter(),
            motion=EXPRESSIVE_DEFAULT_EFFECTS,
        )

        # Handle initial disabled state
        if initial_disabled:
            self._apply_disabled(True)

        # Initialize label state
        self._update_label_state()

        # Preserve existing click behavior while adding press handling for icon taps.
        self.enable_click(on_press=self._handle_press)

    @classmethod
    def deferred(
        cls,
        value: Union[str, ReadOnlyStateProtocol[str]],
        *,
        on_commit: StrCallback,
        on_user_edit: Optional[StrCallback] = None,
        on_focus_change: Optional[FocusChangeCallback] = None,
        input_filter: Optional[InputFilterLike] = None,
        multiline: bool = False,
        min_lines: Optional[int] = None,
        max_lines: Optional[int] = None,
        label: str | ReadOnlyStateProtocol[str] | None = None,
        leading_icon: Symbol | str | ReadOnlyStateProtocol[Symbol] | ReadOnlyStateProtocol[str] | None = None,
        on_tap_leading_icon: Optional[Callable[[], None]] = None,
        trailing_icon: (
            Symbol | str | ReadOnlyStateProtocol[Symbol] | ReadOnlyStateProtocol[str] | None
        ) = None,
        on_tap_trailing_icon: Optional[Callable[[], None]] = None,
        obscure_text: bool | ReadOnlyStateProtocol[bool] = False,
        supporting_text: str | ReadOnlyStateProtocol[str | None] | None = None,
        is_error: bool | ReadOnlyStateProtocol[bool] = False,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        width: SizingLike = 200,
        padding: Union[int, Tuple[int, int], Tuple[int, int, int, int]] = 0,
        style: Optional[TextFieldStyle] = None,
        key: Optional[str] = None,
    ) -> "TextField":
        """A text field that hands its text over once the user is done.

        The field shows *value* and never writes it, so *value* can be
        read-only, such as ``device.exposure.map(str)``. The user's first edit
        opens a draft, and a change of *value* does not replace it. Enter, or
        focus leaving, calls *on_commit* with the draft when it differs from
        *value*. Escape drops the draft. Either way the field shows *value*
        again, so the user sees what the owner applied: a rounded value, or
        the old one after a rejection. With no draft open, Enter goes to the
        screen's shortcuts and Escape to the back action. A key shortcut
        pressed while a draft is open reads *value* from before the draft. A
        draft still open when the field leaves the tree is dropped. Assigning
        the field's ``value`` raises ``AttributeError``: assign the State it
        shows.

        Args:
            value: The text the field shows outside a draft, or the State
                holding it.
            on_commit: Callback invoked with the draft when the user finishes
                an edit that changed it.
            on_user_edit: Callback invoked with the draft as the user edits
                it, composition included.
            on_focus_change: Callback invoked as focus arrives and leaves,
                with ``(focused, source)``, after a draft is handed over.
            input_filter: Rule applied to text as the user types it.
            multiline: Whether the text takes several lines. Enter still
                commits; Shift+Enter breaks the line.
            min_lines: Lines shown when the text has fewer, at least 1;
                ``None`` is 1. Only with *multiline*.
            max_lines: Lines shown before the field scrolls the caret's line
                into view, at least *min_lines*; ``None`` grows without bound.
                Neither bounds the text's own line count. Only with
                *multiline*.
            label: Floating label text.
            leading_icon: Icon displayed before the text.
            on_tap_leading_icon: Callback invoked when the leading icon is
                tapped; with it the icon is a standard icon button.
            trailing_icon: Icon displayed after the text.
            on_tap_trailing_icon: Callback invoked when the trailing icon is
                tapped; the icon changes as for *on_tap_leading_icon*.
            obscure_text: Whether each character shows as a bullet, or the
                State holding it. Not with *multiline*.
            supporting_text: Supporting text displayed below the field.
            is_error: Whether the field is in its error state.
            disabled: Whether the field takes no input.
            width: Width specification.
            padding: Insets from the allocated rect to the field container.
            style: Custom style configuration.
            key: Stable widget identity for dev-bridge targeting and hot reload.

        Raises:
            ValueError: *min_lines* or *max_lines* without *multiline* or
                out of range, or *obscure_text* with *multiline*.
        """
        field = cls(
            value,
            on_user_edit=on_user_edit,
            on_focus_change=on_focus_change,
            input_filter=input_filter,
            multiline=multiline,
            min_lines=min_lines,
            max_lines=max_lines,
            label=label,
            leading_icon=leading_icon,
            on_tap_leading_icon=on_tap_leading_icon,
            trailing_icon=trailing_icon,
            on_tap_trailing_icon=on_tap_trailing_icon,
            obscure_text=obscure_text,
            supporting_text=supporting_text,
            is_error=is_error,
            disabled=disabled,
            width=width,
            padding=padding,
            style=style,
            key=key,
        )
        field._editable._set_on_commit(on_commit)
        return field

    @property
    def should_show_focus_ring(self) -> bool:
        """Show the focus ring only when focus arrived via keyboard navigation.

        The actual focus subject is ``self._editable``; the host TextField
        does not own a FocusNode (see ``focusable=False`` in __init__).
        ``EditableText`` exposes ``is_focus_from_pointer`` so that, per
        MD3 spec, the ring is suppressed for clicks.
        """
        return self._editable.state.focused and not self._editable.is_focus_from_pointer

    def corner_radii_pixels(self, width: float, height: float) -> Tuple[float, float, float, float]:
        style = self._dense
        r = style.border_radius
        if style.mode == "filled":
            return (r, r, 0, 0)
        return (r, r, r, r)

    def _default_mouse_cursor(self) -> Optional[MouseCursor]:
        """The I-beam over the whole field while enabled; the arrow while disabled."""
        return MouseCursor.DEFAULT if self.state.disabled else MouseCursor.TEXT

    def _apply_disabled(self, value: bool) -> None:
        next_disabled = bool(value)

        self.state.disabled = next_disabled
        self._editable.state.disabled = next_disabled

        # Tappable icons are IconButton children with their own interaction
        # state; disable them alongside the field so they stop responding to
        # hover / press / tap.
        for icon in (self.leading_icon, self.trailing_icon):
            if isinstance(icon, InteractiveWidget):
                icon.disabled = next_disabled

        if next_disabled:
            # Ensure visual state doesn't get stuck.
            self.state.hovered = False
            self.state.pressed = False
            self.state.pointer_position = None
            self.state.press_position = None

            node = self._editable.get_node(FocusNode)
            if isinstance(node, FocusNode):
                node.release_focus()

        self._sync_editable_colors()
        self._update_label_state()
        self._mouse_cursor_changed()
        self.invalidate()

    def _sync_editable_colors(self) -> None:
        """Hand the editable the text and cursor colours of the field's current state."""
        style = self._dense
        self._editable.text_color = style.disabled_text_color if self.disabled else style.text_color
        self._editable.cursor_color = style.error_cursor_color if self.is_error else style.cursor_color

    def _set_label(self, value: Any) -> None:
        self.label = str(value) if value is not None else None
        self._editable.semantics_label = self.label
        self.invalidate()

    def _create_semantics_node(self) -> Optional[SemanticsNode]:
        return None

    @property
    def semantics_node(self) -> Optional[SemanticsNode]:
        """The editable text's node: the field and its text are one entry."""
        return self._editable.semantics_node

    def _set_supporting_text(self, value: Any) -> None:
        self.supporting_text = str(value) if value is not None else None
        self._sync_editable_colors()
        self._update_label_state()
        self.mark_needs_layout()

    def _set_is_error(self, value: Any) -> None:
        self.is_error = bool(value)
        self._sync_editable_colors()
        self._update_label_state()
        self.invalidate()

    def on_mount(self) -> None:
        super().on_mount()

        # Repaint as each animation ticks, for as long as this field is in the
        # tree. Bound rather than subscribed bare so unmount disposes them: a
        # running Animatable is held by the clock, so the subscription kept every
        # unmounted TextField alive and repainting into a detached tree.
        for animatable in self._animations():
            self.bind(animatable.subscribe(lambda _v: self.invalidate()))

        # The field was built from the preset: Theme.of(self) cannot reach the
        # App's ThemeManager before the mount. Hand the editable the theme's
        # colours, and take the label and indicator to the theme's. They jump
        # there, since the text has not mounted yet: see _aim.
        style = self._dense
        self._sync_editable_colors()
        self._editable.selection_color = style.selection_color
        self._update_label_state()

        if self._label_source is not None:
            try:
                self._observe(self._label_source, self._set_label, dependency="label")
            except Exception:
                exception_once(_logger, "text_field_bind_label_exc", "TextField failed to bind label")

        if self._supporting_text_source is not None:
            try:
                self._observe(self._supporting_text_source, self._set_supporting_text, dependency="supporting_text")
            except Exception:
                exception_once(
                    _logger,
                    "text_field_bind_supporting_text_exc",
                    "TextField failed to bind supporting_text",
                )

        if self._is_error_source is not None:
            try:
                self._observe(self._is_error_source, self._set_is_error, dependency="is_error")
            except Exception:
                exception_once(_logger, "text_field_bind_is_error_exc", "TextField failed to bind is_error")

        if self._disabled_source is not None:
            try:
                self._observe(self._disabled_source, self._apply_disabled, dependency="disabled")
            except Exception:
                exception_once(_logger, "text_field_bind_disabled_exc", "TextField failed to bind disabled")

    def on_unmount(self) -> None:
        # A running animation stays on the clock's frame ticker until it lands.
        # A field that leaves mid-animation lands at once, and comes back settled.
        for animatable in self._animations():
            animatable.snap_to(animatable.target)
        super().on_unmount()

    def _animations(self) -> Tuple[Animatable[Any], ...]:
        """The label position, the indicator width and the indicator and label colours."""
        return (
            self._label_progress,
            self._anim_indicator_width,
            self._anim_indicator_color,
            self._anim_label_color,
        )

    def _resolvable_theme(self) -> "Theme | None":
        """Return the theme, or ``None`` while the widget cannot reach one.

        A widget only learns its ancestors when it is attached, so ``Theme.of``
        has no answer before then — it falls back to the light default and says
        so. ``None`` expresses the same fallback to ``resolve_color_to_rgba``
        and to :meth:`TextFieldStyle.from_theme` without the warning, which here
        would only be reporting a state the widget is expected to pass through.
        """
        from nuiitivet.widgeting.context_lookup import is_premature_lookup

        if is_premature_lookup(self):
            return None

        from nuiitivet.theme.theme import Theme

        return Theme.of(self)

    @property
    def style(self) -> TextFieldStyle:
        """The style in effect: the caller's, else the theme's, else the default, with the MD3 baseline numbers."""
        theme = self._resolvable_theme()
        if self._user_style is not None:
            return self._user_style
        if theme is None:
            return TextFieldStyle.default()
        return TextFieldStyle.from_theme(theme)

    @property
    def _dense(self) -> TextFieldStyle:
        """:attr:`style` with the form factor's density applied: what the field measures and paints with."""
        theme = self._resolvable_theme()
        base = self.style
        form_factor = default_form_factor() if theme is None else form_factor_of(self)
        shrink = density_shrink(base.density, form_factor.text_field, _DENSITY_FLOOR)
        if shrink == 0:
            return base
        memo = self._dense_style
        if memo is None or memo[0] is not base or memo[1] != shrink:
            left, top, right, bottom = base.content_insets
            cut = shrink // 2
            dense = base.copy_with(
                container_height=base.container_height - shrink,
                content_insets=(left, top - cut, right, bottom - cut),
                density=0,
            )
            memo = self._dense_style = (base, shrink, dense)
        return memo[2]

    def _label_is_inline(self, style: TextFieldStyle) -> bool:
        """Whether the label stays in the text row: a filled field too short for a floating label."""
        return bool(self.label) and style.mode == "filled" and style.container_height < _MIN_FLOATING_LABEL_HEIGHT

    @property
    def value(self) -> str:
        """The field's text."""
        return self._editable.value

    @value.setter
    def value(self, new_text: str):
        self._editable.value = new_text

    @property
    def is_multiline(self) -> bool:
        """Whether the field takes several lines."""
        return self._editable.multiline

    @property
    def min_lines(self) -> int:
        """Lines shown when the text has fewer."""
        return self._editable.min_lines

    @property
    def max_lines(self) -> Optional[int]:
        """Lines shown before the field scrolls; ``None`` is unbounded."""
        return self._editable.max_lines

    @property
    def obscure_text(self) -> bool:
        """Whether the text is masked. Masking a multi-line field raises ``ValueError``."""
        return self._editable.obscure_text

    @obscure_text.setter
    def obscure_text(self, value: bool) -> None:
        if value and self.is_multiline:
            raise ValueError("obscure_text cannot be combined with multiline=True")
        self._editable.obscure_text = bool(value)

    def _set_obscure_text(self, value: Any) -> None:
        self.obscure_text = bool(value)

    def _handle_editable_change(self, new_text: str) -> None:
        self._update_label_state()
        if self._on_change:
            invoke_event_handler(
                self._on_change,
                new_text,
                error_key="text_field_on_change",
                error_msg="TextField on_change raised",
                owner_name=type(self).__name__,
            )

    def _handle_editable_submit(self, value: str) -> None:
        if self._on_submit:
            invoke_event_handler(
                self._on_submit,
                value,
                error_key="text_field_on_submit",
                error_msg="TextField on_submit raised",
                owner_name=type(self).__name__,
            )

    def _on_editable_focus_change(self, focused: bool, source: FocusSource) -> None:
        self._update_label_state()
        self.invalidate()
        if self._on_focus_change:
            invoke_event_handler(
                self._on_focus_change,
                focused,
                source,
                error_key="text_field_on_focus_change",
                error_msg="TextField on_focus_change raised",
                owner_name=type(self).__name__,
            )

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        """Return the preferred (width, height) for this TextField."""
        w_dim = self.width_sizing
        h_dim = self.height_sizing

        default_width = 200

        font = self._get_font()
        style = self._dense
        if not style:
            return (default_width, TextFieldStyle.container_height)
        default_height = style.container_height

        pl, pt, pr, pb = style.content_insets

        icon_w = 0
        if self.leading_icon:
            lw, _ = self.leading_icon.preferred_size()
            icon_w += lw + 24
        if self.trailing_icon:
            tw, _ = self.trailing_icon.preferred_size()
            icon_w += tw + 24

        if w_dim.kind == "fixed":
            width = int(w_dim.value)
        else:
            if font:
                char_width = font.measureText("M")
                width = int(char_width * 15) + pl + pr + icon_w
            else:
                width = default_width

        if h_dim.kind == "fixed":
            height = int(h_dim.value)
        else:
            height = default_height
            if self.is_multiline:
                # The first row is the single-line height; each further line
                # adds one line of text.
                text_w = width - pl - pr - icon_w
                height += self._editable.line_height() * (self._grown_lines(text_w) - 1)
            if self.supporting_text and font:
                font.setSize(12)
                metrics = font.getMetrics()
                error_h = -metrics.fAscent + metrics.fDescent
                height += int(error_h + 4)

        l, t, r, b = self.padding
        total_w = width + l + r
        total_h = height + t + b

        if max_width is not None:
            total_w = min(int(total_w), int(max_width))
        if max_height is not None:
            total_h = min(int(total_h), int(max_height))

        return (int(total_w), int(total_h))

    def _grown_lines(self, text_w: int) -> int:
        """The lines the field is tall for: the text's, held between ``min_lines`` and ``max_lines``."""
        count = max(self._editable.min_lines, self._editable.line_count(text_w))
        if self._editable.max_lines is not None:
            count = min(count, self._editable.max_lines)
        return count

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)

        l, t, r, b = self.padding
        cx = l
        cy = t
        cw = width - l - r
        ch = height - t - b

        # Reserve space for error text
        self._error_height = 0
        if self.supporting_text:
            font = self._get_font()
            if font:
                font.setSize(12)
                metrics = font.getMetrics()
                self._error_height = int(-metrics.fAscent + metrics.fDescent + 4)
                ch -= self._error_height

        style = self._dense
        if not style:
            return

        pl, pt, pr, pb = style.content_insets

        # When the floating label is shown inside the container (filled mode),
        # reserve a 16dp band at the top for the populated label text. This
        # matches MD3 spec: container 56dp = 8 (top) + 16 (floating label) + 24
        # (input text) + 8 (bottom). The rest-state (large) label still uses
        # the full content area; this offset only affects the input text and
        # populated label position.
        self._label_band = 0
        if self.label and style.mode == "filled" and not self._label_is_inline(style):
            self._label_band = 16
            pt = pt + self._label_band

        # Icons and the resting label sit in the first row, which is the whole
        # field for a single line.
        row_h = style.container_height if self.is_multiline else ch

        # Leading Icon
        leading_w = 0
        if self.leading_icon:
            lw, lh = self.leading_icon.preferred_size()
            iy = cy + (row_h - lh) // 2
            ix = cx + 12
            self.leading_icon.layout(lw, lh)
            self.leading_icon.set_layout_rect(ix, iy, lw, lh)
            leading_w = 12 + lw

        # Trailing Icon
        trailing_w = 0
        if self.trailing_icon:
            tw, th = self.trailing_icon.preferred_size()
            iy = cy + (row_h - th) // 2
            ix = cx + cw - 12 - tw
            self.trailing_icon.layout(tw, th)
            self.trailing_icon.set_layout_rect(ix, iy, tw, th)
            trailing_w = 12 + tw

        # EditableText Layout
        text_x = cx + leading_w + pl
        text_y = cy + pt
        text_w = cw - leading_w - trailing_w - pl - pr
        text_h = ch - pt - pb
        if self.is_multiline:
            # Lines start where a single line would be centred in the first
            # row, so the first line sits where a single-line field's does.
            # The row's spare height leaves the text area too, so a scrolled
            # field shows no part of the line past its last one.
            spare = max(0, row_h - pt - pb - self._editable.line_height())
            text_y += spare // 2
            text_h = max(0, text_h - spare)

        self._editable.layout(text_w, text_h)
        self._editable.set_layout_rect(text_x, text_y, text_w, text_h)

        # Store text rect for label positioning
        self._text_rect = (text_x, text_y, text_w, text_h)
        # The band the resting label is centred in, as an offset from the
        # container's top and a height: the first row's text area with the
        # floating label's band, as if that band were not reserved.
        self._label_rest = (pt - self._label_band, row_h - pt - pb + self._label_band)

    def focus(self) -> None:
        """Programmatically focus the TextField (keyboard-style focus).

        Delegates to the inner EditableText. This path does NOT mark the
        focus as pointer-driven, so the focus ring will be shown — use
        this for keyboard / API-initiated focus only. Pointer presses go
        through ``_handle_press`` which calls
        ``EditableText.request_focus_from_pointer`` to suppress the ring
        per MD3 spec.
        """
        self._editable.focus()

    def _handle_press(self, event: PointerEvent) -> None:
        # Reached only when the press was not consumed by a child (i.e. it
        # landed on the field body, padding, or a decorative icon). A tappable
        # icon is a ``_FieldIconButton`` child that handles its own press, so
        # it never bubbles here.
        if self.disabled:
            return

        # A pointer-sourced focus keeps the ring hidden for clicks per MD3 spec.
        self._editable.request_focus_from_pointer()

    def _get_font(self):
        # Use locale-aware fallbacks so that label / supporting text written
        # in non-Latin scripts (e.g. Japanese) renders without mojibake or
        # missing glyphs.
        tf = get_typeface(
            candidate_files=None,
            family_candidates=get_default_font_fallbacks(),
            pkg_font_dir=None,
            fallback_to_default=True,
        )
        return make_font(tf, 14)

    def _shows_focused(self) -> bool:
        """Whether the field wears its focused label and indicator."""
        return self._editable.state.focused

    def _update_label_state(self) -> None:
        has_text = bool(self._editable.value)
        is_focused = self._shows_focused()
        style = self._dense
        should_float = (has_text or is_focused) and not self._label_is_inline(style)
        theme = self._resolvable_theme()
        label_color = resolve_color_to_rgba(self._label_color_spec(style, is_focused), theme=theme)
        indicator_color = resolve_color_to_rgba(self._indicator_color_spec(style, is_focused), theme=theme)
        width = style.focused_indicator_width if is_focused else style.indicator_width

        self._aim(self._label_progress, 1.0 if should_float else 0.0)
        self._aim(self._anim_label_color, label_color)
        self._aim(self._anim_indicator_color, indicator_color)
        self._aim(self._anim_indicator_width, float(width))

    def _aim(self, animatable: Animatable[Any], target: Any) -> None:
        """Animate to ``target`` once the field and its text have mounted, else jump there.

        Until the text's own mount is over, the field has shown nothing to
        animate from: the theme's colours, and text written while it was away,
        show at once. Out of the tree it still hears of changes, as the window
        releases the focus of a removed field at its next layout; an animation
        started then would run on the clock with no field to show it.
        """
        editable = self._editable
        if self._mounted and not self._unmounting and editable._mounted and not editable._mounting:
            animatable.target = target
        else:
            animatable.snap_to(target)

    def _label_color_spec(self, style: TextFieldStyle, focused: bool) -> ColorSpec:
        """The label colour for the field's state: disabled, then error, then focused."""
        if self.disabled:
            return style.disabled_label_color
        if self.is_error:
            return style.error_label_color
        if focused:
            return style.focused_label_color
        return style.label_color

    def _indicator_color_spec(self, style: TextFieldStyle, focused: bool) -> ColorSpec:
        """The indicator or outline colour for the field's state: disabled, then error, then focused."""
        if self.disabled:
            return style.disabled_indicator_color
        if self.is_error:
            return style.error_indicator_color
        if focused:
            return style.focused_indicator_color
        return style.indicator_color

    def build(self) -> Widget:
        return self

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int):
        if canvas is None:
            return

        if hasattr(self, "_text_rect"):
            tx, ty, tw, th = self._text_rect
            l, t, r, b = self.padding
            cx = x + l
            cy = y + t
            cw = width - l - r
            ch = height - t - b

            error_h = getattr(self, "_error_height", 0)
            ch -= error_h

            text_x = x + tx
            text_y = y + ty
            text_h = th
        else:
            cx, cy, cw, ch = self.content_rect(x, y, width, height)
            text_x, text_y, _, text_h = cx, cy, cw, ch
            error_h = 0

        self._draw_container(canvas, cx, cy, cw, ch, text_x_abs=text_x)
        reach = DrawnReach(self, x, y, width, height)
        stroke = self._anim_indicator_width.value / 2.0
        reach.add(cx - stroke, cy - stroke, cx + cw + stroke, cy + ch + stroke)

        if not self.disabled:
            self.draw_state_layer(canvas, cx, cy, cw, ch)

        self._draw_editable(canvas, x, y)
        self._draw_label(canvas, text_x, text_y, text_h, cy, reach=reach)
        self._draw_icons(canvas, x, y)
        self._draw_supporting_text(canvas, cx, cy, ch, reach=reach)
        self._drawn_reach = reach.kept()

        if self.should_show_focus_ring:
            self.draw_focus_indicator(canvas, cx, cy, cw, ch)

    def _drawn_outsets(self) -> Optional[Tuple[int, int, int, int]]:
        # The floating label straddles the outline, and a long label or supporting text runs past the field.
        return drawn_outsets(self, self._drawn_reach)

    def _draw_editable(self, canvas, x: int, y: int) -> None:
        rect = self._editable.layout_rect
        if rect is None:
            return

        rel_x, rel_y, w, h = rect
        cx = x + rel_x
        cy = y + rel_y
        self._editable.set_last_rect(cx, cy, w, h)
        self._editable.paint(canvas, cx, cy, w, h)

    def _draw_container(self, canvas, cx, cy, cw, ch, *, text_x_abs: int | None = None):
        style = self._dense

        container_spec = style.disabled_container_color if self.disabled else style.container_color
        container_color = resolve_color_to_rgba(container_spec, theme=self._resolvable_theme())
        paint_container = make_paint(color=container_color)
        rect = make_rect(cx, cy, cw, ch)

        indicator_color = self._anim_indicator_color.value
        indicator_width = self._anim_indicator_width.value

        if style.mode == "filled":
            if rect is not None and paint_container is not None:
                draw_round_rect(canvas, rect, [style.border_radius, style.border_radius, 0, 0], paint_container)
            paint_indicator = make_paint(color=indicator_color, style="stroke", stroke_width=indicator_width)
            canvas.drawLine(cx, cy + ch, cx + cw, cy + ch, paint_indicator)
            return

        # outlined
        if rect is not None and paint_container is not None:
            draw_round_rect(canvas, rect, style.border_radius, paint_container)
        paint_border = make_paint(color=indicator_color, style="stroke", stroke_width=indicator_width)
        if paint_border is None:
            return

        notch = self._compute_outline_notch(cx, cw, text_x_abs) if text_x_abs is not None else None
        if notch is None:
            if rect is not None:
                draw_round_rect(canvas, rect, style.border_radius, paint_border)
            return

        path = self._build_outlined_notched_path(cx, cy, cw, ch, style.border_radius, notch)
        if path is None:
            if rect is not None:
                draw_round_rect(canvas, rect, style.border_radius, paint_border)
            return
        canvas.drawPath(path, paint_border)

    def _compute_outline_notch(self, cx: int, cw: int, text_x_abs: int) -> Optional[Tuple[float, float]]:
        """Compute the outline notch range (absolute x) for the floating label.

        Returns None when no notch should be drawn (no label, rest state, or
        the resulting gap would be smaller than the corner radii).
        """
        if not self.label:
            return None
        progress = self._label_progress.value
        if progress <= 0.0:
            return None
        font = self._get_font()
        if font is None:
            return None
        font.setSize(12)
        label_w = font.measureText(self.label)
        if label_w <= 0:
            return None
        gap_pad = 4.0
        full_w = label_w + gap_pad * 2
        animated_w = full_w * progress
        center_x = text_x_abs + label_w / 2
        notch_left = center_x - animated_w / 2
        notch_right = center_x + animated_w / 2
        # Clamp inside corner radii so we don't cut into the rounded corners.
        r = self._dense.border_radius
        min_x = cx + r + 1
        max_x = cx + cw - r - 1
        notch_left = max(min_x, notch_left)
        notch_right = min(max_x, notch_right)
        if notch_right - notch_left < 2:
            return None
        return (notch_left, notch_right)

    def _build_outlined_notched_path(
        self, cx: int, cy: int, cw: int, ch: int, r: float, notch: Tuple[float, float]
    ) -> Optional[Any]:
        """Build a Skia Path of the outlined border with a top-edge notch."""
        skia = get_skia()
        if skia is None:
            return None
        notch_left, notch_right = notch
        d = 2 * r
        path = skia.Path()
        # Top edge starts after the top-left corner arc.
        path.moveTo(cx + r, cy)
        path.lineTo(notch_left, cy)
        # Skip the notch.
        path.moveTo(notch_right, cy)
        path.lineTo(cx + cw - r, cy)
        # Top-right corner.
        path.arcTo(skia.Rect.MakeXYWH(cx + cw - d, cy, d, d), 270, 90, False)
        path.lineTo(cx + cw, cy + ch - r)
        # Bottom-right corner.
        path.arcTo(skia.Rect.MakeXYWH(cx + cw - d, cy + ch - d, d, d), 0, 90, False)
        path.lineTo(cx + r, cy + ch)
        # Bottom-left corner.
        path.arcTo(skia.Rect.MakeXYWH(cx, cy + ch - d, d, d), 90, 90, False)
        path.lineTo(cx, cy + r)
        # Top-left corner.
        path.arcTo(skia.Rect.MakeXYWH(cx, cy, d, d), 180, 90, False)
        return path

    def _draw_label(self, canvas, text_x, text_y, text_h, cy, *, reach: Optional[DrawnReach] = None):
        if not self.label:
            return

        label_progress = self._label_progress.value
        if self._label_is_inline(self._dense):
            if self._editable.value:
                return
            label_progress = 0.0

        start_size = 16
        end_size = 12
        current_size = start_size - (start_size - end_size) * label_progress

        label_font = self._get_font()
        if label_font:
            label_font.setSize(current_size)
            label_metrics = label_font.getMetrics()
            label_h = -label_metrics.fAscent + label_metrics.fDescent

            band = getattr(self, "_label_band", 0)
            rest = getattr(self, "_label_rest", None)
            if rest is None:
                rest_text_y, rest_text_h = text_y - band, text_h + band
            else:
                rest_text_y, rest_text_h = cy + rest[0], rest[1]
            start_y = rest_text_y + (rest_text_h + label_h) / 2 - label_metrics.fDescent
            style = self._dense
            if style.mode == "outlined":
                # MD3 outlined: floating label is centered on the top outline,
                # i.e. visually overlaps the border line.
                end_y = cy - (label_metrics.fAscent + label_metrics.fDescent) / 2
            else:
                # MD3 filled: floating label sits in the cy+8..cy+24 band.
                end_y = cy + 8 + (-label_metrics.fAscent)

            current_label_y = start_y - (start_y - end_y) * label_progress

            label_color = self._anim_label_color.value
            paint_label = make_paint(color=label_color)

            blob = make_text_blob(self.label, label_font)
            if blob:
                canvas.drawTextBlob(blob, text_x, current_label_y, paint_label)
                if reach is not None:
                    reach.add_blob(blob, text_x, current_label_y)

    def _icon_tint(self, icon: Widget) -> Optional[ColorSpec]:
        """The colour ``icon`` is painted in over its own, or ``None`` to keep its own."""
        if self.disabled:
            return self._dense.disabled_icon_color
        if self.is_error and icon is self.trailing_icon:
            return self._dense.error_trailing_icon_color
        return None

    def _draw_icons(self, canvas, x, y):
        for icon in (self.leading_icon, self.trailing_icon):
            if icon is None or icon.layout_rect is None:
                continue
            spec = self._icon_tint(icon)
            tint = None
            if spec is not None:
                tint = make_tint_paint(resolve_color_to_rgba(spec, theme=self._resolvable_theme()))
            ix, iy, iw, ih = icon.layout_rect
            if tint is not None:
                canvas.saveLayer(make_rect(x + ix, y + iy, iw, ih), tint)
            try:
                icon.paint(canvas, x + ix, y + iy, iw, ih)
            finally:
                if tint is not None:
                    canvas.restore()

    def _draw_supporting_text(self, canvas, cx, cy, ch, *, reach: Optional[DrawnReach] = None):
        if not self.supporting_text:
            return

        style = self._dense
        supporting_font = self._get_font()
        if supporting_font:
            supporting_font.setSize(12)
            supporting_metrics = supporting_font.getMetrics()
            supporting_y = cy + ch + 4 - supporting_metrics.fAscent

            if self.disabled:
                supporting_color_spec = style.disabled_supporting_text_color
            elif self.is_error:
                supporting_color_spec = style.error_supporting_text_color
            else:
                supporting_color_spec = style.supporting_text_color
            supporting_color = resolve_color_to_rgba(supporting_color_spec, theme=self._resolvable_theme())
            paint_supporting = make_paint(color=supporting_color)

            blob = make_text_blob(self.supporting_text, supporting_font)
            if blob:
                canvas.drawTextBlob(blob, cx + 16, supporting_y, paint_supporting)
                if reach is not None:
                    reach.add_blob(blob, cx + 16, supporting_y)
