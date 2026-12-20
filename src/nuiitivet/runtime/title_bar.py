"""Internal window drag-area widget."""

from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from nuiitivet.widgeting.widget import Widget

from nuiitivet.widgets.interaction import InteractionRegion, DraggableNode


from nuiitivet.rendering.sizing import SizingLike


class WindowDragArea(InteractionRegion):
    """A widget that allows dragging the window."""

    def __init__(
        self,
        child: "Widget",
        on_drag: Callable[[float, float], None],
        width: SizingLike = None,
        height: SizingLike = None,
    ):
        super().__init__(child, width=width, height=height)
        self._draggable = DraggableNode(on_drag_update=lambda e, dx, dy: on_drag(dx, dy))
        self.add_node(self._draggable)

    def notify_window_moved(self, dx: float, dy: float) -> None:
        """Take a move of the OS window by ``(dx, dy)`` logical pixels into the drag.

        The pointer, relative to the window, moved by ``(-dx, -dy)``; the next
        drag delta leaves that move out.
        """
        self._draggable.shift_drag_origin(-dx, -dy)
