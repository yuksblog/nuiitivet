"""The :class:`Geometry` widget: container-scoped measured size."""

from __future__ import annotations

import weakref
from typing import Optional, Tuple, Type, TypeVar

from nuiitivet.layout.measure import preferred_size as measure_preferred_size
from nuiitivet.observable import Disposable, State
from nuiitivet.rendering.padding import PaddingLike
from nuiitivet.rendering.size import Size
from nuiitivet.rendering.sizing import SizingLike
from nuiitivet.widgeting.context_lookup import (
    find_provider,
    raise_if_premature_lookup,
    raise_if_uninitialized_proxy,
)
from nuiitivet.widgeting.paint_replay import replay_safe
from nuiitivet.widgeting.unlaid_child import warn_child_without_rect
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgeting.widget_children import ChildContainerMixin
from nuiitivet.widgeting.widget_size_change import queue_size_change

GeometryT = TypeVar("GeometryT", bound="Geometry")


class Geometry(Widget):
    """Publishes this widget's own measured geometry to its subtree.

    Transparent to layout: the single child receives this widget's own size.
    Each layout pass publishes that size as a ``State[Size]``, read by
    descendants via :meth:`Geometry.proxy` in ``__init__`` or :meth:`Geometry.of`
    once mounted — bind it (mapped); a ``.value`` read at
    build time is a one-time snapshot. Map it into a value widget, or drive a
    ``Deck`` index for a structural switch::

        class Panel(ComposableWidget):
            def build(self) -> Widget:
                size = Geometry.of(self).size
                return Deck(
                    children=[_NarrowLayout(...), _WideLayout(...)],
                    index=size.map(lambda s: 1 if s.width >= 600 else 0),
                )

        Geometry(Panel())

    The nearest ancestor provider wins, so wrapping a panel makes descendants
    react to the panel, not the window; with no nearer provider, reads fall back
    to the root ``Geometry`` the app installs at the window and track the window
    size. The size is measured during layout and published between frames:
    consumers see it one frame later, never a torn mix of old and new.
    """

    def __init__(
        self,
        child: Widget,
        *,
        width: SizingLike = None,
        height: SizingLike = None,
        padding: PaddingLike = 0,
        key: Optional[str] = None,
    ) -> None:
        """Wrap *child*, publishing this widget's measured size to its subtree.

        Args:
            child: The single child laid out at this widget's own size.
            width: Sizing for this widget (``None`` shrink-wraps the child;
                ``"wt"`` / ``Sizing.weight(...)`` fills the space the parent
                offers). Use a filling size to measure the space *available* to a
                content pane, not just the child's intrinsic size.
            height: Sizing for this widget; see ``width``.
            padding: Insets from the allocated rect to the child.
            key: Stable widget identity for dev-bridge targeting and hot reload.
        """
        super().__init__(
            width=width, height=height, padding=padding, max_children=1, overflow_policy="replace_last", key=key
        )
        # A single atomic State[Size]: width and height update together so
        # consumers never read a torn (new width, old height) pair. The
        # State de-dupes equal values, so an unchanged size performs no
        # write and triggers no dependent recomposition (the oscillation guard).
        self._size: State[Size] = State(Size(0, 0))
        self.add_size_callback(self._publish_size)
        self.add_child(child)

    def _publish_size(self, size: Size) -> None:
        self._size.value = size

    def add_child(self, w: Widget) -> None:
        """Keep at most one child; bypass overrides like :class:`Container`."""
        ChildContainerMixin.add_child(self, w)

    @property
    def size(self) -> State[Size]:
        """This widget's resolved ``(width, height)``, published between frames."""
        return self._size

    @classmethod
    def of(cls: Type[GeometryT], context: Widget) -> GeometryT:
        """Return the nearest ancestor :class:`Geometry` (nearest provider wins).

        Args:
            context: A widget in the subtree from which to search upward.

        Raises:
            RuntimeError: If called before ``context`` is mounted (typically from
                ``__init__``), or if no ``Geometry`` ancestor exists.
        """
        geometry = find_provider(context, cls)
        if geometry is None:
            raise_if_premature_lookup(f"{cls.__name__}.of", context)
            raise RuntimeError("Geometry not found in ancestors")
        return geometry

    @classmethod
    def proxy(cls: Type[GeometryT], context: Widget) -> "GeometryProxy":
        """Return a stand-in for the nearest ancestor :class:`Geometry`.

        Unlike :meth:`of` it can be called in ``__init__``, so a widget
        derives from the size where it builds its other state::

            def __init__(self) -> None:
                super().__init__()
                size = Geometry.proxy(self).size
                self._label = size.map(lambda s: "wide" if s.width >= 600 else "narrow")

        Args:
            context: The widget whose ancestors are searched once it is mounted.

        Raises:
            RuntimeError: If called before ``super().__init__()``.
        """
        return GeometryProxy(cls, context)

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        """Report preferred size: own fixed sizing wins, else the child's.

        A ``weight`` / ``"wt"`` sizing is not fixed, so the child's intrinsic
        size is reported here and the parent's weight distribution then stretches
        this widget to fill — which is what lets a filling ``Geometry`` measure
        the space available to a content pane.
        """
        l, t, r, b = self.padding
        if self.children:
            inner_w = None if max_width is None else max(0, int(max_width) - l - r)
            inner_h = None if max_height is None else max(0, int(max_height) - t - b)
            child_w, child_h = measure_preferred_size(self.children[0], max_width=inner_w, max_height=inner_h)
        else:
            child_w, child_h = 0, 0
        w = int(self.width_sizing.value) if self.width_sizing.kind == "fixed" else int(child_w) + l + r
        h = int(self.height_sizing.value) if self.height_sizing.kind == "fixed" else int(child_h) + t + b
        return (w, h)

    def layout(self, width: int, height: int) -> None:
        """Lay the child out in the content rect, then queue this widget's own size."""
        super().layout(width, height)
        if self.children:
            child = self.children[0]
            cx, cy, cw, ch = self.content_rect(0, 0, width, height)
            child.layout(cw, ch)
            child.set_layout_rect(cx, cy, cw, ch)
        # Queue, don't write: a State write here would propagate to
        # consumers mid-pass. The queue delivers the final measurement to
        # _publish_size between frames, de-duped against the last report.
        queue_size_change(self, Size(int(width), int(height)))

    @replay_safe
    def paint(self, canvas, x: int, y: int, width: int, height: int) -> None:
        """Paint the child at this widget's own rect (transparent to paint)."""
        self.set_last_rect(x, y, width, height)
        if not self.children:
            return
        child = self.children[0]
        rect = child.layout_rect
        if rect is None:
            if __debug__:
                warn_child_without_rect(child)
            self._take_paint_hints()
            return
        rx, ry, rw, rh = rect
        child.set_last_rect(x + rx, y + ry, rw, rh)
        self._pass_paint_hints(child)
        child.paint(canvas, x + rx, y + ry, rw, rh)


