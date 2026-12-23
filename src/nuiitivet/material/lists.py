"""Material Design 3 expressive lists.

The ``List - Common`` token rows left unimplemented are decisions:

- The dragged rows: no reorder feature puts an item in the dragged state.
- The baseline rows (``list-item.container.shape``, the 24dp icon sizes,
  ``leading-image.shape``): the baseline variant is not implemented.
- ``disabled.state-layer`` and ``selected.disabled.state-layer``: a disabled
  item takes no pointer and no focus, so it draws no state layer.
- ``container.elevation``: level 0 draws nothing.
- ``unselected.trailing-icon.color``: the selection control keeps the colours
  of its own style.
- The hover, focus and pressed rows of the label and the icons of an
  unselected item: they repeat the enabled colours.

The ``List - Expand`` rows are ``ExpandableListItem``'s. Its colours follow the
tokens; the spec's figures paint the open rows and the chevron's background
the other way round.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable, Generic, Literal, Optional, Sequence, Tuple, TypeVar, Union, cast

from nuiitivet.animation import Animatable
from nuiitivet.animation.converter import CornerRadiiConverter
from nuiitivet.common.back_reference import back_reference, weak_method_call
from nuiitivet.layout.column import Column
from nuiitivet.layout.container import Container
from nuiitivet.layout.collapsible import Collapsible
from nuiitivet.layout.for_each import BuilderFn, ItemsLike, KeyFn
from nuiitivet.layout.layout_utils import expand_layout_children
from nuiitivet.layout.row import Row
from nuiitivet.layout.scroll_viewport import ScrollViewport, reveal_rect
from nuiitivet.layout.spacer import Spacer
from nuiitivet.layout.stack import Stack
from nuiitivet.material.buttons import IconButton, IconToggleButton
from nuiitivet.material.icon import Icon, IconLike
from nuiitivet.material.interactive_widget import InteractiveWidget
from nuiitivet.material.motion import SPRING_STANDARD_FAST_SPATIAL
from nuiitivet.material.selection_controls import Checkbox, RadioButton, Switch
from nuiitivet.material.styles.icon_style import IconStyle
from nuiitivet.material.styles.list_item_style import ListItemStyle
from nuiitivet.material.styles.list_style import ListStyle
from nuiitivet.material.styles.text_style import TextStyle
from nuiitivet.material.text import LabelLike, Text
from nuiitivet.modifiers.block_focus_traversal import block_focus_traversal
from nuiitivet.modifiers.passthrough_pointer import passthrough_pointer
from nuiitivet.modifiers.transform import opacity, rotate
from nuiitivet.observable import ReadOnlyStateProtocol, State, StateProtocol
from nuiitivet.observable.protocols import MutableStateBase, StateBase
from nuiitivet.rendering.padding import PaddingLike
from nuiitivet.rendering.sizing import Sizing, SizingLike
from nuiitivet.rendering.skia import make_paint, make_rect
from nuiitivet.theme.resolver import resolve_color_to_rgba, with_opacity
from nuiitivet.theme.theme import Theme
from nuiitivet.theme.type_scale import TypeScale
from nuiitivet.theme.types import ColorSpec
from nuiitivet.widgeting.callbacks import VoidCallback, invoke_event_handler
from nuiitivet.widgeting.paint_replay import replay_safe
from nuiitivet.widgeting.widget import ComposableWidget, Widget
from nuiitivet.widgets.box import Box
from nuiitivet.widgets.image import Image, ImageSource
from nuiitivet.widgets.interaction import (
    FocusNode,
    FocusScope,
    FocusSource,
    FocusTraversalPolicy,
    InteractionHostMixin,
)
from nuiitivet.widgets.semantics import Semantics, SemanticsNode, SemanticsRole, ToggleState, attach_semantics

if TYPE_CHECKING:
    from nuiitivet.input.pointer import PointerEvent

T = TypeVar("T")
S = TypeVar("S")

SelectionSide = Literal["leading", "trailing"]
ListAction = Union[IconButton, IconToggleButton]
Corners = Tuple[float, float, float, float]

_SIDES = ("leading", "trailing")
_SINGLE_CONTROLS = ("radio", None)
_MULTI_CONTROLS = ("checkbox", "switch")
_IMAGE_KINDS = ("image", "video", "large_video")
_MAX_ACTIONS = 3

# Space kept above and below a leading element when it decides the item height.
_MEDIA_INSET = 8
# Blank band inside an icon button's box, on each side of its glyph.
_ACTION_INSET = 8
# Blank band inside a selection control's box, on each side of its mark.
_CONTROL_INSET = {"radio": 10, "checkbox": 11, "switch": 0}

_CORNER_CONVERTER = CornerRadiiConverter()

_CONTROL_ROLES = {
    "radio": SemanticsRole.RADIO_BUTTON,
    "checkbox": SemanticsRole.CHECKBOX,
    "switch": SemanticsRole.SWITCH,
}


class _Selection(Generic[S]):
    """What a list's selection holds, where it is kept, and the control that shows it."""

    def __init__(
        self,
        selected: Any,
        initial: S,
        on_change: Callable[[S], None] | None,
        side: Optional[SelectionSide],
        control: Optional[str],
        role: str,
    ) -> None:
        if control is not None and side not in _SIDES:
            raise ValueError(f"side must be one of {_SIDES}, got {side!r}")
        self._external: ReadOnlyStateProtocol[S] | None = selected if isinstance(selected, StateBase) else None
        self._internal: State[S] = State(initial)
        self._on_change = on_change
        self._side: Optional[SelectionSide] = side
        # The control each item draws, ``None`` for none; the role each item tells assistive technology.
        self._control: Optional[str] = control
        self._role = role

    @property
    def _source(self) -> ReadOnlyStateProtocol[S]:
        return self._external if self._external is not None else self._internal

    def _current(self) -> S:
        return self._source.value

    def _assign(self, value: S) -> None:
        """Write ``value`` without calling ``on_change``."""
        if self._external is None:
            self._internal.value = value
        elif isinstance(self._external, MutableStateBase):
            self._external.value = value
        else:
            raise TypeError(f"{type(self).__name__} was given a read-only State; change its source instead")

    def _choose(self, value: S) -> None:
        """Take ``value`` as the user's choice: write a writable State and call ``on_change``."""
        if value == self._current():
            return
        if self._external is None or isinstance(self._external, MutableStateBase):
            self._assign(value)
        if self._on_change is not None:
            invoke_event_handler(
                self._on_change,
                value,
                error_key="list_selection_on_change",
                error_msg="List selection on_change raised",
                owner_name=type(self).__name__,
            )

    def _contains(self, value: object) -> bool:
        raise NotImplementedError

    def _toggle(self, value: Any) -> None:
        raise NotImplementedError


class SingleSelection(_Selection[Optional[T]], Generic[T]):
    """One selected item of a ``ListGroup``, shown by a radio button on each item.

    With ``control=None`` the items draw no radio button: the selected item
    shows by its container and content colours alone, and both sides of
    each item stay free for its own elements. This is the list of a
    list-detail screen, whose chosen row stays highlighted. The keys and
    what assistive technology hears stay those of a radio group.
    """

    def __init__(
        self,
        selected: T | None | StateProtocol[T | None] = None,
        *,
        control: Literal["radio"] | None = "radio",
        on_change: Callable[[T | None], None] | None = None,
        side: Literal["leading", "trailing"] | None = None,
    ) -> None:
        """Initialize SingleSelection.

        Args:
            selected: The ``value`` of the selected item, ``None`` for none,
                or a State of it. A click writes a writable State. A
                read-only State is never written; the list shows what it
                holds.
            control: The control each item draws: ``"radio"``, or ``None``
                to show the selection by the selected colours alone.
            on_change: Called with the ``value`` of the item the user selects.
            side: The side of each item the radio button sits on:
                ``"leading"`` or ``"trailing"``. Defaults to ``"trailing"``.
                A wide list takes ``"leading"``: a trailing radio button
                ends up far from the label it belongs to.

        Raises:
            ValueError: ``control`` is neither ``"radio"`` nor ``None``, or
                ``side`` is given with ``control=None``.
        """
        if control not in _SINGLE_CONTROLS:
            raise ValueError(f"control must be one of {_SINGLE_CONTROLS}, got {control!r}")
        if control is None and side is not None:
            raise ValueError("SingleSelection.side is not allowed with control=None: no control takes a side")
        initial: T | None = selected.value if isinstance(selected, StateBase) else cast("T | None", selected)
        side = None if control is None else side or "trailing"
        super().__init__(selected, initial, on_change, side, control, "radio")

    @property
    def selected(self) -> T | None:
        """The ``value`` of the selected item, ``None`` for none."""
        return self._current()

    @property
    def control(self) -> Optional[str]:
        """The control each item draws: ``"radio"``, or ``None`` for none."""
        return self._control

    @property
    def side(self) -> Optional[SelectionSide]:
        """The side of each item the radio button sits on, ``None`` with ``control=None``."""
        return self._side

    def _contains(self, value: object) -> bool:
        return value is not None and self._current() == value

    def _toggle(self, value: Any) -> None:
        self._choose(value)


