"""Material Design 3 Search.

Two widgets, both the *contained* (expressive) variant:

- :class:`SearchBar` — the search bar container on its own.
- :class:`DockedSearchBar` — the bar plus a docked container, anchored 2dp
  below it.

MD3 reference: ``md.comp.search-bar.*`` and ``md.comp.search-view.contained.*``.

Deliberate omissions
--------------------

*The baseline / Divided variant is not implemented.* It is deprecated, so every
``Layout and Text / Divided (baseline)`` token is a non-target — and so are the
Color-group tokens that belong to it: ``search-*.container.elevation``,
``search-*.container.surface-tint-layer.color`` and
``search-view.divider.color``. Neither widget casts a shadow or draws a divider;
the contained variant separates by surface role and by the 2dp bar-to-results
gap instead.

*There is no full-screen search widget.* MD3's third container — the screen a
full-screen search takes over — is the application's to lay out; place a
:class:`SearchBar` in your own screen. The bar still animates its own margin
(below), so what the app supplies is the screen, not the inset.

*No avatar and no multiple trailing actions.* ``search-bar.avatar.*`` and
``search-bar.contained.trailing-actions.*`` are unimplemented; the bar carries a
single generic ``trailing_icon``.

*No disabled state.* The ``Search - Bar`` colour group specifies Enabled,
Hovered, Pressed and Focused only, so there are no tokens to render one.

The animated margin
-------------------

``width`` names the **box**, not the bar: the bar is drawn inset inside it by
24dp, animating to 12dp while focused
(``md.comp.search-bar.contained.leading-margin`` ->
``md.comp.search-view.contained.leading-margin``). Sizing the box rather than
the bar keeps the widget's own footprint stable, so focusing a search bar does
not reflow its siblings.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Callable, Optional, Sequence, Tuple, TYPE_CHECKING, Union, cast

from nuiitivet.common.back_reference import weak_method_call
from nuiitivet.input.cursor import MouseCursor
from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.layout.layout_utils import unwatch_placement_inputs, watch_placement_inputs
from nuiitivet.layout.scroll_viewport import reveal_widget
from nuiitivet.layout.scrollable import VerticalScrollable
from nuiitivet.rendering.padding import PaddingLike
from nuiitivet.animation import Animatable
from nuiitivet.material.buttons import IconButton
from nuiitivet.material.interactive_widget import InteractiveWidget
from nuiitivet.material.styles.search_bar_style import (
    SEARCH_BAR_FOCUS_MARGIN,
    DockedSearchBarStyle,
    SearchBarStyle,
)
from nuiitivet.material.text import Text
from nuiitivet.modifiers.popup import popup
from nuiitivet.modifiers.will_pop import will_pop
from nuiitivet.observable import ReadOnlyStateProtocol, State
from nuiitivet.observable.protocols import StateBase
from nuiitivet.rendering.sizing import Sizing, SizingLike
from nuiitivet.rendering.skia import (
    draw_round_rect,
    get_default_font_fallbacks,
    get_typeface,
    make_font,
    make_paint,
    make_rect,
    make_text_blob,
)
from nuiitivet.theme.resolver import resolve_color_to_rgba
from nuiitivet.theme.type_scale import TypeScale
from nuiitivet.widgeting.widget import ComposableWidget, Widget
from nuiitivet.widgeting.callbacks import StrCallback, invoke_event_handler
from nuiitivet.widgets.editable_text import EditableText
from nuiitivet.widgets.interaction import FocusChangeCallback, FocusNode, FocusSource
from nuiitivet.widgets.input_filter import InputFilterLike
from nuiitivet.widgets.semantics import Semantics, SemanticsNode, SemanticsRole, attach_semantics
from nuiitivet.widgets.text_editing import TextEditingValue, TextRange

# The "decorative Icon vs tappable IconButton" rule is identical for a search
# bar and a text field, so the helper is shared rather than restated. Importing
# it leaves TextField untouched; moving it to a shared module would be a
# refactor of text_fields.py, which is out of scope here.
from nuiitivet.material.text_fields import _build_text_field_icon
from nuiitivet.material.theme.form_factor import default_form_factor, density_shrink, form_factor_of
from nuiitivet.widgeting.paint_reach import DrawnReach, KeptReach, drawn_outsets
from nuiitivet.widgeting.paint_replay import replay_safe

if TYPE_CHECKING:
    from nuiitivet.material.symbols import Symbol
    from nuiitivet.theme.theme import Theme
    from nuiitivet.widgeting.widget_kernel import WidgetKernel


_DENSITY_FLOOR = -4

# A suggestion is a one-line MD3 list item: md.comp.list.list-item.one-line.container.height,
# its leading and trailing space, and the list's top and bottom space.
_SUGGESTION_HEIGHT = 56
_SUGGESTION_INSET = 16
_SUGGESTION_LIST_INSET = 8

IconLike = Union["Symbol", str, ReadOnlyStateProtocol["Symbol"], ReadOnlyStateProtocol[str], None]

#: The suggestions of a ``DockedSearchBar``: a list of strings, or a State of one.
SuggestionsLike = Union[Sequence[str], ReadOnlyStateProtocol[Sequence[str]]]

# Whether a docked bar's list is open, and the entry id of its active suggestion.
_ComboBoxState = Tuple[bool, Optional[int]]


class _SearchText(EditableText):
    """The bar's editable text: a text field, or a combo box over a docked bar's suggestions.

    ``on_key`` takes the keys the text leaves, outside an IME composition.
    ``combo_box`` makes the text a combo box and says whether its list is
    open and which suggestion is active.
    """

    def __init__(
        self,
        *args: Any,
        on_key: Optional[Callable[[str, int], bool]] = None,
        combo_box: Optional[Callable[[], Optional[_ComboBoxState]]] = None,
        **kwargs: Any,
    ) -> None:
        self._on_unclaimed_key = on_key
        self._combo_box = combo_box
        self._caret_to_end = False
        super().__init__(*args, **kwargs)

    def end_caret_at_next_write(self) -> None:
        """Collapse the caret at the end of the next text that code writes; the user's next input cancels it."""
        self._caret_to_end = True

    def _adopt_text(self, new_text: str) -> None:
        to_end = self._caret_to_end and new_text != self.value
        if to_end:
            self._caret_to_end = False
        super()._adopt_text(new_text)
        if to_end:
            end = len(self.value)
            self._update_value(self._state_internal.value.copy_with(selection=TextRange(end, end)), user_edit=False)

    def _update_value(self, new_value: TextEditingValue, *, user_edit: bool = True) -> None:
        # The user's input cancels it; the value setter ends the caret itself.
        self._caret_to_end = False
        super()._update_value(new_value, user_edit=user_edit)

    def _handle_key(self, key: str, modifier_keys: int) -> bool:
        if super()._handle_key(key, modifier_keys):
            return True
        if self._on_unclaimed_key is None or self._state_internal.value.is_composing:
            return False
        return bool(self._on_unclaimed_key(key, modifier_keys))

    def _semantics(self) -> Optional[Semantics]:
        said = super()._semantics()
        combo = self._combo_box() if self._combo_box is not None else None
        if said is None or combo is None:
            return said
        expanded, active = combo
        return replace(said, role=SemanticsRole.COMBO_BOX, expanded=expanded, active_descendant=active)