class GeometryProxy:
    """The size of the :class:`Geometry` nearest to one widget.

    Returned by :meth:`Geometry.proxy`. It holds the widget weakly.
    """

    def __init__(self, provider: Type[Geometry], context: Widget) -> None:
        """Follow the ``provider`` nearest to ``context`` while it is mounted.

        Args:
            provider: The ``Geometry`` class to search the ancestors for.
            context: The widget to search upward from.

        Raises:
            RuntimeError: If ``context`` has not run ``Widget.__init__`` yet.
        """
        raise_if_uninitialized_proxy(f"{provider.__name__}.proxy", context)
        self._provider = provider
        self._context = weakref.ref(context)
        self._size: State[Size] = State(Size(0, 0))
        self._subscription: Optional[Disposable] = None
        context._add_pre_mount_hook(self._follow)
        context.add_unmount_callback(self._release)

    @property
    def size(self) -> State[Size]:
        """The provider's ``(width, height)``.

        ``Size(0, 0)`` until the widget is first mounted under a provider.
        From the mount it is the size of the nearest provider,
        there for the first ``build()``. After the unmount it keeps the last
        size. A widget mounted again follows the provider nearest to its new
        place. It is the proxy's own ``State``, never the provider's: the
        same object before the mount and across mounts.
        """
        return self._size

    def _follow(self) -> None:
        context = self._context()
        geometry = find_provider(context, self._provider) if context is not None else None
        if geometry is None:
            return
        self._release()
        self._subscription = geometry.size.subscribe(self._size.set)
        self._size.value = geometry.size.value

    def _release(self) -> None:
        subscription = self._subscription
        self._subscription = None
        if subscription is not None:
            subscription.dispose()


__all__ = ["Geometry", "GeometryProxy"]