class MultiSelection(_Selection["frozenset[T]"], Generic[T]):
    """The selected items of a ``ListGroup``, shown by a checkbox or a switch on each item."""

    def __init__(
        self,
        selected: frozenset[T] | StateProtocol[frozenset[T]] = frozenset(),
        *,
        control: Literal["checkbox", "switch"] = "checkbox",
        on_change: Callable[[frozenset[T]], None] | None = None,
        side: Literal["leading", "trailing"] = "trailing",
    ) -> None:
        """Initialize MultiSelection.

        Args:
            selected: The ``value`` of each selected item, or a State of
                them. A click writes a writable State. A read-only State is
                never written; the list shows what it holds.
            control: The control each item draws: ``"checkbox"`` or ``"switch"``.
            on_change: Called with the selected values after the user
                selects or deselects an item.
            side: The side of each item the control sits on: ``"leading"``
                or ``"trailing"``. A wide list such as a file list takes
                ``"leading"``: a trailing control ends up far from the label
                it belongs to.
        """
        if control not in _MULTI_CONTROLS:
            raise ValueError(f"control must be one of {_MULTI_CONTROLS}, got {control!r}")
        initial: frozenset[T] = (
            selected.value if isinstance(selected, StateBase) else frozenset(cast("frozenset[T]", selected))
        )
        super().__init__(selected, initial, on_change, side, control, control)

    @property
    def selected(self) -> frozenset[T]:
        """The ``value`` of each selected item."""
        return self._current()

    @property
    def side(self) -> SelectionSide:
        """The side of each item the control sits on."""
        return cast(SelectionSide, self._side)

    @property
    def control(self) -> str:
        """The control each item draws: ``"checkbox"`` or ``"switch"``."""
        return cast(str, self._control)

    def _assign(self, value: frozenset[T]) -> None:
        super()._assign(frozenset(value))

    def _contains(self, value: object) -> bool:
        return value in self._current()

    def _toggle(self, value: Any) -> None:
        self._choose(self._current() ^ frozenset((value,)))


ListSelection = Union[SingleSelection[Any], MultiSelection[Any]]


class ListAvatar:
    """A picture shown as the leading avatar of a ``ListItem``."""

    def __init__(self, image: ImageSource | ReadOnlyStateProtocol[ImageSource]) -> None:
        """Initialize ListAvatar.

        Args:
            image: Encoded PNG or JPEG bytes, a ``Raster``, or a State of
                one of them. The picture fills the avatar's circle.
        """
        self.image = image


class ListImage:
    """A picture shown as the leading image of a ``ListItem``."""

    def __init__(
        self,
        source: ImageSource | ReadOnlyStateProtocol[ImageSource],
        *,
        kind: Literal["image", "video", "large_video"] = "image",
    ) -> None:
        """Initialize ListImage.

        Args:
            source: Encoded PNG or JPEG bytes, a ``Raster``, or a State of
                one of them.
            kind: The box the picture fills: ``"image"`` 56 by 56,
                ``"video"`` 100 by 56, ``"large_video"`` 114 by 64.
        """
        if kind not in _IMAGE_KINDS:
            raise ValueError(f"kind must be one of {_IMAGE_KINDS}, got {kind!r}")
        self.source = source
        self.kind = kind


def _given(**elements: object) -> list[str]:
    """The names of the parameters that were given, in the order written."""
    return [name for name, element in elements.items() if element is not None]


def _checked_actions(actions: Sequence[ListAction]) -> Tuple[ListAction, ...]:
    checked = tuple(actions)
    if len(checked) > _MAX_ACTIONS:
        raise ValueError(f"ListItem.actions holds at most {_MAX_ACTIONS}, got {len(checked)}")
    for action in checked:
        if not isinstance(action, (IconButton, IconToggleButton)):
            raise TypeError(f"ListItem.actions takes IconButton or IconToggleButton, got {type(action).__name__}")
    return checked


def _paint_divider(widget: Widget, canvas: Any, style: ListStyle, x: int, y: int, width: int, height: int) -> None:
    """Draw the list's divider in the gap below the rect of ``widget``."""
    if style.dividers == "none" or canvas is None:
        return
    color = resolve_color_to_rgba(style.divider_color, theme=Theme.of(widget))
    if color is None:
        return
    left = x
    right = x + width
    if style.dividers == "inset":
        left += style.leading_space
        right -= style.trailing_space
    rect = make_rect(left, y + height, max(0, right - left), style.divider_height)
    canvas.drawRect(rect, make_paint(color=color))


class _ItemRadio(RadioButton[None]):
    """The radio button of a single-select item: it shows what the item tells it."""

    def __init__(self, *, disabled: bool) -> None:
        # The list holds the selection; the radio's own group is never written.
        super().__init__(None, group=State(None), disabled=disabled)

    def _selected(self) -> bool:
        return bool(self.value)