class _BarIconButton(IconButton):
    """A tappable icon in the bar: Tab reaches it, and a press leaves the focus where it is.

    A click on the clear icon would otherwise take the focus from the bar's
    text and close the docked container under the user's next keystroke.
    """

    def request_focus_from_pointer(self) -> None:
        """Take no focus from a press; a focus Tab gave becomes a pointer focus, which hides the ring."""
        node = self.get_node(FocusNode)
        if isinstance(node, FocusNode) and node.state.focused:
            node.request_focus(FocusSource.POINTER)

    def keeps_focus_on_press(self) -> bool:
        """A press here leaves the focus in the bar's text."""
        return True


class _SearchBarCore(InteractiveWidget):
    """The search bar container itself: fully rounded, no elevation.

    This is the widget the state layer, the focus ring and a docked popup all
    attach to. It is deliberately *not* the public widget: the public one owns
    the animated outer margin, and a state layer painted over that margin would
    extend past the bar.
    """

    _drawn_reach: Optional[KeptReach] = None

    def __init__(
        self,
        *,
        value: Union[str, ReadOnlyStateProtocol[str]] = "",
        placeholder: str | None = None,
        leading_icon: IconLike = None,
        on_tap_leading_icon: Optional[Callable[[], None]] = None,
        trailing_icon: IconLike = None,
        on_tap_trailing_icon: Optional[Callable[[], None]] = None,
        on_change: Optional[StrCallback] = None,
        on_user_edit: Optional[StrCallback] = None,
        on_submit: Optional[StrCallback] = None,
        on_focus_change: Optional[FocusChangeCallback] = None,
        input_filter: Optional[InputFilterLike] = None,
        style: Optional[SearchBarStyle] = None,
        on_key: Optional[Callable[[str, int], bool]] = None,
        combo_box: Optional[Callable[[], Optional[_ComboBoxState]]] = None,
    ) -> None:
        self._user_style = style
        self._dense_style: Optional[Tuple[SearchBarStyle, int, SearchBarStyle]] = None
        resolved = self._dense

        super().__init__(
            state_layer_color=resolved.state_layer_color,
            # The focus subject is the inner EditableText; mirroring it here
            # would ping-pong between two FocusNodes on pointer press. Same
            # arrangement as TextField.
            focusable=False,
        )

        self._placeholder = placeholder
        self._on_change = on_change
        self._on_submit = on_submit
        self._on_focus_change = on_focus_change

        # Read by the pane (to drive the margin animation) and by
        # DockedSearchBar (to open the docked container).
        self.focused: State[bool] = State(False)

        if on_tap_leading_icon is not None and leading_icon is None:
            raise ValueError("on_tap_leading_icon requires leading_icon to be provided")
        if on_tap_trailing_icon is not None and trailing_icon is None:
            raise ValueError("on_tap_trailing_icon requires trailing_icon to be provided")

        self.leading_icon = _build_text_field_icon(
            leading_icon, arg_name="leading_icon", on_tap=on_tap_leading_icon, button_type=_BarIconButton
        )
        self.trailing_icon = _build_text_field_icon(
            trailing_icon, arg_name="trailing_icon", on_tap=on_tap_trailing_icon, button_type=_BarIconButton
        )
        self._editable = _SearchText(
            on_key=on_key,
            combo_box=combo_box,
            value=value,
            on_change=self._handle_editable_change,
            # Passed straight through: only a caller that must tell typing
            # apart from its own writes asks for this, so wrapping it here
            # would add nothing.
            on_user_edit=on_user_edit,
            on_focus_change=self._handle_editable_focus_change,
            # EditableText claims Enter only when it has an on_submit, and
            # declines it otherwise so the key can still reach a shortcut.
            on_submit=self._handle_editable_submit if on_submit is not None else None,
            input_filter=input_filter,
            text_color=resolved.input_text_color,
            cursor_color=resolved.cursor_color,
            selection_color=resolved.selection_color,
            font_size=resolved.font_size,
        )
        # The placeholder is painted here, not by a Text; it names the field.
        self._editable.semantics_label = placeholder

        # Tab follows child order: leading icon, then the text, then trailing icon.
        if self.leading_icon is not None:
            self.add_child(self.leading_icon)
        self.add_child(self._editable)
        if self.trailing_icon is not None:
            self.add_child(self.trailing_icon)

        self.enable_click(on_press=self._handle_press)

    def _default_mouse_cursor(self) -> Optional[MouseCursor]:
        """The I-beam over the whole bar."""
        return MouseCursor.TEXT

    def _create_semantics_node(self) -> Optional[SemanticsNode]:
        return None

    @property
    def semantics_node(self) -> Optional[SemanticsNode]:
        """The editable text's node: the bar and its text are one entry."""
        return self._editable.semantics_node

    # ------------------------------------------------------------------
    # Style / theme
    # ------------------------------------------------------------------

    def _resolvable_theme(self) -> "Theme | None":
        """Return the theme, or ``None`` while this widget cannot reach one.

        Before the widget is attached it has no ancestors, so ``Theme.of``
        would fall back to the light default and warn about it. ``None``
        expresses the same fallback without the warning.
        """
        from nuiitivet.widgeting.context_lookup import is_premature_lookup

        if is_premature_lookup(self):
            return None

        from nuiitivet.theme.theme import Theme

        return Theme.of(self)

    @property
    def style(self) -> SearchBarStyle:
        """The style in effect: the caller's, else the theme's, else the default, with the MD3 baseline numbers."""
        theme = self._resolvable_theme()
        if self._user_style is not None:
            return self._user_style
        if theme is None:
            return SearchBarStyle()
        return SearchBarStyle.from_theme(theme)

    @property
    def _dense(self) -> SearchBarStyle:
        """:attr:`style` with the form factor's density applied: what the bar measures and paints with."""
        theme = self._resolvable_theme()
        base = self.style
        form_factor = default_form_factor() if theme is None else form_factor_of(self)
        shrink = density_shrink(base.density, form_factor.search_bar, _DENSITY_FLOOR)
        if shrink == 0:
            return base
        memo = self._dense_style
        if memo is None or memo[0] is not base or memo[1] != shrink:
            dense = base.copy_with(
                container_height=base.container_height - shrink,
                icon_target=base.icon_target - shrink,
                density=0,
            )
            memo = self._dense_style = (base, shrink, dense)
        return memo[2]

    # ------------------------------------------------------------------
    # Value / focus
    # ------------------------------------------------------------------

    @property
    def value(self) -> str:
        """Return the current query text."""
        return self._editable.value

    @value.setter
    def value(self, new_text: str) -> None:
        self._editable.value = new_text

    @property
    def should_show_focus_ring(self) -> bool:
        """Show the ring only for keyboard focus, per MD3."""
        return self._editable.state.focused and not self._editable.is_focus_from_pointer

    def focus(self) -> None:
        """Programmatically focus the bar (keyboard-style focus)."""
        self._editable.focus()

    def corner_radii_pixels(self, width: float, height: float) -> Tuple[float, float, float, float]:
        """Fully rounded: ``md.comp.search-bar.container.shape``."""
        r = float(height) / 2.0
        return (r, r, r, r)

    def _handle_press(self, event) -> None:
        # Route focus through the editable's pointer entry point so the ring is
        # suppressed for clicks, per MD3. Tappable icons are _BarIconButton
        # children handling their own press, so they never reach here.
        self._editable.request_focus_from_pointer()

    def _handle_editable_change(self, new_text: str) -> None:
        # The placeholder shows and hides with the text.
        self.invalidate()
        if self._on_change is not None:
            invoke_event_handler(
                self._on_change,
                new_text,
                error_key="search_bar_on_change",
                error_msg="SearchBar on_change raised",
                owner_name=type(self).__name__,
            )

    def _handle_editable_submit(self, value: str) -> None:
        if self._on_submit is None:
            return
        invoke_event_handler(
            self._on_submit,
            value,
            error_key="search_bar_on_submit",
            error_msg="SearchBar on_submit raised",
            owner_name=type(self).__name__,
        )

    def _handle_editable_focus_change(self, focused: bool, source: FocusSource) -> None:
        self.focused.value = bool(focused)
        self.invalidate()
        if self._on_focus_change is not None:
            invoke_event_handler(
                self._on_focus_change,
                focused,
                source,
                error_key="search_bar_on_focus_change",
                error_msg="SearchBar on_focus_change raised",
                owner_name=type(self).__name__,
            )

    # ------------------------------------------------------------------
    # Layout / paint
    # ------------------------------------------------------------------

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        """The bar is as wide as it is given and as tall as the style's container."""
        style = self._dense
        width = int(max_width) if max_width is not None else int(style.min_width)
        height = int(style.container_height)
        if max_height is not None:
            height = min(height, int(max_height))
        return (width, height)

    def _slot_bounds(self, width: int) -> Tuple[float, float]:
        """Return the x range available to the input text."""
        style = self._dense

        if self.leading_icon is not None:
            text_left = style.leading_space + style.icon_target + style.icon_label_gap
        else:
            # md.comp.search-bar.contained.no-actions.leading-space
            text_left = 16.0

        if self.trailing_icon is not None:
            text_right = width - style.trailing_space - style.icon_target - style.icon_label_gap
        else:
            text_right = width - 16.0

        return (text_left, text_right)

    def layout(self, width: int, height: int) -> None:
        """Place the icons in their targets and the editable between them."""
        super().layout(width, height)

        style = self._dense

        if self.leading_icon is not None:
            lw, lh = self.leading_icon.preferred_size()
            ix = style.leading_space + (style.icon_target - lw) / 2.0
            iy = (height - lh) / 2.0
            self.leading_icon.layout(lw, lh)
            self.leading_icon.set_layout_rect(int(ix), int(iy), int(lw), int(lh))

        if self.trailing_icon is not None:
            tw, th = self.trailing_icon.preferred_size()
            ix = width - style.trailing_space - style.icon_target + (style.icon_target - tw) / 2.0
            iy = (height - th) / 2.0
            self.trailing_icon.layout(tw, th)
            self.trailing_icon.set_layout_rect(int(ix), int(iy), int(tw), int(th))

        text_left, text_right = self._slot_bounds(width)
        text_w = max(0, int(text_right - text_left))
        self._editable.layout(text_w, height)
        self._editable.set_layout_rect(int(text_left), 0, text_w, height)

    def _get_font(self, size: int):
        tf = get_typeface(
            candidate_files=None,
            family_candidates=get_default_font_fallbacks(),
            pkg_font_dir=None,
            fallback_to_default=True,
        )
        return make_font(tf, size)

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        """Draw the container, the state layer, the text and the icons."""
        if canvas is None:
            return

        self.set_last_rect(x, y, width, height)
        style = self._dense
        theme = self._resolvable_theme()

        container_color = resolve_color_to_rgba(style.container_color, theme=theme)
        paint_container = make_paint(color=container_color)
        rect = make_rect(x, y, width, height)
        if rect is not None and paint_container is not None:
            draw_round_rect(canvas, rect, list(self.corner_radii_pixels(width, height)), paint_container)

        self.draw_state_layer(canvas, x, y, width, height)

        reach = DrawnReach(self, x, y, width, height)
        if self._editable.value:
            self._draw_editable(canvas, x, y)
        else:
            self._draw_placeholder(canvas, x, y, width, height, reach=reach)
            # The cursor still belongs on screen while the bar is focused and
            # empty, so the editable paints underneath the placeholder text.
            if self._editable.state.focused:
                self._draw_editable(canvas, x, y)

        self._draw_icons(canvas, x, y)
        self._drawn_reach = reach.kept()

        if self.should_show_focus_ring:
            self.draw_focus_indicator(canvas, x, y, width, height)

    def _drawn_outsets(self) -> Optional[Tuple[int, int, int, int]]:
        # A long placeholder runs past the bar.
        return drawn_outsets(self, self._drawn_reach)

    def _draw_editable(self, canvas, x: int, y: int) -> None:
        rect = self._editable.layout_rect
        if rect is None:
            return
        rel_x, rel_y, w, h = rect
        self._editable.set_last_rect(x + rel_x, y + rel_y, w, h)
        self._editable.paint(canvas, x + rel_x, y + rel_y, w, h)

    def _draw_placeholder(
        self, canvas, x: int, y: int, width: int, height: int, *, reach: Optional[DrawnReach] = None
    ) -> None:
        if not self._placeholder:
            return

        style = self._dense
        font = self._get_font(style.font_size)
        if font is None:
            return

        color = resolve_color_to_rgba(style.supporting_text_color, theme=self._resolvable_theme())
        paint = make_paint(color=color)
        blob = make_text_blob(self._placeholder, font)
        if blob is None or paint is None:
            return

        metrics = font.getMetrics()
        baseline = y + (height - (-metrics.fAscent + metrics.fDescent)) / 2.0 - metrics.fAscent
        text_left, _ = self._slot_bounds(width)
        canvas.drawTextBlob(blob, x + text_left, baseline, paint)
        if reach is not None:
            reach.add_blob(blob, x + text_left, baseline)

    def _draw_icons(self, canvas, x: int, y: int) -> None:
        for icon in (self.leading_icon, self.trailing_icon):
            if icon is None:
                continue
            rect = icon.layout_rect
            if rect is None:
                continue
            ix, iy, iw, ih = rect
            icon.paint(canvas, x + ix, y + iy, iw, ih)


