"""Deck layout: display only one child at a time."""

from nuiitivet.widgeting.paint_replay import replay_safe
from nuiitivet.widgeting.shown import shown_children_changed
from nuiitivet.widgeting.unlaid_child import warn_child_without_rect
import weakref
from typing import List, Optional, Sequence, Tuple, Union

from ..widgeting.widget import Widget
from ..rendering.sizing import SizingLike
from ..observable.protocols import StateBase
from .measure import preferred_size as measure_preferred_size
from .layout_utils import expand_layout_children, layout_child_if_needed, paint_pending_child


class Deck(Widget):
    """Display only one child at a time.

    All children remain mounted (state preserved), but only the selected
    child is visible and rendered. A looping indicator and a
    ``RasterSurface`` on another page pause until it is selected.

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
        # The page last told as the one shown.
        self._told_page: "Optional[weakref.ref[Widget]]" = None

    def on_mount(self) -> None:
        """Follow the index State while this Deck is mounted; read it again at each mount."""
        super().on_mount()
        if self._index_state is None:
            return
        self.bind(self._index_state.subscribe(self._on_index_changed))
        # The index may have moved while this Deck was out of the tree.
        self._on_index_changed(self._index_state.value)

    def _on_index_changed(self, new_index: int) -> None:
        """Handle State index changes."""
        old_index = self._current_index
        self._current_index = new_index
        if old_index != self._current_index:
            self._tell_shown_page()
            self.mark_needs_layout()

    def _tell_shown_page(self) -> None:
        """Say so when the page shown is another than the one told last."""
        shown = self._shown_children()
        page = shown[0] if shown else None
        told = self._told_page() if self._told_page is not None else None
        if page is told:
            return
        self._told_page = weakref.ref(page) if page is not None else None
        shown_children_changed()

    def _clamped(self, index: int) -> int:
        """*index* moved into the range of the children that exist; ``0`` with none."""
        children = expand_layout_children(self.children_snapshot())
        return max(0, min(index, len(children) - 1))

    def _selected(self, children: Sequence[Widget]) -> Optional[Widget]:
        """The selected one of the expanded *children*; ``None`` with none."""
        return children[max(0, min(self._current_index, len(children) - 1))] if children else None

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
        old_index = self._current_index
        self._current_index = self._clamped(index)
        if old_index != self._current_index:
            self._tell_shown_page()
            self.mark_needs_layout()

    def focus_traversal_children(self) -> List[Widget]:
        """Return only the selected page, so Tab skips the pages behind it."""
        return self._shown_children()

    def _shown_children(self) -> List[Widget]:
        """The selected page.

        The index addresses the **post-expansion** list — the same list
        ``paint`` and ``hit_test`` work on — so it is resolved on every call and
        stays correct when a ``ForEach`` child changes its item count.
        """
        selected = self._selected(expand_layout_children(self.children_snapshot()))
        return [] if selected is None else [selected]

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        # Get size from currently selected child
        selected_child = self._selected(expand_layout_children(self.children_snapshot()))
        if selected_child is None:
            pad_left, pad_top, pad_right, pad_bottom = self.padding
            width = pad_left + pad_right
            height = pad_top + pad_bottom
            if max_width is not None and self.width_sizing.kind != "fixed":
                width = min(width, int(max_width))
            if max_height is not None and self.height_sizing.kind != "fixed":
                height = min(height, int(max_height))
            return (width, height)

        pad_left, pad_top, pad_right, pad_bottom = self.padding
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
        child_w, child_h = measure_preferred_size(selected_child, max_width=child_max_w, max_height=child_max_h)

        width = int(child_w) + int(pad_left) + int(pad_right)
        height = int(child_h) + int(pad_top) + int(pad_bottom)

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
        self._tell_shown_page()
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

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        """Paint only the selected child."""
        selected_child = self._selected(expand_layout_children(self.children_snapshot()))
        if selected_child is None:
            return

        rect = selected_child.layout_rect
        if rect is None:
            if __debug__:
                warn_child_without_rect(selected_child)
            self._take_paint_hints()
            return

        rel_x, rel_y, w, h = rect
        abs_x = x + rel_x
        abs_y = y + rel_y

        if selected_child._layout_pending:
            # Its last layout may reach beyond the clip this paint lies inside.
            self._take_paint_hints()
            paint_pending_child(selected_child, canvas, abs_x, abs_y, w, h)
            return
        selected_child.set_last_rect(abs_x, abs_y, w, h)
        self._pass_paint_hints(selected_child)
        selected_child.paint(canvas, abs_x, abs_y, w, h)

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