class ListItem(InteractiveWidget):
    """One row of a ``ListGroup``.

    The item is 56, 72 or 88 pixels tall. The texts it declares decide the
    height: a label alone the first, an overline or one supporting line the
    second, more the third. A leading image or video thumbnail raises it to
    the height that holds the picture. Every text is cut with an ellipsis at
    its line count.

    The list gives the item its style, its corners and its selection control.
    A ``ListItemStyle`` gives this item colours of its own over the list's.
    An item mounted outside a ``ListGroup`` reports a ``TypeError``.
    """

    # What the list tells the item when it mounts; until then the item stands as a list's only one.
    _control_kind: Optional[str] = None
    _control_side: Optional[str] = None
    # The role the item tells assistive technology in a list with a selection, drawn control or not.
    _selection_role: Optional[str] = None
    _control: Optional[Widget] = None
    _built_for: Optional[Tuple[ListStyle, Optional[str], Optional[str]]] = None
    _selected = False
    _index = 0
    _first = True
    _last = True
    # Whether a divider runs below the item, and whether the item is a row of an open expandable item.
    _divider = False
    _grouped = False
    _placed = False
    # What each action's ``disabled`` was before the item disabled it; ``None`` while the item is enabled.
    _actions_own_disabled: Optional[Tuple[bool, ...]] = None

    def __init__(
        self,
        label: LabelLike,
        *,
        overline: LabelLike | None = None,
        supporting_text: LabelLike | None = None,
        supporting_lines: Literal[1, 2] = 1,
        leading_icon: IconLike | None = None,
        leading_avatar: LabelLike | ListAvatar | None = None,
        leading_image: ListImage | None = None,
        trailing_text: LabelLike | None = None,
        trailing_icon: IconLike | None = None,
        actions: Sequence[IconButton | IconToggleButton] = (),
        on_click: VoidCallback | None = None,
        value: object = None,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        style: ListItemStyle | ReadOnlyStateProtocol[Optional[ListItemStyle]] | None = None,
        key: str | None = None,
    ) -> None:
        """Initialize ListItem.

        Args:
            label: The item's main text, one line.
            overline: A short line above the label.
            supporting_text: Text below the label.
            supporting_lines: The lines ``supporting_text`` may take: 1 or 2.
            leading_icon: An icon before the texts.
            leading_avatar: An avatar before the texts: initials, or a
                ``ListAvatar`` for a picture.
            leading_image: A picture or video thumbnail before the texts.
            trailing_text: A short text after the texts.
            trailing_icon: An icon after the texts.
            actions: Icon buttons at the trailing end, in the order given, at
                most three. Each takes the item's full height as its target.
            on_click: Called on a click anywhere outside ``actions``, and on
                Space or Enter.
            value: What names this item in the list's selection. Required
                in a list with a selection.
            disabled: Whether the item ignores interaction, or a State of it.
                A disabled item disables its ``actions`` too.
            style: Colours of this item over the list's, or a State of them.
                ``None`` takes the list's colours.
            key: Stable widget identity for dev-bridge targeting and hot reload.

        Raises:
            TypeError: More than one of ``leading_icon``, ``leading_avatar``
                and ``leading_image`` is given, or an action is no icon button.
            ValueError: ``actions`` holds more than three, or
                ``supporting_lines`` is neither 1 nor 2.
        """
        leading = _given(leading_icon=leading_icon, leading_avatar=leading_avatar, leading_image=leading_image)
        if len(leading) > 1:
            raise TypeError(f"ListItem takes one leading element, got {' and '.join(leading)}")
        if supporting_lines not in (1, 2):
            raise ValueError(f"ListItem.supporting_lines must be 1 or 2, got {supporting_lines!r}")
        self._actions = _checked_actions(actions)

        #: The item's main text.
        self.label = label
        self._overline = overline
        self._supporting_text = supporting_text
        self._supporting_lines = int(supporting_lines)
        self._leading_icon = leading_icon
        self._leading_avatar = leading_avatar
        self._leading_image = leading_image
        self._trailing_text = trailing_text
        self._trailing_icon = trailing_icon
        self._user_on_click = on_click
        #: What names this item in the list's selection.
        self.option_value = value

        self._group: Callable[[], Optional[ListGroup]] = back_reference(None)
        self._style: ListStyle = ListStyle.default()
        self._interactive = on_click is not None
        self._text_colors: list[Tuple[Text, str]] = []
        # Each icon with its side: "leading" or "trailing".
        self._icon_widgets: list[Tuple[Icon, str]] = []
        self._item_style: Optional[ListItemStyle] = None

        outer = self._style.outer_corner_radius
        # The spring carries its velocity into a new target: a hover that turns into a press retargets mid-flight.
        self._corner_anim: Animatable[Corners] = Animatable.vector(
            initial_value=(outer, outer, outer, outer),
            converter=_CORNER_CONVERTER,
            motion=SPRING_STANDARD_FAST_SPATIAL,
        )

        handlers: dict[str, Any] = {}
        if on_click is not None:
            handlers = {"on_click": on_click, "on_press": self._handle_press, "on_release": self._handle_press}
        super().__init__(
            child=None,
            on_hover=self._handle_hover,
            disabled=disabled,
            state_layer_color=self._style.state_layer_color,
            width=Sizing.weight(),
            height=Sizing.fixed(self._item_height()),
            background_color=self._style.container_color,
            corner_radius=self._corner_anim.value,
            # The list is the Tab stop; it moves the focus between its items.
            traversable=False,
            key=key,
            **handlers,
        )
        self._corner_anim.subscribe(self._apply_corners)
        self._apply_style_tokens()
        self._sync_actions_disabled()
        self._follow("style", style, self._apply_item_style)

    # --- What the list tells the item ---------------------------------------

    def _validate_for(self, selection: Optional[ListSelection]) -> None:
        """Raise ``TypeError`` for a parameter a list with ``selection`` cannot take."""
        if selection is None:
            return
        if self._user_on_click is not None:
            raise TypeError("ListItem.on_click is not allowed in a list with a selection: a click selects the item")
        if self._actions:
            raise TypeError("ListItem.actions is not allowed in a list with a selection")
        if self.option_value is None:
            raise TypeError("ListItem.value is required in a list with a selection")
        if isinstance(selection, MultiSelection):
            try:
                hash(self.option_value)
            except TypeError:
                kind = type(self.option_value).__name__
                message = f"ListItem.value must be hashable in a list with a MultiSelection, got {kind}"
                raise TypeError(message) from None
        if selection.side is None:
            return
        if selection.side == "leading":
            taken = _given(
                leading_icon=self._leading_icon,
                leading_avatar=self._leading_avatar,
                leading_image=self._leading_image,
            )
        else:
            taken = _given(trailing_text=self._trailing_text, trailing_icon=self._trailing_icon)
        if taken:
            raise TypeError(
                f"ListItem.{taken[0]} is not allowed: the list's selection control takes the {selection.side} side"
            )

    def _adopt(self, style: ListStyle, selection: Optional[ListSelection]) -> None:
        """Take the list's style and selection, building the content they decide."""
        kind = selection._control if selection is not None else None
        side = selection.side if selection is not None else None
        structure = (style, kind, side)
        # Before the content: a control built selected shows its mark at once.
        self._selected = selection is not None and selection._contains(self.option_value)
        if structure != self._built_for:
            self._style = style
            self._control_kind = kind
            self._control_side = side
            self._apply_style_tokens()
            self._build_content()
            self._built_for = structure
            self.height_sizing = Sizing.fixed(self._item_height())
            self.mark_needs_layout()
        if selection is not None and not self._pointer_node.click_enabled:
            self.enable_click(
                on_click=self._toggle_selection, on_press=self._handle_press, on_release=self._handle_press
            )
        self._selection_role = selection._role if selection is not None else None
        self._interactive = selection is not None or self._user_on_click is not None
        self._sync_selected()

    def _sync_selected(self) -> None:
        """Show the list's selection: the container, the content colours and the control."""
        group = self._group()
        selected = group is not None and group._is_selected(self.option_value)
        self._selected = selected
        self.state.selected = selected
        control = self._control
        if isinstance(control, (Checkbox, RadioButton, Switch)) and control.value != selected:
            control.value = selected
        self._refresh()

    def _set_place(self, index: int, first: bool, last: bool, *, divider: bool, grouped: bool = False) -> None:
        """Take the item's place in the list.

        Args:
            index: The item's position among the rows the arrow keys reach.
            first: Whether the item's top corners are outer corners.
            last: Whether the item's bottom corners are outer corners.
            divider: Whether a divider runs below the item.
            grouped: Whether the item is a row of an open expandable item.
        """
        self._index = index
        place = (first, last, divider, grouped)
        if self._placed and place == (self._first, self._last, self._divider, self._grouped):
            return
        # A parent that opens or closes morphs its row. Any other place is no interaction.
        morph = self._placed and grouped != self._grouped
        self._first, self._last, self._divider, self._grouped = place
        self._placed = True
        self._refresh()
        if not morph:
            self._corner_anim.snap_to(self._corner_target())
            self._apply_corners(self._corner_anim.value)
        self._paint_outsets_changed()

    def _stops(self) -> list[FocusNode]:
        """The places the arrow keys stop at inside this item: the item, then each enabled action."""
        if self.disabled:
            return []
        stops: list[FocusNode] = []
        own = self.get_node(FocusNode)
        if self._interactive and isinstance(own, FocusNode):
            stops.append(own)
        for action in self._actions:
            node = action.get_node(FocusNode)
            if not action.disabled and isinstance(node, FocusNode):
                stops.append(node)
        return stops

    def _has_stop(self) -> bool:
        """Whether the arrow keys stop anywhere inside this item."""
        if self.disabled:
            return False
        return self._interactive or any(not action.disabled for action in self._actions)

    def _focused_stop(self) -> Optional[int]:
        """The index into :meth:`_stops` of the stop that holds the focus, ``None`` for none."""
        for position, node in enumerate(self._stops()):
            if node.state.focused:
                return position
        return None

    # --- Structure -------------------------------------------------------------

    def _text_lines(self) -> int:
        lines = 1
        if self._overline is not None:
            lines += 1
        if self._supporting_text is not None:
            lines += self._supporting_lines
        return lines

    def _leading_size(self) -> Tuple[int, int]:
        """The width and height of the leading avatar, image or video; zero for an icon or nothing."""
        style = self._style
        image = self._leading_image
        if image is not None:
            return {"image": style.image_size, "video": style.video_size, "large_video": style.large_video_size}[
                image.kind
            ]
        if self._leading_avatar is not None:
            return (style.avatar_size, style.avatar_size)
        return (0, 0)

    def _item_height(self) -> int:
        style = self._style
        steps = (style.one_line_height, style.two_line_height, style.three_line_height)
        height = steps[min(self._text_lines(), len(steps)) - 1]
        needed = self._leading_size()[1] + 2 * _MEDIA_INSET
        for step in steps:
            if step >= needed:
                return max(height, step)
        return max(height, needed)

    def _top_aligned(self) -> bool:
        return self._item_height() >= self._style.three_line_height or self._text_lines() >= 3

    def _content_height(self) -> int:
        """The height of the tallest element the item declares."""
        text = TypeScale.BODY_LARGE.line_height
        if self._overline is not None:
            text += TypeScale.LABEL_SMALL.line_height
        if self._supporting_text is not None:
            text += TypeScale.BODY_MEDIUM.line_height * self._supporting_lines
        return int(max(text, self._leading_size()[1]))

    def _apply_style_tokens(self) -> None:
        style = self._style
        self.state_layer_color = style.state_layer_color
        self._HOVER_OPACITY = float(style.hover_alpha)
        self._FOCUS_OPACITY = float(style.focus_alpha)
        self._PRESS_OPACITY = float(style.pressed_alpha)
        self._FOCUS_RING_COLOR = style.focus_indicator_color  # type: ignore[assignment]
        self._FOCUS_RING_THICKNESS = float(style.focus_indicator_thickness)
        # The indicator is drawn inside the item: the next item starts where this one ends.
        self._FOCUS_RING_OFFSET = -float(style.focus_indicator_thickness)

    def _text(self, label: LabelLike, role: str, scale: Any, *, lines: int = 1) -> Text:
        text = Text(label, type_scale=scale, max_lines=lines, overflow="ellipsis", soft_wrap=lines > 1)
        self._text_colors.append((text, role))
        return text

    def _icon(self, name: IconLike, side: str) -> Icon:
        icon = Icon(name, size=self._style.icon_size)
        self._icon_widgets.append((icon, side))
        return icon

    def _build_leading(self) -> Optional[Widget]:
        style = self._style
        if self._leading_icon is not None:
            return self._icon(self._leading_icon, "leading")
        width, height = self._leading_size()
        avatar = self._leading_avatar
        if isinstance(avatar, ListAvatar):
            return self._picture(avatar.image, width, height, width / 2.0)
        if avatar is not None:
            initials = Text(
                avatar,
                type_scale=TypeScale.TITLE_MEDIUM,
                style=TextStyle(color=style.avatar_label_color),
                max_lines=1,
            )
            return Box(
                child=initials,
                width=width,
                height=height,
                background_color=style.avatar_color,
                corner_radius=width / 2.0,
            )
        if self._leading_image is not None:
            return self._picture(self._leading_image.source, width, height, style.media_corner_radius)
        return None

    @staticmethod
    def _picture(
        source: ImageSource | ReadOnlyStateProtocol[ImageSource], width: int, height: int, radius: float
    ) -> Widget:
        box = Box(
            child=Image(source, fit="cover", width=width, height=height),
            width=width,
            height=height,
            corner_radius=radius,
        )
        box.clip_content = True
        return box

    def _build_control(self) -> Optional[Widget]:
        kind = self._control_kind
        if kind is None:
            self._control = None
            return None
        control: Widget
        if kind == "radio":
            control = _ItemRadio(disabled=self.disabled)
            control.value = self._selected
        elif kind == "switch":
            control = Switch(self._selected, disabled=self.disabled)
        else:
            control = Checkbox(self._selected, disabled=self.disabled)
        self._control = control
        # The item is the control: it takes the click, the focus and the screen-reader entry.
        return control.modifier(passthrough_pointer() | block_focus_traversal())

    def _build_texts(self) -> Widget:
        texts: list[Widget] = []
        if self._overline is not None:
            texts.append(self._text(self._overline, "overline", TypeScale.LABEL_SMALL))
        texts.append(self._text(self.label, "label", TypeScale.BODY_LARGE))
        if self._supporting_text is not None:
            lines = self._supporting_lines
            texts.append(self._text(self._supporting_text, "supporting", TypeScale.BODY_MEDIUM, lines=lines))
        return Column(texts, width=Sizing.weight())

    def _build_row(self) -> Tuple[list[Widget], int, int]:
        """The elements from the leading one to the control, and the space before and after them."""
        style = self._style
        between = style.between_space
        control = self._build_control()
        # A control's box is wider than its mark: the space beside it shrinks by the blank band.
        inset = _CONTROL_INSET.get(self._control_kind or "", 0)
        leading_pad = style.leading_space
        trailing_pad = style.trailing_space
        row: list[Widget] = []
        if self._control_side == "leading" and control is not None:
            leading_pad = max(0, leading_pad - inset)
            row += [control, Spacer(width=max(0, between - inset))]
        else:
            leading = self._build_leading()
            if leading is not None:
                row += [leading, Spacer(width=between)]
        row.append(self._build_texts())
        if self._trailing_text is not None:
            row += [Spacer(width=between), self._text(self._trailing_text, "trailing", TypeScale.LABEL_SMALL)]
        if self._trailing_icon is not None:
            row += [Spacer(width=between), self._icon(self._trailing_icon, "trailing")]
        if self._control_side == "trailing" and control is not None:
            trailing_pad = max(0, trailing_pad - inset)
            row += [Spacer(width=max(0, between - inset)), control]
        if self._actions:
            # An action's glyph starts one space after the content; its box supplies the rest.
            trailing_pad = max(0, between - _ACTION_INSET)
        return row, leading_pad, trailing_pad

    def _build_content(self) -> None:
        self._text_colors = []
        self._icon_widgets = []
        row, leading_pad, trailing_pad = self._build_row()
        top = self._top_aligned()
        top_pad = 0
        if top:
            top_pad = max(0, min(self._style.top_space, (self._item_height() - self._content_height()) // 2))
        root: Widget = Container(
            child=Row(row, width=Sizing.weight(), cross_alignment="start" if top else "center"),
            width=Sizing.weight(),
            height=Sizing.weight(),
            padding=(leading_pad, top_pad, trailing_pad, 0),
            alignment=("start", "start" if top else "center"),
        )
        if self._actions:
            for action in self._actions:
                # The action's target is the item's height; its container stays centred in it.
                action.height_sizing = Sizing.weight()
                action.set_traversable(False)
            root = Row(
                [root, *self._actions],
                width=Sizing.weight(),
                height=Sizing.weight(),
                # The last glyph ends where the item's trailing space starts.
                padding=(0, 0, max(0, self._style.trailing_space - _ACTION_INSET), 0),
                cross_alignment="center",
            )
        self.clear_children()
        self.add_child(root)

    # --- Look ------------------------------------------------------------------

    def _corner_target(self) -> Corners:
        style = self._style
        live = self._interactive and not self.disabled
        if self._selected or (live and (self.state.pressed or self.should_show_focus_ring)):
            radius = style.active_corner_radius
            return (radius, radius, radius, radius)
        if live and self.state.hovered:
            radius = style.hovered_corner_radius
            return (radius, radius, radius, radius)
        top = style.outer_corner_radius if self._first else style.inner_corner_radius
        bottom = style.outer_corner_radius if self._last else style.inner_corner_radius
        return (top, top, bottom, bottom)

    def _apply_corners(self, corners: Corners) -> None:
        self.corner_radius = corners
        self.invalidate()

    def _refresh(self) -> None:
        """Push the colours and the corner target of the current state onto the item."""
        style = self._style
        disabled = self.disabled
        colors: dict[str, ColorSpec]
        container: ColorSpec
        if self._selected:
            content = style.selected_content_color
            active = self._interactive and (
                self.state.hovered or self.state.pressed or self.should_show_focus_ring
            )
            colors = {
                "overline": content,
                "label": content,
                "supporting": content,
                "trailing": content,
                "icon": style.selected_active_icon_color if active else content,
            }
            container = style.selected_container_color
        else:
            colors = {
                "overline": style.overline_color,
                "label": style.label_color,
                "supporting": style.supporting_text_color,
                "trailing": style.trailing_text_color,
                "icon": style.icon_color,
            }
            container = style.expanded_container_color if self._grouped else style.container_color
        if disabled:
            faded = with_opacity(style.disabled_color, style.disabled_opacity)
            colors = {role: faded for role in colors}
            if self._selected:
                container = faded

        self.bgcolor = container
        for text, role in self._text_colors:
            text._style = TextStyle(color=colors[role])
            text.invalidate()
        own = self._item_style
        for icon, side in self._icon_widgets:
            color = colors["icon"]
            if own is not None and not disabled:
                mine = own.leading_icon_color if side == "leading" else own.trailing_icon_color
                if mine is not None:
                    color = mine
            icon._style = IconStyle(color=color)
            icon.invalidate()
        corners = self._corner_target()
        if corners != self._corner_anim.target:
            self._corner_anim.target = corners
        self.invalidate()

    def _apply_item_style(self, style: Optional[ListItemStyle]) -> None:
        # Colours only: the item repaints, its content and its size stay.
        self._item_style = style
        self._refresh()

    def _get_active_state_layer_opacity(self) -> float:
        """Layer the focus too: the arrow keys move between the items, and the layer shows where."""
        if not self._interactive:
            return 0.0
        opacity = super()._get_active_state_layer_opacity()
        if opacity <= 0.0 and self.should_show_focus_ring:
            return self._FOCUS_OPACITY
        return opacity

    def _divider_height(self) -> int:
        """The height of the divider below this item, zero for none."""
        if not self._divider or self._style.dividers == "none":
            return 0
        return int(self._style.divider_height)

    def paint_outsets(self) -> Tuple[int, int, int, int]:
        # The divider lies below the item.
        left, top, right, bottom = super().paint_outsets()
        return (left, top, right, max(bottom, self._divider_height()))

    @replay_safe
    def paint(self, canvas: Any, x: int, y: int, width: int, height: int) -> None:
        super().paint(canvas, x, y, width, height)
        # The divider goes in the gap below: every lazy item keeps the one height.
        if self._divider:
            _paint_divider(self, canvas, self._style, x, y, width, height)

    # --- Behaviour -------------------------------------------------------------

    def _semantics(self) -> Optional[Semantics]:
        role = self._selection_role
        if role is not None:
            toggled = ToggleState.ON if self._selected else ToggleState.OFF
            return Semantics(role=_CONTROL_ROLES[role], toggled=toggled, disabled=self.disabled)
        if not self._interactive:
            return None
        return Semantics(role=SemanticsRole.BUTTON, disabled=self.disabled)

    def _toggle_selection(self) -> None:
        group = self._group()
        if group is not None and not self.disabled:
            group._toggle(self.option_value)

    def _handle_hover(self, _hovered: bool) -> None:
        self._refresh()

    def _handle_press(self, _event: "PointerEvent") -> None:
        self._refresh()

    def _on_focused(self, focused: bool, source: FocusSource) -> None:
        self._refresh()

    def _sync_actions_disabled(self) -> None:
        """Disable the actions with the item, and give each its own state back with it."""
        own = self._actions_own_disabled
        if self.disabled and own is None:
            self._actions_own_disabled = tuple(action.disabled for action in self._actions)
            for action in self._actions:
                action.disabled = True
        elif not self.disabled and own is not None:
            self._actions_own_disabled = None
            for action, was_disabled in zip(self._actions, own):
                action.disabled = was_disabled

    def _apply_disabled(self, value: bool) -> None:
        super()._apply_disabled(value)
        control = self._control
        if isinstance(control, (Checkbox, RadioButton, Switch)):
            control.disabled = bool(value)
        self._sync_actions_disabled()
        self._refresh()
        group = self._group()
        if group is not None:
            # No layout follows a change of ``disabled``, and the list's Tab stop rests on it.
            group._sync_tab_stop()

    def on_mount(self) -> None:
        super().on_mount()
        group = self.find_ancestor(ListGroup)
        if group is None:
            if self.find_ancestor(ExpandableListItem) is not None:
                # The expandable item above reports the missing list once, for its rows too.
                return
            raise TypeError("ListItem must be placed in a ListGroup; a single row is ListGroup([item])")
        self._group = back_reference(group)
        self._adopt(group._applied_style, group._selection)

    def on_unmount(self) -> None:
        group = self._group()
        if group is not None and self._focused_stop() is not None:
            group._keep_focus(self)
        self._group = back_reference(None)
        self._placed = False
        # An item that left mid-morph comes back in its settled shape.
        self._corner_anim.snap_to(self._corner_target())
        super().on_unmount()


class _ExpandHeader(ListItem):
    """The row of an expandable item: a click opens and closes it, and its chevron shows which."""

    def __init__(self, owner: "ExpandableListItem", label: LabelLike, **content: Any) -> None:
        self._owner = back_reference(owner)
        # 0 while closed, 1 while open: the chevron's turn and its background follow it.
        self._openness: Animatable[float] = Animatable(
            1.0 if owner.expanded else 0.0, motion=SPRING_STANDARD_FAST_SPATIAL
        )
        self._chevron: Optional[Icon] = None
        self._plates: Tuple[Optional[Box], Optional[Box]] = (None, None)
        # Held weakly: the owner holds this row.
        super().__init__(label, on_click=weak_method_call(owner._toggle), **content)

    def _validate_for(self, selection: Optional[ListSelection]) -> None:
        """Nothing to check: the row takes no selection."""

    def _adopt(self, style: ListStyle, selection: Optional[ListSelection]) -> None:
        # The row is never selected: it draws no control and has no value.
        super()._adopt(style, None)

    def _sync_selected(self) -> None:
        # No look-up in the list's selection: the row's missing value could be one of its values.
        self._refresh()

    def _build_row(self) -> Tuple[list[Widget], int, int]:
        row, leading_pad, trailing_pad = super()._build_row()
        style = self._style
        width, height = style.expand_icon_container_size
        height = min(height, self._item_height())
        self._chevron = Icon("keyboard_arrow_down", size=style.icon_size)
        closed = Box(width=width, height=height, corner_radius=width / 2.0)
        opened = Box(width=width, height=height, corner_radius=width / 2.0)
        self._plates = (closed, opened)
        chevron = Stack(
            [
                closed,
                opened.modifier(opacity(self._openness)),
                self._chevron.modifier(rotate(self._openness.map(lambda turn: 180.0 * turn))),
            ],
            width=width,
            height=height,
            alignment="center",
        )
        row += [Spacer(width=style.between_space), chevron]
        return row, leading_pad, trailing_pad

    def _refresh(self) -> None:
        super()._refresh()
        style = self._style
        chevron = self._chevron
        if chevron is not None:
            color = style.expand_icon_color
            if self.disabled:
                color = with_opacity(style.disabled_color, style.disabled_opacity)
            chevron._style = IconStyle(color=color)
            chevron.invalidate()
        closed, opened = self._plates
        if closed is not None and opened is not None:
            closed.bgcolor = style.expand_icon_container_color
            opened.bgcolor = style.expanded_icon_container_color

    def _show(self, expanded: bool) -> None:
        """Turn the chevron to the open or the closed state."""
        target = 1.0 if expanded else 0.0
        if self._placed:
            self._openness.target = target
        else:
            self._openness.snap_to(target)
        self.invalidate()

    def _semantics(self) -> Optional[Semantics]:
        owner = self._owner()
        return Semantics(
            role=SemanticsRole.BUTTON,
            expanded=owner.expanded if owner is not None else False,
            disabled=self.disabled,
        )

    def on_unmount(self) -> None:
        owner = self._owner()
        # A row that left mid-turn comes back settled.
        self._openness.snap_to(1.0 if owner is not None and owner.expanded else 0.0)
        super().on_unmount()


class ExpandableListItem(Container):
    """A row of a ``ListGroup`` that opens and closes to show the items it holds.

    A click on the row, Space or Enter opens it; the same closes it. The items
    appear below the row. The arrow keys skip the items of a closed row. When
    the row closes while one of its items holds the focus, the focus moves to
    the row. In a list with a selection the items are selected, the row never.

    ``ListGroup.lazy`` does not take it.
    """

    def __init__(
        self,
        label: LabelLike,
        items: Sequence[ListItem],
        *,
        overline: LabelLike | None = None,
        supporting_text: LabelLike | None = None,
        supporting_lines: Literal[1, 2] = 1,
        leading_icon: IconLike | None = None,
        leading_avatar: LabelLike | ListAvatar | None = None,
        leading_image: ListImage | None = None,
        expanded: bool | StateProtocol[bool] = False,
        on_expanded_change: Callable[[bool], None] | None = None,
        disabled: bool | ReadOnlyStateProtocol[bool] = False,
        style: ListItemStyle | ReadOnlyStateProtocol[Optional[ListItemStyle]] | None = None,
        key: str | None = None,
    ) -> None:
        """Initialize ExpandableListItem.

        Args:
            label: The row's main text, one line.
            items: The items the row shows while open, top to bottom.
            overline: A short line above the label.
            supporting_text: Text below the label.
            supporting_lines: The lines ``supporting_text`` may take: 1 or 2.
            leading_icon: An icon before the texts.
            leading_avatar: An avatar before the texts: initials, or a
                ``ListAvatar`` for a picture.
            leading_image: A picture or video thumbnail before the texts.
            expanded: Whether the row is open, or a State of it. A click
                writes a writable State. A read-only State is never written;
                the row shows what it holds.
            on_expanded_change: Called with the new state when the user opens
                or closes the row.
            disabled: Whether the row ignores interaction, or a State of it.
                A disabled row stays as it is, open or closed.
            style: Colours of the row over the list's, or a State of them.
                ``None`` takes the list's colours. The chevron keeps
                ``ListStyle.expand_icon_color``; the items take their own.
            key: Stable widget identity for dev-bridge targeting and hot reload.

        Raises:
            TypeError: More than one of ``leading_icon``, ``leading_avatar``
                and ``leading_image`` is given, or an entry of ``items`` is no
                ``ListItem``.
            ValueError: ``supporting_lines`` is neither 1 nor 2.
        """
        leading = _given(leading_icon=leading_icon, leading_avatar=leading_avatar, leading_image=leading_image)
        if len(leading) > 1:
            raise TypeError(f"ExpandableListItem takes one leading element, got {' and '.join(leading)}")
        if supporting_lines not in (1, 2):
            raise ValueError(f"ExpandableListItem.supporting_lines must be 1 or 2, got {supporting_lines!r}")
        self._items: Tuple[ListItem, ...] = tuple(items)
        for item in self._items:
            if not isinstance(item, ListItem) or isinstance(item, _ExpandHeader):
                raise TypeError(f"ExpandableListItem.items takes ListItem, got {type(item).__name__}")

        # The caller's State, or one of the row's own for a plain bool.
        self._expanded: StateBase[bool] = expanded if isinstance(expanded, StateBase) else State(bool(expanded))
        self._on_expanded_change = on_expanded_change
        self._style: ListStyle = ListStyle.default()
        self._divider = False
        self._header = _ExpandHeader(
            self,
            label,
            overline=overline,
            supporting_text=supporting_text,
            supporting_lines=supporting_lines,
            leading_icon=leading_icon,
            leading_avatar=leading_avatar,
            leading_image=leading_image,
            disabled=disabled,
            style=style,
        )
        gap = ListStyle.default().expanded_gap
        self._rows = Column(list(self._items), width=Sizing.weight(), gap=gap)
        # The gap above the items opens and closes with them.
        self._body = Container(self._rows, width=Sizing.weight(), padding=(0, gap, 0, 0))
        collapsible = Collapsible(
            self._body,
            opened=self._expanded,
            axis="vertical",
            motion=SPRING_STANDARD_FAST_SPATIAL,
        )
        collapsible.width_sizing = Sizing.weight()
        super().__init__(
            child=Column([self._header, collapsible], width=Sizing.weight()),
            width=Sizing.weight(),
            key=key,
        )
        self._observe(self._expanded, self._on_expanded_changed)

    @property
    def expanded(self) -> bool:
        """Whether the row is open.

        Assigning opens or closes it without calling ``on_expanded_change``.
        """
        return bool(self._expanded.value)

    @expanded.setter
    def expanded(self, value: bool) -> None:
        if not isinstance(self._expanded, MutableStateBase):
            raise TypeError("ExpandableListItem was given a read-only State; change its source instead")
        self._expanded.value = bool(value)

    def _toggle(self) -> None:
        """Open or close on the user's click: write a writable State and call ``on_expanded_change``."""
        value = not self.expanded
        if isinstance(self._expanded, MutableStateBase):
            self.expanded = value
        if self._on_expanded_change is not None:
            invoke_event_handler(
                self._on_expanded_change,
                value,
                error_key="expandable_list_item_on_expanded_change",
                error_msg="ExpandableListItem on_expanded_change raised",
                owner_name=type(self).__name__,
            )

    def _on_expanded_changed(self, expanded: bool) -> None:
        self._header._show(bool(expanded))
        if not expanded:
            self._take_focus_from_items()
        column = self.find_ancestor(_ListColumn)
        if column is not None and not column.is_lazy:
            # The rows the arrow keys reach change with the open state: a key in this frame meets the new ones.
            column._place_rows()
            column.mark_needs_layout()

    def _take_focus_from_items(self) -> None:
        """Move the focus an item holds to the row, or to the list when the row takes none."""
        for item in self._items:
            if item._focused_stop() is None:
                continue
            node = self._header.get_node(FocusNode)
            group = self.find_ancestor(ListGroup)
            if not self._header.disabled and isinstance(node, FocusNode):
                # The focus stays the kind it was: a ring where the item showed one.
                node.request_focus(FocusSource.KEYBOARD if item.should_show_focus_ring else FocusSource.POINTER)
            elif group is not None:
                group._keep_focus(self._header)
            return

    def _adopt_style(self, style: ListStyle) -> None:
        """Take the list's style for the space around the items and for the divider."""
        self._style = style
        gap = style.expanded_gap
        if self._rows.gap != gap:
            self._rows.gap = gap
            self._body.padding = (0, gap, 0, 0)
        self._paint_outsets_changed()

    def _set_divider(self, divider: bool) -> None:
        """Take whether a divider runs below the item, under its last row."""
        if divider != self._divider:
            self._divider = divider
            self._paint_outsets_changed()
            self.invalidate()

    def paint_outsets(self) -> Tuple[int, int, int, int]:
        left, top, right, bottom = super().paint_outsets()
        divider = self._divider and self._style.dividers != "none"
        return (left, top, right, max(bottom, int(self._style.divider_height) if divider else 0))

    @replay_safe
    def paint(self, canvas: Any, x: int, y: int, width: int, height: int) -> None:
        super().paint(canvas, x, y, width, height)
        # Drawn here, not by the last item: the items are clipped while they open and close.
        if self._divider:
            _paint_divider(self, canvas, self._style, x, y, width, height)

    def _shown(self) -> list[ListItem]:
        """The rows on screen: the row itself, then its items while open."""
        return [self._header, *(self._items if self.expanded else ())]

    def _every_item(self) -> list[ListItem]:
        return [self._header, *self._items]

    def on_mount(self) -> None:
        super().on_mount()
        group = self.find_ancestor(ListGroup)
        if group is None:
            raise TypeError("ExpandableListItem must be placed in a ListGroup")
        self._adopt_style(group._applied_style)


ListEntry = Union[ListItem, ExpandableListItem]


def _checked_item(item: object, selection: Optional[ListSelection]) -> ListEntry:
    if isinstance(item, ExpandableListItem):
        for child in item._items:
            child._validate_for(selection)
        return item
    if not isinstance(item, ListItem):
        raise TypeError(f"ListGroup takes ListItem or ExpandableListItem, got {type(item).__name__}")
    item._validate_for(selection)
    return item


def _checked_builder(builder: BuilderFn, selection: Optional[ListSelection], *, lazy: bool = False) -> BuilderFn:
    """Wrap ``builder`` so that each item it returns is checked against ``selection``."""

    def build(item: Any, index: int) -> Widget:
        built = builder(item, index)
        if lazy and isinstance(built, ExpandableListItem):
            # A lazy list gives every item one height, and an opening row changes its own.
            raise TypeError("ListGroup.lazy does not take ExpandableListItem: use ListGroup.builder")
        return _checked_item(built, selection)

    return build


class _ListColumn(Column):
    """The Column of a list: it tells each item its index and its place at the list's ends."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._by_index: dict[int, ListItem] = {}

    @property
    def is_lazy(self) -> bool:
        return self.lazy_items is not None

    @staticmethod
    def _slots(children: Sequence[Widget]) -> list[Tuple[Widget, ListEntry]]:
        """Each child that holds an entry, with the entry: the child itself, or what a builder's fragment built."""
        slots: list[Tuple[Widget, ListEntry]] = []
        for child in children:
            entry = child.built_child if isinstance(child, ComposableWidget) else child
            if isinstance(entry, (ListItem, ExpandableListItem)):
                slots.append((child, entry))
        return slots

    def _entries(self) -> list[ListEntry]:
        return [entry for _slot, entry in self._slots(expand_layout_children(self.children_snapshot()))]

    def list_items(self) -> list[ListItem]:
        """The rows that have a widget, in order: each item, and the items of an open expandable item."""
        rows: list[ListItem] = []
        for entry in self._entries():
            rows += entry._shown() if isinstance(entry, ExpandableListItem) else [entry]
        return rows

    def every_item(self) -> list[ListItem]:
        """Every item that has a widget, the items of a closed expandable item included."""
        items: list[ListItem] = []
        for entry in self._entries():
            items += entry._every_item() if isinstance(entry, ExpandableListItem) else [entry]
        return items

    def expandable_items(self) -> list[ExpandableListItem]:
        return [entry for entry in self._entries() if isinstance(entry, ExpandableListItem)]

    def item_count(self) -> int:
        """The number of items, built or not."""
        if self.lazy_items is not None:
            return self.lazy_items.count()
        return len(self.list_items())

    def item_at(self, index: int) -> Optional[ListItem]:
        """The widget of the item at ``index`` in the last layout; ``None`` when it has none."""
        item = self._by_index.get(index)
        if item is None or item._group() is None:
            return None
        return item

    def first_index_in_view(self) -> int:
        """The first item the viewport shows; the first item of a list that builds them all."""
        if self.lazy_items is None:
            return 0
        return self.lazy_items.visible_range()[0]

    def _pitch(self) -> int:
        extent = self.lazy_items.known_extent() if self.lazy_items is not None else None
        return (extent or 0) + self.gap

    def reveal_slot(self, index: int) -> bool:
        """Scroll the slot of the lazy item at ``index`` on screen.

        Returns:
            Whether a scroll viewport stands around the list. Without one the
            item is never built.
        """
        origin = self.global_visual_rect
        if self.lazy_items is None or origin is None or self.find_ancestor(ScrollViewport) is None:
            return False
        pitch = self._pitch()
        x, y, width, _height = origin
        reveal_rect(self, (x, y + self.padding[1] + index * pitch, width, pitch - self.gap))
        return True

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)
        if self.lazy_items is None:
            self._place_rows()
        else:
            self._place_lazy_items()
        group = self.find_ancestor(ListGroup)
        if group is not None:
            group._after_layout()

    def _place_lazy_items(self) -> None:
        # Every lazy item takes one pitch, so its position says its index.
        pitch = self._pitch()
        top = self.padding[1]
        last = self.item_count() - 1
        places: dict[int, ListItem] = {}
        for slot, entry in self._slots(expand_layout_children(self.children_snapshot())):
            rect = slot.layout_rect
            if isinstance(entry, ListItem) and rect is not None and pitch > 0:
                index = round((rect[1] - top) / pitch)
                entry._set_place(index, index == 0, index == last, divider=index != last)
                places[index] = entry
        self._by_index = places

    def _place_rows(self) -> None:
        """Tell each row its index and its outer corners, and each entry its divider.

        An open expandable item and its items stand as a list of their own:
        outer corners at its two ends, no divider inside it.
        """
        entries = self._entries()
        count = sum(len(entry._shown()) if isinstance(entry, ExpandableListItem) else 1 for entry in entries)
        places: dict[int, ListItem] = {}
        for position, entry in enumerate(entries):
            divider = position != len(entries) - 1
            if isinstance(entry, ListItem):
                index = len(places)
                entry._set_place(index, index == 0, index == count - 1, divider=divider)
                places[index] = entry
                continue
            opened = entry.expanded
            rows = entry._shown()
            entry._set_divider(divider)
            for at, row in enumerate(rows):
                index = len(places)
                row._set_place(
                    index,
                    index == 0 or (opened and at == 0),
                    index == count - 1 or (opened and at == len(rows) - 1),
                    divider=False,
                    grouped=opened,
                )
                places[index] = row
        self._by_index = places


class _ListTraversalPolicy(FocusTraversalPolicy):
    """Traversal over the items of a list by index, built or not.

    Tab enters at the selected item, else at the first item in view.
    """

    def __init__(self, group: "ListGroup") -> None:
        self._group = back_reference(group)

    def members(self) -> Sequence[int]:
        group = self._group()
        return range(group._column.item_count() if group is not None else 0)

    def member_focus_nodes(self) -> list[FocusNode]:
        """The stops of the items that have a widget, in order."""
        group = self._group()
        if group is None:
            return []
        return [node for item in group._column.list_items() for node in item._stops()]

    def current_index(self) -> int:
        group = self._group()
        current = group._current() if group is not None else None
        return current[0] if current is not None else -1

    def set_current(self, index: int) -> None:
        group = self._group()
        if group is not None:
            group._seek(index, 1, group._column.item_count())

    def entry_index(self, backwards: bool) -> int:
        group = self._group()
        return group._entry_index() if group is not None else -1


class ListGroup(InteractionHostMixin, Container):
    """A Material Design 3 expressive list: a column of ``ListItem`` and ``ExpandableListItem``.

    The list is one Tab stop. Tab enters at the selected item, else at the
    first item that takes input. The arrow keys move between the items and
    wrap at the ends; inside an item with ``actions`` they step through the
    item and each action. Items that take no input are skipped. Space and
    Enter click the focused item.

    A list with a selection publishes it as ``value``.

    From a data collection, or a State of one: :meth:`builder`. The items in
    view only, for a long list inside a ``VerticalScrollable``: :meth:`lazy`.
    """

    @classmethod
    def editable_parameters(cls) -> dict[str, type]:
        """``style`` is picked from :class:`ListStyle`'s presets."""
        return {"style": ListStyle}

    def __init__(
        self,
        items: Sequence[ListItem | ExpandableListItem],
        *,
        selection: SingleSelection[Any] | MultiSelection[Any] | None = None,
        width: SizingLike = "wt",
        height: SizingLike = None,
        padding: PaddingLike = 0,
        style: ListStyle | ReadOnlyStateProtocol[Optional[ListStyle]] | None = None,
        key: Optional[str] = None,
    ) -> None:
        """Initialize ListGroup.

        Args:
            items: The items, top to bottom.
            selection: What the list selects: a ``SingleSelection`` or a
                ``MultiSelection``. A click on an item selects it, and each
                item draws the selection's control, if it has one. ``None``
                for a list of action and non-interactive items.
            width: List width.
            height: List height.
            padding: Insets from the allocated rect to the items.
            style: Style of the list and its items, or a State of it. Uses
                the theme's list style when omitted or ``None``.
            key: Stable widget identity for dev-bridge targeting and hot reload.

        Raises:
            TypeError: An entry is neither a ``ListItem`` nor an
                ``ExpandableListItem``, or an item gives a parameter a list
                with ``selection`` cannot take.
        """
        checked = [_checked_item(item, selection) for item in items]
        self._selection: Optional[ListSelection] = selection
        initial: Optional[ListStyle] = style if style is None or isinstance(style, ListStyle) else style.value
        self._user_style: Optional[ListStyle] = initial
        self._applied_style: ListStyle = initial or ListStyle.default()
        # The item the arrow keys continue from while no item holds the focus.
        self._cursor: Optional[int] = None
        # Whether the item at the cursor was removed: the row after it then stands at the cursor's index.
        self._cursor_removed = False
        # An item to focus once the layout has built it: its index, the direction, the items left to try.
        self._pending: Optional[Tuple[int, int, int]] = None
        self._column = _ListColumn(checked, width=Sizing.weight(), gap=self._applied_style.item_gap())
        super().__init__(child=self._column, width=width, height=height, padding=padding, key=key)

        self._focus_node = FocusNode(on_key=self.on_key_event)
        self.add_node(self._focus_node)
        self._focus_scope = FocusScope(_ListTraversalPolicy(self), tab_roves=False)
        self.add_node(self._focus_scope)
        attach_semantics(self, SemanticsNode(self._semantics))
        if selection is not None:
            self._observe(selection._source, self._on_selection_changed)
        self._follow("style", style, self._apply_user_style)

    @classmethod
    def builder(
        cls,
        items: ItemsLike,
        builder: BuilderFn,
        *,
        key_fn: Optional[KeyFn] = None,
        selection: SingleSelection[Any] | MultiSelection[Any] | None = None,
        width: SizingLike = "wt",
        height: SizingLike = None,
        padding: PaddingLike = 0,
        style: ListStyle | ReadOnlyStateProtocol[Optional[ListStyle]] | None = None,
        key: Optional[str] = None,
    ) -> "ListGroup":
        """Create a list whose items are built from *items*.

        Args:
            items: Source data: a collection, or a State of one -- the
                items then follow its changes.
            builder: Called as ``builder(item, index)`` for each item; returns
                the item's ``ListItem`` or ``ExpandableListItem``.
            key_fn: Called as ``key_fn(item, index)``; the result identifies
                the item across changes of *items*, so an item that moves keeps
                its widget. By index when omitted.
            selection: What the list selects: a ``SingleSelection`` or a
                ``MultiSelection``.
            width: List width.
            height: List height.
            padding: Insets from the allocated rect to the items.
            style: Style of the list and its items, or a State of it. Uses
                the theme's list style when omitted or ``None``.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        group = cls((), selection=selection, width=width, height=height, padding=padding, style=style, key=key)
        group._set_column(
            _ListColumn.builder(items, _checked_builder(builder, selection), key_fn=key_fn, width=Sizing.weight())
        )
        return group

    @classmethod
    def lazy(
        cls,
        items: ItemsLike,
        builder: BuilderFn,
        *,
        key_fn: Optional[KeyFn] = None,
        selection: SingleSelection[Any] | MultiSelection[Any] | None = None,
        width: SizingLike = "wt",
        height: SizingLike = None,
        padding: PaddingLike = 0,
        style: ListStyle | ReadOnlyStateProtocol[Optional[ListStyle]] | None = None,
        key: Optional[str] = None,
    ) -> "ListGroup":
        """Create a list that holds widgets for the items in view and the ones around them.

        Every item takes the height of the first one. The arrow keys reach
        an item that has no widget yet: the list scrolls to it and focuses
        it once it is built. Tab enters at the selected item when it has a
        widget, else at the first item in view. When the focused item
        scrolls a view's length away, the list keeps the focus, and the next
        arrow key continues from that item.

        Args:
            items: Source data: a collection, or a State of one -- the
                items then follow its changes.
            builder: Called as ``builder(item, index)`` for an item entering
                the view; returns the item's ``ListItem``.
            key_fn: Called as ``key_fn(item, index)``; the result identifies
                the item across changes of *items*, so an item that moves keeps
                its widget. By index when omitted.
            selection: What the list selects: a ``SingleSelection`` or a
                ``MultiSelection``.
            width: List width.
            height: List height.
            padding: Insets from the allocated rect to the items.
            style: Style of the list and its items, or a State of it. Uses
                the theme's list style when omitted or ``None``.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        group = cls((), selection=selection, width=width, height=height, padding=padding, style=style, key=key)
        group._set_column(
            _ListColumn.lazy(
                items, _checked_builder(builder, selection, lazy=True), key_fn=key_fn, width=Sizing.weight()
            )
        )
        return group

    def _set_column(self, column: Column) -> None:
        assert isinstance(column, _ListColumn)
        column.gap = self._applied_style.item_gap()
        self._column = column
        self.add_child(column)

    # --- Value -------------------------------------------------------------------

    @property
    def value(self) -> Any:
        """What the list's selection holds: one ``value`` or ``None``, or a frozenset of them.

        Assigning writes the selection without calling its ``on_change``. A
        list without a selection has no ``value``.
        """
        if self._selection is None:
            raise AttributeError("ListGroup without a selection has no value")
        return self._selection._current()

    @value.setter
    def value(self, new_value: Any) -> None:
        if self._selection is None:
            raise AttributeError("ListGroup without a selection has no value")
        self._selection._assign(new_value)

    def _is_selected(self, value: object) -> bool:
        return self._selection is not None and self._selection._contains(value)

    def _toggle(self, value: object) -> None:
        if self._selection is not None:
            self._selection._toggle(value)

    def _on_selection_changed(self, _value: object) -> None:
        for item in self._column.every_item():
            item._sync_selected()

    def _semantics(self) -> Optional[Semantics]:
        if isinstance(self._selection, SingleSelection):
            return Semantics(role=SemanticsRole.RADIO_GROUP)
        return None

    # --- Style ---------------------------------------------------------------------

    @property
    def style(self) -> ListStyle:
        """The style in effect: the caller's, else the theme's."""
        if self._user_style is not None:
            return self._user_style
        return ListStyle.from_theme(Theme.of(self))

    def _apply_user_style(self, style: Optional[ListStyle]) -> None:
        # The next measure or layout hands the style out through _sync_style.
        self._user_style = style
        self.mark_needs_layout()

    def _sync_style(self) -> None:
        """Push the style in effect onto the column and the items when it has moved."""
        style = self.style
        if style is self._applied_style or style == self._applied_style:
            return
        self._applied_style = style
        self._column.gap = style.item_gap()
        for item in self._column.every_item():
            item._adopt(style, self._selection)
        for expandable in self._column.expandable_items():
            expandable._adopt_style(style)

    def on_mount(self) -> None:
        super().on_mount()
        # Before the items mount: they take the style resolved here.
        self._sync_style()

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        # The theme read here makes a theme change measure the list again.
        self._sync_style()
        return super().preferred_size(max_width=max_width, max_height=max_height)

    def layout(self, width: int, height: int) -> None:
        # A parent that sizes the list never measures it.
        self._sync_style()
        super().layout(width, height)

    # --- Keyboard ------------------------------------------------------------------

    def on_key_event(self, key: str, modifier_keys: int = 0) -> bool:
        """Move between the items with the arrow keys."""
        name = str(key).lower()
        if name in ("down", "right"):
            return self._move(1)
        if name in ("up", "left"):
            return self._move(-1)
        return False

    def _current(self) -> Optional[Tuple[int, Optional[int]]]:
        """Where the arrow keys continue from: an item's index and its focused stop, ``None`` for nowhere.

        The stop is ``None`` when the item holds no focus: it is being
        built, or it left with the focus.
        """
        for item in self._column.list_items():
            position = item._focused_stop()
            if position is not None:
                return (item._index, position)
        if self._cursor is not None:
            return (self._cursor, None)
        return None

    def _entry_index(self) -> int:
        """The item Tab enters at: the selected one that has a widget, else the first in view."""
        if self._selection is not None:
            for item in self._column.list_items():
                if item._selected and item._has_stop():
                    return item._index
        return self._column.first_index_in_view()

    def _move(self, step: int) -> bool:
        """Focus the next (+1) or previous (-1) stop, wrapping at the list's ends."""
        count = self._column.item_count()
        if count == 0:
            return False
        current = self._current()
        if current is None:
            return self._seek(self._entry_index(), 1, count)
        index, position = current
        item = self._column.item_at(index)
        if item is not None and position is not None:
            stops = item._stops()
            target = position + step
            if 0 <= target < len(stops):
                stops[target].request_focus(FocusSource.KEYBOARD)
                return True
        if position is None and self._cursor_removed and step > 0:
            return self._seek(index, step, count)
        return self._seek(index + step, step, count)

    def _seek(self, index: int, step: int, budget: int) -> bool:
        """Focus the first stop at or after ``index`` in the direction of ``step``.

        An item that has no widget yet is scrolled to, and focused by the
        layout that builds it. ``budget`` is the number of items left to
        try, so a list without a stop ends the search.
        """
        count = self._column.item_count()
        while count > 0 and budget > 0:
            index %= count
            item = self._column.item_at(index)
            if item is None and self._column.reveal_slot(index):
                self._cursor = index
                self._cursor_removed = False
                self._pending = (index, step, budget)
                return True
            stops = item._stops() if item is not None else []
            if stops:
                self._cursor = None
                self._pending = None
                (stops[0] if step > 0 else stops[-1]).request_focus(FocusSource.KEYBOARD)
                return True
            index += step
            budget -= 1
        self._pending = None
        return False

    def _holds_focus(self) -> bool:
        if self._focus_node.state.focused:
            return True
        return any(item._focused_stop() is not None for item in self._column.list_items())

    def _keep_focus(self, item: ListItem) -> None:
        """Take the focus from ``item``, which is leaving, and remember where it was."""
        if not self._mounted or self._unmounting:
            return
        if self._pending is None:
            self._cursor = item._index
            # A lazy item leaves by scrolling away; any other list loses an item only when it is removed.
            self._cursor_removed = not self._column.is_lazy
        # As a pointer focus: a keyboard focus would scroll the list back to its start.
        self._focus_node.request_focus(FocusSource.POINTER)

    def _sync_tab_stop(self) -> None:
        """Make the list a Tab stop while an item that has a widget takes input."""
        # Without such an item Tab would scroll a lazy list in search of one.
        self._focus_node.traversable = any(item._has_stop() for item in self._column.list_items())

    def _after_layout(self) -> None:
        """Finish what waited for the layout: the Tab stop, and the focus of an item just built."""
        self._sync_tab_stop()
        pending = self._pending
        if pending is None:
            return
        if not self._holds_focus():
            self._pending = None
            self._cursor = None
            return
        index, step, budget = pending
        if self._column.item_at(index) is not None:
            self._pending = None
            self._seek(index, step, budget)


__all__ = [
    "ExpandableListItem",
    "ListAvatar",
    "ListGroup",
    "ListImage",
    "ListItem",
    "MultiSelection",
    "SingleSelection",
]