class _SearchPane(Widget):
    """The box a search bar is given, with the bar inset inside it.

    Owns the 24dp <-> 12dp margin animation. The child is the bar itself, or
    the bar wrapped in a popup modifier — either way it is laid out at the
    inset rect, so a popup anchored to it tracks the animation.
    """

    def __init__(
        self,
        child: Widget,
        *,
        core: _SearchBarCore,
        width: SizingLike = None,
    ) -> None:
        super().__init__(width=width)
        self._child = child
        self._core = core
        self._margin = Animatable(core._dense.margin, motion=SEARCH_BAR_FOCUS_MARGIN)
        self.add_child(child)

    def on_mount(self) -> None:
        """Track focus for the margin target, and relayout as it animates."""
        super().on_mount()
        # Bound rather than subscribed bare: a running Animatable is held by
        # the clock, so a bare subscribe keeps every unmounted pane alive.
        self.bind(self._margin.subscribe(lambda _v: self.mark_needs_layout()))
        self._observe(self._core.focused, self._on_focus_changed)

    def _on_focus_changed(self, focused: bool) -> None:
        style = self._core._dense
        self._margin.target = style.focused_margin if focused else style.margin

    def _bar_rect(self, width: int, height: int) -> Tuple[int, int, int, int]:
        """Return the bar's rect inside this box: inset, capped, centred.

        The edges are **rounded**, and rounded as edges rather than as an
        origin and a size. Truncating instead turns the spring's settling
        overshoot -- five millionths of a pixel -- into a full-pixel jump on the
        one frame it happens, which reads as a visible twitch at the end of the
        animation. Rounding x and w independently has the same failure in
        slower motion: the two disagree by a pixel and the bar breathes.
        """
        style = self._core._dense
        margin = float(self._margin.value)

        bar_w = width - 2.0 * margin
        if bar_w > style.max_width:
            # Cap and centre, rather than growing with the box.
            bar_w = style.max_width
        # ``min_width`` deliberately yields to a narrower box: overflowing the
        # allotted space is a worse failure than a sub-spec bar in a small
        # window.
        bar_w = max(0.0, min(bar_w, float(width)))

        left = (width - bar_w) / 2.0
        x0 = int(round(left))
        x1 = int(round(left + bar_w))
        return (x0, 0, x1 - x0, int(height))

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        """As wide as allowed (or as sized), and as tall as the bar."""
        style = self._core._dense
        w_dim = self.width_sizing

        if w_dim.kind == "fixed":
            width = int(w_dim.value)
        elif max_width is not None:
            width = int(max_width)
        else:
            width = int(style.min_width + 2 * style.margin)

        if max_width is not None:
            width = min(width, int(max_width))

        height = int(style.container_height)
        if max_height is not None:
            height = min(height, int(max_height))
        return (width, height)

    def layout(self, width: int, height: int) -> None:
        """Lay the child out at the inset bar rect."""
        super().layout(width, height)
        bx, by, bw, bh = self._bar_rect(width, height)
        self._child.layout(bw, bh)
        self._child.set_layout_rect(bx, by, bw, bh)

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        """Paint the child; the pane's own margins stay empty by design."""
        self.set_last_rect(x, y, width, height)
        rect = self._child.layout_rect
        if rect is None:
            return
        cx, cy, cw, ch = rect
        self._child.paint(canvas, x + cx, y + cy, cw, ch)

    def hit_test(self, x: int, y: int):
        """Only the bar is interactive; the margins are not."""
        return self._resolve_hit(x, y, child_hit=self._hit_test_children(x, y), self_opaque=False)


