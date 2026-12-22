"""Deck layout: display only one child at a time."""

from nuiitivet.common.back_reference import weak_method_call
from nuiitivet.widgeting.paint_replay import replay_safe
from nuiitivet.widgeting.shown import shown_children_changed
from nuiitivet.widgeting.unlaid_child import warn_child_without_rect
import weakref
from typing import List, Optional, Sequence, Tuple, Union

from ..animation.transition_definition import TransitionDefinition
from ..widgeting.widget import Widget
from ..rendering.sizing import SizingLike
from ..observable.protocols import StateBase
from .child_transition import ChildTransitions, paint_with_visuals
from .measure import preferred_size as measure_preferred_size
from .layout_utils import expand_layout_children, layout_child_if_needed, paint_pending_child


class Deck(Widget):
    """Display only one child at a time.

    All children remain mounted (state preserved), but only the selected
    child is visible and rendered. A looping indicator and a
    ``RasterSurface`` on another page pause until it is selected.

    With a ``transition``, the page left keeps showing while it leaves, and
    the Deck is as large as the larger of the two until it has left.
    Pointer input and Tab reach only the selected page from the moment the
    index changes.

    Usage:
        Deck(children=[HomeTab(), SearchTab(), ProfileTab()], index=0)

    For type-safe index, use IntEnum:
        class Section(IntEnum):
            HOME = 0
            SEARCH = 1
        Deck(children=[...], index=Section.HOME)
    """

    def __init__(
        self,
        children: Optional[Sequence[Widget]] = None,
        index: Union[int, StateBase[int]] = 0,
        *,
        transition: Optional[TransitionDefinition] = None,
        transition_out: Optional[TransitionDefinition] = None,
        width: SizingLike = None,
        height: SizingLike = None,
        padding: Union[int, Tuple[int, int], Tuple[int, int, int, int]] = 0,
        key: Optional[str] = None,
    ) -> None:
        """Initialize the Deck layout.

        Args:
            children: A list of child widgets. All are mounted, but only one is visible.
            index: The index of the child to display. Can be an integer or any
                readable State of int — a plain ``State[int]`` or a derived
                one (e.g. ``some_state.map(...)``). Defaults to 0.
            transition: The transition the selected page enters with, while
                the page left plays it in reverse. A page whose transition
                is cut short by another change goes on from where it is
                drawn: selected again, it comes back as ``transition``
                says; passed by, it leaves as ``transition_out`` says. The
                switch is immediate when omitted.
            transition_out: The transition the page left leaves with, in place
                of ``transition`` in reverse. Its progress runs from 1 to 0, so
                its pattern is written from hidden to shown, as
                ``transition``'s is. Has no effect without ``transition``.
            width: The preferred width of the container. Defaults to None.
            height: The preferred height of the container. Defaults to None.
            padding: Padding to apply around the visible child. Defaults to 0.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        super().__init__(width=width, height=height, padding=padding, key=key)

        # Add all children
        if children:
            for child in children:
                self.add_child(child)

        # Handle index (State or plain int). The subscription itself is
        # taken on mount, not here -- see on_mount.
        self._index_state: Optional[StateBase[int]] = None
        # The index asked for. Each reader clamps it, so a page that comes back is selected again.
        if isinstance(index, StateBase):
            self._index_state = index
            self._current_index = index.value
        else:
            self._current_index = self._clamped(int(index))
        # The pages last told as the ones shown.
        self._told_pages: "List[weakref.ref[Widget]]" = []
        self._transitions: Optional[ChildTransitions] = (
            ChildTransitions(
                transition,
                transition_out,
                on_step=weak_method_call(self._transition_stepped),
                on_settled=weak_method_call(self._transition_settled),
            )
            if transition is not None
            else None
        )

    def on_mount(self) -> None:
        """Follow the index State while this Deck is mounted; read it again at each mount."""
        super().on_mount()
        if self._index_state is None:
            return
        self.bind(self._index_state.subscribe(self._on_index_changed))
        # The index may have moved while this Deck was out of the tree.
        self._on_index_changed(self._index_state.value)

    def on_unmount(self) -> None:
        """End every page's transition where it was going."""
        if self._transitions is not None:
            self._transitions.land()
        super().on_unmount()

    def _on_index_changed(self, new_index: int) -> None:
        """Handle State index changes."""
        self._select(new_index)

    def _select(self, index: int) -> None:
        children = expand_layout_children(self.children_snapshot())
        old_page = self._selected(children)
        old_index = self._current_index
        self._current_index = index
        if old_index == self._current_index:
            return
        new_page = self._selected(children)
        transitions = self._transitions
        if transitions is not None and new_page is not old_page and self._mounted and not self._mounting:
            # A page that is not moving is shown at 1 or hidden at 0.
            if old_page is not None:
                transitions.hide(old_page, 1.0)
            if new_page is not None:
                transitions.show(new_page, 0.0)
        self._tell_shown_pages()
        self.mark_needs_layout()
        self.invalidate()

    def _transition_stepped(self) -> None:
        transitions = self._transitions
        if transitions is not None and transitions.displaced():
            self._paint_outsets_changed()
        self.invalidate()

    def _transition_settled(self, _page: Widget, _shown: bool) -> None:
        # A page that has left no longer counts towards the size.
        self._tell_shown_pages()
        self._paint_outsets_changed()
        self.mark_needs_layout()
        self.invalidate()

    def _tell_shown_pages(self) -> None:
        """Say so when the pages shown are others than the ones told last."""
        shown = self._shown_children()
        told = [ref() for ref in self._told_pages]
        if len(shown) == len(told) and all(a is b for a, b in zip(shown, told)):
            return
        self._told_pages = [weakref.ref(page) for page in shown]
        shown_children_changed()

    def _clamped(self, index: int) -> int:
        """*index* moved into the range of the children that exist; ``0`` with none."""
        children = expand_layout_children(self.children_snapshot())
        return max(0, min(index, len(children) - 1))

    def _selected(self, children: Sequence[Widget]) -> Optional[Widget]:
        """The selected one of the expanded *children*; ``None`` with none."""
        return children[max(0, min(self._current_index, len(children) - 1))] if children else None

    def _leaving(self, children: Sequence[Widget], selected: Optional[Widget]) -> List[Widget]:
        """The pages of the expanded *children* still leaving, in the order they started to."""
        if self._transitions is None:
            return []
        present = {id(child) for child in children}
        return [page for page in self._transitions.leaving() if id(page) in present and page is not selected]

    @property
    def current_index(self) -> int:
        """The selected child index, clamped to the children that exist.

        Resolved from the State on every read rather than served from the
        cache the subscription maintains. The subscription is mount-scoped -- it
        exists to call ``mark_needs_layout``, which only means anything in a
        tree -- so without this a Deck that had not been mounted yet, or had been
        taken out, would report a stale index to code that is entitled to ask.
        It writes nothing: a read made before the subscription runs must not
        hide the change from it.
        """
        return self._clamped(self._current_index if self._index_state is None else self._index_state.value)

    def set_index(self, index: int) -> None:
        """Set the selected child index (for non-State usage)."""
        if self._index_state is not None:
            raise ValueError("Cannot set_index when using State index")
        self._select(self._clamped(index))

    def focus_traversal_children(self) -> List[Widget]:
        """Return only the selected page, so Tab skips the pages behind it and a page leaving."""
        selected = self._selected(expand_layout_children(self.children_snapshot()))
        return [] if selected is None else [selected]

    def _shown_children(self) -> List[Widget]:
        """The selected page, and each page still leaving.

        The index addresses the **post-expansion** list — the same list
        ``paint`` and ``hit_test`` work on — so it is resolved on every call and
        stays correct when a ``ForEach`` child changes its item count.
        """
        children = expand_layout_children(self.children_snapshot())
        selected = self._selected(children)
        if selected is None:
            return []
        return self._leaving(children, selected) + [selected]

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        # The selected page's size, or the larger of it and each page still leaving.
        shown = self._shown_children()
        pad_left, pad_top, pad_right, pad_bottom = self.padding
        if not shown:
            width = pad_left + pad_right
            height = pad_top + pad_bottom
            if max_width is not None and self.width_sizing.kind != "fixed":
                width = min(width, int(max_width))
            if max_height is not None and self.height_sizing.kind != "fixed":
                height = min(height, int(max_height))
            return (width, height)

        child_max_w: Optional[int] = None
        child_max_h: Optional[int] = None
        if max_width is not None:
            child_max_w = max(0, int(max_width) - int(pad_left) - int(pad_right))
        elif self.width_sizing.kind == "fixed":
            child_max_w = max(0, int(self.width_sizing.value) - int(pad_left) - int(pad_right))
        if max_height is not None:
            child_max_h = max(0, int(max_height) - int(pad_top) - int(pad_bottom))
        elif self.height_sizing.kind == "fixed":
            child_max_h = max(0, int(self.height_sizing.value) - int(pad_top) - int(pad_bottom))
        child_w = child_h = 0
        for page in shown:
            page_w, page_h = measure_preferred_size(page, max_width=child_max_w, max_height=child_max_h)
            child_w = max(child_w, int(page_w))
            child_h = max(child_h, int(page_h))

        width = child_w + int(pad_left) + int(pad_right)
        height = child_h + int(pad_top) + int(pad_bottom)

        w_dim = self.width_sizing
        h_dim = self.height_sizing
        if w_dim.kind == "fixed":
            width = int(w_dim.value)
        elif max_width is not None:
            width = min(width, int(max_width))

        if h_dim.kind == "fixed":
            height = int(h_dim.value)
        elif max_height is not None:
            height = min(height, int(max_height))

        return (width, height)

    def layout(self, width: int, height: int) -> None:
        """Lay every page out, the selected one first, and position the selected one."""
        super().layout(width, height)
        children = expand_layout_children(self.children_snapshot())
        # The page at the index changes with the children too, such as when a ForEach drops an item.
        self._tell_shown_pages()
        if not children:
            return

        pad_left, pad_top, pad_right, pad_bottom = self.padding
        available_w = max(0, width - pad_left - pad_right)
        available_h = max(0, height - pad_top - pad_bottom)

        # Every page is laid out, so a switch shows a page that is ready. A
        # page's rect is the whole content box, whatever its sizing. The
        # selected page goes first: the hidden ones take the time left.
        selected_child = self._selected(children)
        ordered = [child for child in children if child is selected_child]
        ordered += [child for child in children if child is not selected_child]
        for child in ordered:
            layout_child_if_needed(child, available_w, available_h, sized_by_parent=True)
            # A page left pending needs its rect to be laid out by a later frame.
            child.set_layout_rect(pad_left, pad_top, available_w, available_h)

    def paint_outsets(self) -> Tuple[int, int, int, int]:
        transitions = self._transitions
        rect = self.layout_rect
        if transitions is None or rect is None:
            return super().paint_outsets()
        return transitions.outsets(rect[2], rect[3])

    def _drawn_outsets(self) -> Optional[Tuple[int, int, int, int]]:
        if self._transitions is not None and self._transitions.displaced():
            return None
        return super()._drawn_outsets()

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        """Paint each page still leaving, then the selected page over them."""
        children = expand_layout_children(self.children_snapshot())
        selected_child = self._selected(children)
        if selected_child is None:
            return
        leaving = self._leaving(children, selected_child)
        if leaving:
            # Several pages share the clip this paint lies inside.
            self._take_paint_hints()
        for page in leaving:
            self._paint_page(page, canvas, x, y)
        self._paint_page(selected_child, canvas, x, y)

    def _paint_page(self, page: Widget, canvas, x: int, y: int) -> None:
        rect = page.layout_rect
        if rect is None:
            if __debug__:
                warn_child_without_rect(page)
            self._take_paint_hints()
            return

        rel_x, rel_y, w, h = rect
        abs_x = x + rel_x
        abs_y = y + rel_y

        visuals = self._transitions.visuals(page) if self._transitions is not None else None
        if visuals is not None and canvas is not None:
            self._take_paint_hints()
            paint_with_visuals(page, visuals, canvas, abs_x, abs_y, w, h)
            return
        if page._layout_pending:
            # Its last layout may reach beyond the clip this paint lies inside.
            self._take_paint_hints()
            paint_pending_child(page, canvas, abs_x, abs_y, w, h)
            return
        page.set_last_rect(abs_x, abs_y, w, h)
        self._pass_paint_hints(page)
        page.paint(canvas, abs_x, abs_y, w, h)

    def hit_test(self, x: int, y: int):
        """Only allow hit testing on the selected child.

        The Deck itself never becomes the hit target (S = none); it defers to
        the selected child only (C descends into one child), routed through the
        shared hit-participation helper.
        """
        selected_child = self._selected(expand_layout_children(self.children_snapshot()))
        if selected_child is None:
            return None

        return self._resolve_hit(x, y, child_hit=selected_child.hit_test(x, y), self_opaque=False)
