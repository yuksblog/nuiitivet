from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from nuiitivet.layout.alignment import AlignmentLike, alignment_to_point, normalize_alignment
from nuiitivet.layout.measure import preferred_size as measure_preferred_size
from nuiitivet.rendering.sizing import SizingLike
from nuiitivet.widgeting.hit_participation import HitParticipationBox
from nuiitivet.widgeting.modifier import ModifierElement
from nuiitivet.widgeting.shown import takes_input
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgeting.widget_kernel import WidgetKernel
from nuiitivet.widgeting.paint_replay import replay_safe
from nuiitivet.widgeting.unlaid_child import warn_child_without_rect
from nuiitivet.widgets.interaction import InteractionHostMixin


class StickBox(Widget):
    """A wrapper that overlays a sticker widget onto a base widget."""

    def __init__(
        self,
        child: Widget,
        sticker: Widget,
        *,
        target_anchor: AlignmentLike = "top-right",
        content_anchor: AlignmentLike = "center",
        offset: tuple[float, float] = (0.0, 0.0),
        width: SizingLike = None,
        height: SizingLike = None,
    ) -> None:
        super().__init__(width=width, height=height, max_children=2, overflow_policy="replace_last")
        self._target_anchor = normalize_alignment(target_anchor, default=("end", "start"))
        self._content_anchor = normalize_alignment(content_anchor, default=("center", "center"))
        self._offset = (float(offset[0]), float(offset[1]))
        self._main_child = child
        self._sticker_child = sticker

        self.add_child(child)
        self.add_child(sticker)

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        return measure_preferred_size(self._main_child, max_width=max_width, max_height=max_height)

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)

        self._main_child.layout(width, height)
        self._main_child.set_layout_rect(0, 0, width, height)

        sticker_w, sticker_h = measure_preferred_size(self._sticker_child)
        self._sticker_child.layout(sticker_w, sticker_h)

        tx, ty = alignment_to_point(self._target_anchor, width, height)
        ax, ay = alignment_to_point(self._content_anchor, sticker_w, sticker_h)
        dx, dy = self._offset

        px = int(round(tx - ax + dx))
        py = int(round(ty - ay + dy))
        self._sticker_child.set_layout_rect(px, py, sticker_w, sticker_h)

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        self.set_last_rect(x, y, width, height)

        main_rect = self._main_child.layout_rect
        sticker_rect = self._sticker_child.layout_rect
        if main_rect is None or sticker_rect is None:
            if __debug__:
                warn_child_without_rect(self._main_child if main_rect is None else self._sticker_child)
            return

        mx, my, mw, mh = main_rect
        sx, sy, sw, sh = sticker_rect

        self._main_child.paint(canvas, x + mx, y + my, mw, mh)
        self._sticker_child.paint(canvas, x + sx, y + sy, sw, sh)

    def hit_test(self, x: int, y: int):
        """Hit-test the sticker where it is painted, then the base.

        A sticker that takes no input leaves the point to the base: a count on
        an icon button is part of what the user presses.
        """
        if self._layout_pending and self._laid_out_size is None:
            return None
        sticker_hit = self._hit_test_child(self._sticker_child, x, y)
        if sticker_hit is not None and self._takes_input(sticker_hit):
            return sticker_hit
        main_hit = self._hit_test_child(self._main_child, x, y)
        return self._resolve_hit(x, y, child_hit=sticker_hit if main_hit is None else main_hit)

    def _takes_input(self, hit: WidgetKernel) -> bool:
        """Whether the sticker answers a press, a drag or a scroll at ``hit``, or stops it there.

        A sticker with only a tooltip or a hover handler takes none.
        """
        current: Optional[WidgetKernel] = hit
        while current is not None and current is not self:
            if self._acts_on_pointer(current):
                return True
            current = current._parent
        return False

    @staticmethod
    def _acts_on_pointer(widget: WidgetKernel) -> bool:
        if isinstance(widget, HitParticipationBox):
            return widget.stops_pointer
        if isinstance(widget, Widget) and isinstance(widget, InteractionHostMixin):
            if not takes_input(widget):
                return False
            cls = type(widget)
            delivers_to_nodes = cls.on_pointer_event is InteractionHostMixin.on_pointer_event
            if delivers_to_nodes and cls.on_scroll_event is Widget.on_scroll_event:
                return any(node.acts_on_pointer for node in widget._nodes)
        return widget._hit_is_interactive()


@dataclass(slots=True)
class StickModifier(ModifierElement):
    """Attach a sticker widget onto the modified widget."""

    badge: Widget
    target_anchor: AlignmentLike = "top-right"
    content_anchor: AlignmentLike = "center"
    offset: tuple[float, float] = (0.0, 0.0)

    def apply(self, widget: Widget) -> Widget:
        return StickBox(
            widget,
            self.badge,
            target_anchor=self.target_anchor,
            content_anchor=self.content_anchor,
            offset=self.offset,
            width=widget.width_sizing,
            height=widget.height_sizing,
        )


def stick(
    badge: Widget,
    *,
    target_anchor: AlignmentLike = "top-right",
    content_anchor: AlignmentLike = "center",
    offset: tuple[float, float] = (0.0, 0.0),
) -> StickModifier:
    """Return a modifier that overlays a badge widget on top of a target widget.

    A badge that takes clicks, as one with ``clickable``, is clicked before the
    target; a disabled one still keeps the click from the target. A badge that
    only displays, with a tooltip or without, leaves the click and the hover to
    the target. The part of a badge outside the target's rectangle takes no
    click.

    Args:
        badge: Overlay badge widget.
        target_anchor: Reference point on the target widget.
        content_anchor: Reference point on the badge widget.
        offset: Additional (dx, dy) offset in local coordinates.
    """
    return StickModifier(
        badge=badge,
        target_anchor=target_anchor,
        content_anchor=content_anchor,
        offset=offset,
    )