class _DockedContainer(Widget):
    """The docked container: the surface below the bar.

    ``md.comp.search-view.contained.docked.results.shape`` (medium rounding) on
    ``surface-container-high``, with no elevation. The bar keeps the focus
    while the container is pressed, its surface included.
    """

    def __init__(
        self,
        content: Widget,
        *,
        style: DockedSearchBarStyle,
        bar_rect: Callable[[], Optional[Tuple[float, float, float, float]]],
        viewport_height: Callable[[], Optional[int]],
    ) -> None:
        super().__init__()
        self._content = content
        self._style = style
        self._bar_rect = bar_rect
        self._viewport_height = viewport_height
        # The bar width and the viewport height the last measure read.
        self._measured_against: Optional[Tuple[Optional[int], Optional[int]]] = None
        self.add_child(content)

    def on_mount(self) -> None:
        super().on_mount()
        watch_placement_inputs(self)

    def on_unmount(self) -> None:
        unwatch_placement_inputs(self)
        super().on_unmount()

    def placement_inputs_changed(self) -> bool:
        """Whether the bar's width or the viewport's height has changed since the last measure."""
        return self._measured_against is not None and self._measure_inputs() != self._measured_against

    def _measure_inputs(self) -> Tuple[Optional[int], Optional[int]]:
        bar = self._bar_rect()
        return (int(bar[2]) if bar is not None else None, self._viewport_height())

    def _resolvable_theme(self) -> "Theme | None":
        from nuiitivet.widgeting.context_lookup import is_premature_lookup

        if is_premature_lookup(self):
            return None

        from nuiitivet.theme.theme import Theme

        return Theme.of(self)

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        """Match the bar's width; size the height to the MD3 range.

        ``min_height`` is a floor, not a preference: the container is never
        shrunk below it, and in a window with less room than that it simply
        overflows. That is the honest failure — a search bar does not belong
        somewhere its container cannot open, and a window too small to show
        them is not a case worth contorting the layout for. Overflowing stays
        harmless because ``popup`` never slides content along the placement
        axis, so an overflowing container cannot end up over the bar.

        The bounds cannot come from ``max_height``:
        ``_AnchoredOverlayPosition.layout`` measures its child through
        ``preferred_size(child)`` with no constraints at all, so an overlay's
        content is always measured unbounded. The viewport is resolved from the
        tree instead, and the container is measured again when the bar's width
        or the viewport's height changes.
        """
        style = self._style

        bar_width, viewport = self._measured_against = self._measure_inputs()
        if bar_width is not None:
            width = bar_width
        elif max_width is not None:
            width = min(int(max_width), int(style.bar.max_width))
        else:
            width = int(style.bar.min_width)

        if viewport is None and max_height is not None:
            viewport = int(max_height)

        _, content_h = self._content.preferred_size(width, viewport)
        height = int(content_h)

        if viewport is not None:
            height = min(height, int(viewport * style.max_height_ratio))
        # The floor is applied last, so it wins over the two-thirds cap in a
        # window short enough for the two to disagree.
        height = max(height, int(style.min_height))

        return (int(width), int(height))

    def layout(self, width: int, height: int) -> None:
        """Fill the container with the app's content widget."""
        super().layout(width, height)
        self._content.layout(width, height)
        self._content.set_layout_rect(0, 0, width, height)

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        """Draw the rounded surface, then the app's content on top."""
        if canvas is None:
            return

        self.set_last_rect(x, y, width, height)
        style = self._style

        color = resolve_color_to_rgba(style.container_color, theme=self._resolvable_theme())
        paint = make_paint(color=color)
        rect = make_rect(x, y, width, height)
        if rect is not None and paint is not None:
            draw_round_rect(canvas, rect, style.corner_radius, paint)

        rel = self._content.layout_rect
        if rel is None:
            return
        cx, cy, cw, ch = rel
        self._content.set_last_rect(x + cx, y + cy, cw, ch)
        self._content.paint(canvas, x + cx, y + cy, cw, ch)

    def hit_test(self, x: int, y: int):
        """Route hits to the app's content first, then to the surface."""
        return self._resolve_hit(x, y, child_hit=self._content.hit_test(x, y), self_opaque=True)

    def keeps_focus_on_press(self) -> bool:
        """A press here leaves the focus in the bar."""
        return True


class _Suggestion(InteractiveWidget):
    """One suggestion: a one-line MD3 list item that takes no focus.

    The bar keeps the focus. The active suggestion shows the focus state
    layer and no ring.
    """

    def __init__(
        self,
        text: str,
        *,
        index: int,
        active: ReadOnlyStateProtocol[Optional[int]],
        on_pick: Callable[[int], None],
    ) -> None:
        self._index = index
        self._on_pick = on_pick
        self._active = False
        super().__init__(
            child=Container(
                Text(text, type_scale=TypeScale.BODY_LARGE, max_lines=1, overflow="ellipsis", soft_wrap=False),
                width=Sizing.weight(),
                height=Sizing.weight(),
                padding=(_SUGGESTION_INSET, 0, _SUGGESTION_INSET, 0),
                alignment=("start", "center"),
            ),
            on_click=self._pick,
            focusable=False,
            width=Sizing.weight(),
            height=_SUGGESTION_HEIGHT,
        )
        self._observe(active, self._apply_active)

    def _apply_active(self, index: Optional[int]) -> None:
        active = index == self._index
        if active != self._active:
            self._active = active
            self.invalidate()

    def _pick(self) -> None:
        self._on_pick(self._index)

    def _get_active_state_layer_opacity(self) -> float:
        opacity = super()._get_active_state_layer_opacity()
        return max(opacity, self._FOCUS_OPACITY) if self._active else opacity

    def _semantics(self) -> Optional[Semantics]:
        return Semantics(role=SemanticsRole.LIST_BOX_OPTION, selected=self._active)


def _list_box_semantics() -> Semantics:
    return Semantics(role=SemanticsRole.LIST_BOX)


class _SuggestionList(ComposableWidget):
    """The docked container's list of suggestions, one row each, rebuilt as they change."""

    def __init__(
        self,
        suggestions: SuggestionsLike,
        *,
        active: ReadOnlyStateProtocol[Optional[int]],
        on_pick: Callable[[int], None],
    ) -> None:
        super().__init__()
        self._suggestions = suggestions
        self._active = active
        self._on_pick = on_pick
        self._rows: list[_Suggestion] = []
        self._built_items: Optional[list[str]] = None
        attach_semantics(self, SemanticsNode(_list_box_semantics))
        if isinstance(suggestions, StateBase):
            # Observed, not subscribed: the list is mounted only while the container is open.
            self._observe(suggestions, self._apply_suggestions)

    @property
    def items(self) -> list[str]:
        """The suggestions now, in order."""
        suggestions = self._suggestions
        if isinstance(suggestions, StateBase):
            return [str(item) for item in suggestions.value]
        return [str(item) for item in cast(Sequence[str], suggestions)]

    def row(self, index: int) -> Optional[_Suggestion]:
        """Return the row built for the suggestion at ``index``, or ``None``."""
        return self._rows[index] if 0 <= index < len(self._rows) else None

    def _apply_suggestions(self, _items: Sequence[str]) -> None:
        if self.built_child is not None and self.items != self._built_items:
            self.rebuild()

    def build(self) -> Widget:
        """Return the rows in a column that scrolls."""
        active, on_pick = self._active, self._on_pick
        self._built_items = self.items
        self._rows = [
            _Suggestion(text, index=i, active=active, on_pick=on_pick) for i, text in enumerate(self._built_items)
        ]
        column = Column(
            self._rows, width=Sizing.weight(), padding=(0, _SUGGESTION_LIST_INSET, 0, _SUGGESTION_LIST_INSET)
        )
        return VerticalScrollable(column)


class SearchBar(ComposableWidget):
    """Material Design 3 search bar (contained variant).

    The bar is drawn inset inside the box this widget is given: 24dp on each
    side, animating to 12dp while focused. ``width`` therefore names the
    **box**, not the bar — which keeps the widget's footprint stable when it is
    focused, instead of reflowing its siblings.

    There is no full-screen search widget. To build one, lay out your own
    screen and place a ``SearchBar`` in it; the bar brings its own margin
    animation with it.

    The bar has no avatar slot and no disabled state. Its one trailing slot,
    ``trailing_icon``, is generic: clearing the query is one use of it. A
    click on a tappable icon leaves the focus where it is, so the user keeps
    typing after a clear; Tab still stops on the icon.
    """

    def __init__(
        self,
        value: Union[str, ReadOnlyStateProtocol[str]] = "",
        *,
        placeholder: str | None = None,
        leading_icon: IconLike = "search",
        on_tap_leading_icon: Optional[Callable[[], None]] = None,
        trailing_icon: IconLike = None,
        on_tap_trailing_icon: Optional[Callable[[], None]] = None,
        on_change: Optional[StrCallback] = None,
        on_user_edit: Optional[StrCallback] = None,
        on_submit: Optional[StrCallback] = None,
        on_focus_change: Optional[FocusChangeCallback] = None,
        input_filter: Optional[InputFilterLike] = None,
        width: SizingLike = None,
        style: Optional[SearchBarStyle] = None,
        padding: PaddingLike = 0,
        key: Optional[str] = None,
    ) -> None:
        """Initialize SearchBar.

        Args:
            value: Initial query text, or the State holding it. Edits are
                written back to a writable State, exactly as for ``TextField``.
            placeholder: Supporting text shown inside the bar while it is empty.
            leading_icon: Icon source (Symbol/str, or a State of them).
            on_tap_leading_icon: Makes the leading icon a tappable icon button.
            trailing_icon: Icon source for the trailing slot.
            on_tap_trailing_icon: Makes the trailing icon a tappable icon button.
                The slot is generic — clearing the query is one use of it, not a
                built-in behaviour.
            on_change: Callback invoked with the query as it changes, by the
                user or by code assigning the bound State, for a side effect of
                the change. The State bound to *value* carries the same signal
                without it.
            on_user_edit: Callback invoked with the query the user produced,
                composition included, and never for an assignment by code.
            on_submit: Callback invoked with the query when Enter is pressed.
                Fires on every press, including a repeat on an unchanged query,
                and never on focus loss.
            on_focus_change: Callback invoked as focus arrives and leaves, with
                ``(focused, source)`` -- the same signature as ``focusable()``. It
                can arrive more than once with ``focused=True`` for a single
                acquisition, because the *source* is re-announced when the user
                switches from keyboard to pointer; ``focused=False`` arrives once.
            input_filter: Rule applied to text as the user types it.
            width: Sizing for the **box**, not for the bar drawn inside it. The bar
                is the box minus the margins, so ``width=440`` draws a 392dp bar
                that grows to 416dp when the user clicks into it, while the
                widget's own footprint stays 440dp and nothing beside it moves. The
                bar is capped at 720dp and centred when the box is wider; in a box
                too narrow for the 360dp minimum it shrinks to fit rather than
                overflowing.
            padding: Insets from the allocated rect to the box.
            style: Custom style configuration.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        super().__init__(padding=padding, key=key)
        self._width = width
        # Built once and reused across rebuilds so focus and cursor position
        # survive recomposition.
        self._core = _SearchBarCore(
            value=value,
            placeholder=placeholder,
            leading_icon=leading_icon,
            on_tap_leading_icon=on_tap_leading_icon,
            trailing_icon=trailing_icon,
            on_tap_trailing_icon=on_tap_trailing_icon,
            on_change=on_change,
            on_user_edit=on_user_edit,
            on_submit=on_submit,
            on_focus_change=on_focus_change,
            input_filter=input_filter,
            style=style,
        )

    @property
    def value(self) -> str:
        """Return the current query text."""
        return self._core.value

    def focus(self) -> None:
        """Programmatically focus the bar."""
        self._core.focus()

    def build(self) -> Widget:
        """Return the pane, with the bar inset inside it."""
        return _SearchPane(self._core, core=self._core, width=self._width)


class DockedSearchBar(ComposableWidget):
    """Material Design 3 docked search (contained variant).

    A :class:`SearchBar` with a container anchored 2dp below it. The
    container holds one of two things:

    - ``suggestions``: a list of strings, shown as one-line list items the
      user picks from with the arrow keys or a click. The keyboard focus
      stays in the bar throughout.
    - ``content``: any widget, such as results, a spinner or "no matches",
      which the application swaps from its own States. It is shown, not
      driven: the arrow keys do not reach it.

    Either keeps updating while the container is closed, so gate the query
    pipeline yourself if that matters. In a window too short for it, the
    container keeps its minimum height and extends past the bottom edge; it
    never covers the bar.

    **When the container opens and closes.** The state is a single State,
    writable at any time by the application, that this widget drives from
    these triggers:

    ==================================== ==================================
    Trigger                              Effect
    ==================================== ==================================
    Focus gained                         Open — including on an empty query,
                                         which is where MD3 shows recent
                                         searches
    A tap on the bar                     Open — focus cannot re-fire when the
                                         bar already holds it, so the tap
                                         itself is a trigger
    User edits the text                  Open, even if it was just closed
    Down                                 Open, when closed
    Enter, or a pick of a suggestion     Close when *close_on_enter*
    Escape                               Close, leaving the bar focused —
                                         typing reopens. With nothing to
                                         close, Escape is not claimed
    Focus lost, or a tap outside         Close. Neither the bar nor the
                                         container is outside: a tap on
                                         either leaves the focus in the bar
    ==================================== ==================================

    The edit trigger is what makes "Enter closes the panel, results render on
    the page" work: focus never changed, so without it the panel could not
    come back. It counts *user* edits only — assigning to ``value``, or a
    write to the bound State, does not reopen the container, so filling
    the bar in after a pick stays closed. The tap trigger covers the pointer
    half of the same gap.

    **The active suggestion.** While the container is open, Down and Up move
    an active suggestion through the list and back to none past either end.
    It shows a state layer, and assistive technology reads it as the combo
    box's active option. Typing still edits the bar. A change of the text or
    of the suggestions, and a close, leave no suggestion active. With one
    active, Enter picks it in place of a submit, and Escape clears it in
    place of a close. A pick, by Enter or by a click, calls *on_select* with
    the suggestion. The application's next write of the query puts the caret
    at its end, unless the user moves the caret or types first.

    Escape rides the window's back-event path, which closes the topmost
    overlay entry — this container, when it is open — without moving focus.
    When the container is closed the path declines the key, so an enclosing
    handler (a dialog, the navigator) still sees it.
    """

    def __init__(
        self,
        value: Union[str, ReadOnlyStateProtocol[str]] = "",
        *,
        content: Optional[Widget] = None,
        suggestions: Optional[SuggestionsLike] = None,
        on_select: Optional[StrCallback] = None,
        is_open: Optional[State[bool]] = None,
        close_on_enter: bool = True,
        placeholder: str | None = None,
        leading_icon: IconLike = "search",
        on_tap_leading_icon: Optional[Callable[[], None]] = None,
        trailing_icon: IconLike = None,
        on_tap_trailing_icon: Optional[Callable[[], None]] = None,
        on_change: Optional[StrCallback] = None,
        on_user_edit: Optional[StrCallback] = None,
        on_submit: Optional[StrCallback] = None,
        on_focus_change: Optional[FocusChangeCallback] = None,
        input_filter: Optional[InputFilterLike] = None,
        width: SizingLike = None,
        style: Optional[DockedSearchBarStyle] = None,
        padding: PaddingLike = 0,
        key: Optional[str] = None,
    ) -> None:
        """Initialize DockedSearchBar.

        Args:
            value: Initial query text, or the State holding it.
            content: Widget rendered inside the docked container. Give this or
                *suggestions*.
            suggestions: The strings the container lists for the user to pick
                from, or a State of them. Give this or *content*.
            on_select: Callback invoked with the suggestion the user picks, by
                a click or by Enter on the active one.
            is_open: State holding whether the container is open. Pass one to
                drive or observe it; when omitted an internal one is created and
                exposed as :attr:`is_open`.
            close_on_enter: Whether Enter, and a pick of a suggestion, closes
                the container. The default suits a page that renders its own
                results; pass ``False`` to keep the container up and swap
                ``content`` to the results instead. The close runs before
                *on_submit* and *on_select*, so a search that wants the
                container to stay up can reopen it from inside its own callback.
            placeholder: Supporting text shown inside the bar while it is empty.
            leading_icon: Icon source for the leading slot.
            on_tap_leading_icon: Makes the leading icon a tappable icon button.
            trailing_icon: Icon source for the trailing slot.
            on_tap_trailing_icon: Makes the trailing icon a tappable icon button.
            on_change: Callback invoked with the query as it changes, by the
                user or by code assigning the bound State, for a side effect of
                the change. The State bound to *value* carries the same signal
                without it.
            on_user_edit: Callback invoked with the query the user produced,
                composition included, and never for an assignment by code.
            on_submit: Callback invoked with the query when Enter is pressed.
                Fires on every press, including a repeat on an unchanged query,
                and never on focus loss.
            on_focus_change: Callback invoked as focus arrives and leaves, with
                ``(focused, source)`` -- the same signature as ``focusable()``. It
                can arrive more than once with ``focused=True`` for a single
                acquisition, because the *source* is re-announced when the user
                switches from keyboard to pointer; ``focused=False`` arrives once.
            input_filter: Rule applied to text as the user types it.
            width: Sizing for the box — see :class:`SearchBar`.
            padding: Insets from the allocated rect to the box.
            style: Custom style configuration.
            key: Stable widget identity for dev-bridge targeting and hot reload.

        Raises:
            ValueError: Neither or both of *content* and *suggestions* are
                given, or *on_select* is given without *suggestions*.
        """
        if (content is None) == (suggestions is None):
            raise ValueError("DockedSearchBar takes one of content and suggestions")
        if on_select is not None and suggestions is None:
            raise ValueError("on_select requires suggestions to be provided")
        super().__init__(padding=padding, key=key)
        self._width = width
        self._style = style if style is not None else DockedSearchBarStyle()
        self._close_on_enter = bool(close_on_enter)
        self._on_change = on_change
        self._on_user_edit = on_user_edit
        self._on_submit = on_submit
        self._on_select = on_select
        self._on_focus_change = on_focus_change

        # Kept separate from ``core.focused`` so that an outside tap can close
        # the container (popup writes False here) without claiming the bar lost
        # focus.
        self._is_open: State[bool] = is_open if is_open is not None else State(False)
        # The index of the active suggestion; the focus stays in the bar.
        self._active: State[Optional[int]] = State(None)

        # EditableText declines Enter when it has no on_submit, so the key
        # stays available to a shortcut. The wrapper is withheld unless Enter
        # has something to do here -- the app's callback, closing the
        # container, or both. Without it, the bar's key handler picks an
        # active suggestion on Enter.
        wants_enter = on_submit is not None or self._close_on_enter

        self._core = _SearchBarCore(
            value=value,
            placeholder=placeholder,
            leading_icon=leading_icon,
            on_tap_leading_icon=on_tap_leading_icon,
            trailing_icon=trailing_icon,
            on_tap_trailing_icon=on_tap_trailing_icon,
            on_change=self._handle_change,
            on_user_edit=self._handle_user_edit,
            on_submit=self._handle_submit if wants_enter else None,
            on_focus_change=self._handle_focus_change,
            input_filter=input_filter,
            style=self._style.bar,
            on_key=weak_method_call(self._handle_bar_key),
            combo_box=weak_method_call(self._combo_box_state) if suggestions is not None else None,
        )

        self._suggestions: Optional[_SuggestionList] = None
        if suggestions is not None:
            self._suggestions = _SuggestionList(
                suggestions, active=self._active, on_pick=weak_method_call(self._pick)
            )
            content = self._suggestions
            if isinstance(suggestions, StateBase):
                suggestions.subscribe(self._clear_active)
        assert content is not None

        self._container = _DockedContainer(
            content,
            style=self._style,
            bar_rect=lambda: self._core.global_visual_rect,
            viewport_height=self._viewport_height,
        )
        # Escape asks the popup's content before it closes the container.
        self._popup_content = self._container.modifier(will_pop(weak_method_call(self._handle_will_pop)))
        self._is_open.subscribe(self._on_open_changed)
        self._active.subscribe(self._reveal_active)

    def _viewport_height(self) -> Optional[int]:
        """Return the window's height, read from the topmost laid-out ancestor.

        The docked container lives in the overlay, which is measured
        unbounded, so it cannot learn the viewport from its own constraints.
        The bar is in the app's tree, and the root there is laid out at the
        window size.
        """
        node: Optional["WidgetKernel"] = self._core
        height: Optional[int] = None
        seen: set[int] = set()
        while node is not None and id(node) not in seen:
            seen.add(id(node))
            rect = node.layout_rect
            if rect is not None:
                height = int(rect[3])
            node = node.parent
        return height

    @property
    def value(self) -> str:
        """Return the current query text."""
        return self._core.value

    @property
    def is_open(self) -> State[bool]:
        """State holding whether the docked container is open.

        Writable: setting it opens or closes the container directly. The
        widget writes it too, on the triggers listed in the class docstring.
        """
        return self._is_open

    def focus(self) -> None:
        """Programmatically focus the bar."""
        self._core.focus()

    def _handle_focus_change(self, focused: bool, source: FocusSource) -> None:
        """Drive the container from every focus announcement, then forward.

        Announcements, not ``core.focused`` transitions: a pointer press on the
        already-focused bar re-announces ``focused=True`` (focus itself cannot
        change, so no transition ever fires), and that announcement is the only
        signal a tap on the bar produces once the container was closed by Enter
        or by the application. It is what reopens the container for that tap.
        """
        self._is_open.value = bool(focused)
        if self._on_focus_change is not None:
            invoke_event_handler(
                self._on_focus_change,
                focused,
                source,
                error_key="docked_search_bar_on_focus_change",
                error_msg="DockedSearchBar on_focus_change raised",
                owner_name=type(self).__name__,
            )

    def _handle_user_edit(self, text: str) -> None:
        """Reopen the container for text the user typed, then tell the application.

        Focus does not change when the container was closed by Enter or by the
        application, so this is the only trigger that can bring it back while
        the user keeps working in the bar.
        """
        self._is_open.value = True
        if self._on_user_edit is not None:
            invoke_event_handler(
                self._on_user_edit,
                text,
                error_key="docked_search_bar_on_user_edit",
                error_msg="DockedSearchBar on_user_edit raised",
                owner_name=type(self).__name__,
            )

    def _handle_change(self, text: str) -> None:
        """Leave no suggestion active once the text changes, then tell the application."""
        self._active.value = None
        if self._on_change is not None:
            invoke_event_handler(
                self._on_change,
                text,
                error_key="docked_search_bar_on_change",
                error_msg="DockedSearchBar on_change raised",
                owner_name=type(self).__name__,
            )

    def _handle_submit(self, text: str) -> None:
        """Pick the active suggestion; with none, close the container, then hand the query to the application.

        Closing first lets a search that wants the container to stay up reopen
        it from inside its own callback, and keeps the close from being
        skipped when that callback raises.
        """
        active = self._active.value
        if active is not None:
            self._pick(active)
            return
        if self._close_on_enter:
            self._is_open.value = False
        if self._on_submit is not None:
            invoke_event_handler(
                self._on_submit,
                text,
                error_key="docked_search_bar_on_submit",
                error_msg="DockedSearchBar on_submit raised",
                owner_name=type(self).__name__,
            )

    def _pick(self, index: int) -> None:
        """Close the container as Enter does, then hand the suggestion at ``index`` to the application."""
        items = self._suggestions.items if self._suggestions is not None else []
        if not 0 <= index < len(items):
            return
        if self._close_on_enter:
            self._is_open.value = False
        # The app writes the pick into the query, in on_select or later.
        self._core._editable.end_caret_at_next_write()
        if self._on_select is not None:
            invoke_event_handler(
                self._on_select,
                items[index],
                error_key="docked_search_bar_on_select",
                error_msg="DockedSearchBar on_select raised",
                owner_name=type(self).__name__,
            )

    def _handle_bar_key(self, key: str, modifier_keys: int) -> bool:
        """Take the keys the bar leaves: Down opens a closed container; Down and Up move the active suggestion.

        Enter reaches here only when the bar declines it, and picks the active suggestion.
        """
        if modifier_keys:
            return False
        if key == "enter":
            active = self._active.value
            if active is None:
                return False
            self._pick(active)
            return True
        if key not in ("down", "up"):
            return False
        if not self._is_open.value:
            if key != "down":
                return False
            self._is_open.value = True
            return True
        count = len(self._suggestions.items) if self._suggestions is not None else 0
        if count == 0:
            return False
        # The positions run from none through each suggestion and back to none.
        position = self._active.value
        slot = count if position is None else position
        slot = (slot + (1 if key == "down" else -1)) % (count + 1)
        self._active.value = None if slot == count else slot
        return True

    def _clear_active(self, _value: object = None) -> None:
        self._active.value = None

    def _on_open_changed(self, opened: bool) -> None:
        if not opened:
            self._active.value = None

    def _handle_will_pop(self) -> bool:
        """Let Escape close the container, unless it clears the active suggestion first."""
        if self._active.value is None:
            return True
        self._active.value = None
        return False

    def _reveal_active(self, index: Optional[int]) -> None:
        row = self._suggestions.row(index) if self._suggestions is not None and index is not None else None
        if row is not None and row.layout_rect is not None:
            reveal_widget(row)

    def _combo_box_state(self) -> _ComboBoxState:
        """Whether the list is open, and the entry id of the active suggestion."""
        index = self._active.value
        row = self._suggestions.row(index) if self._suggestions is not None and index is not None else None
        node = row.semantics_node if row is not None else None
        return (bool(self._is_open.value), node.id if node is not None else None)

    def build(self) -> Widget:
        """Return the pane, with a popup anchored to the inset bar.

        The popup's ``offset`` is constant: ``OverlayPosition.anchored``
        places the container again in each frame that moves the anchor, so
        anchoring to the bar (rather than to the pane) tracks the margin
        animation.

        ``flip=False`` keeps the container below the bar even when the window
        is too short for it: it overflows downwards rather than opening
        upwards. Opening above would also be correct MD3 — turn it on if that
        is wanted. Either way the bar is never covered, because ``popup`` only
        ever shifts content along the cross axis.
        """
        anchored = self._core.modifier(
            popup(
                self._popup_content,
                is_open=self._is_open,
                anchor_passthrough=True,
                target_anchor="bottom-left",
                content_anchor="top-left",
                offset=(0.0, self._style.gap),
                flip=False,
            )
        )
        return _SearchPane(anchored, core=self._core, width=self._width)


__all__ = ["SearchBar", "DockedSearchBar"]
