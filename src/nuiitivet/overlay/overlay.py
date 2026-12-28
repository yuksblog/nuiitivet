"""Overlay widget for displaying transient layers."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
import logging
from typing import Any, Callable, Dict, TypeVar
import weakref

from nuiitivet.widgeting.context_lookup import find_provider, find_window, raise_if_premature_lookup
from nuiitivet.widgeting.pop_guard import PopGuardHost, ask_pop_guards
from nuiitivet.widgeting.shown import shown_children_changed
from nuiitivet.widgeting.widget import ComposableWidget, Widget
from nuiitivet.widgeting.widget_kernel import WidgetKernel
from nuiitivet.layout.stack import Stack
from nuiitivet.layout.container import Container
from nuiitivet.widgeting.hit_participation import HitParticipationBox
from nuiitivet.widgets.box import Box
from nuiitivet.widgets.interaction import ensure_interaction_region
from nuiitivet.observable import State
from nuiitivet.observable import runtime
from nuiitivet.transition.engine import TransitionEngine
from nuiitivet.transition.spec import (
    EmptyTransitionSpec,
    TransitionPhase,
    TransitionSpec,
    Transitions,
    resolve_phase_motion,
)
from nuiitivet.transition.stack import EntryLifecycle, StackRuntime
from nuiitivet.transition.state import TransitionState
from nuiitivet.common.logging_once import exception_once
from .overlay_aware import OverlayAware
from .overlay_entry import OverlayEntry
from .overlay_handle import OverlayHandle, _Outcome
from .overlay_position import OverlayPosition
from .protocols import OverlayProtocol
from .proxy import OverlayProxy
from .result import OverlayDismissReason, OverlayResult
from .layer_composer import OverlayLayerComposer, OverlayLayerCompositionContext, OverlayLayerPaint

logger = logging.getLogger(__name__)

# Lets ``MaterialOverlay.of(...)`` return a ``MaterialOverlay``, not an ``Overlay``.
OverlayT = TypeVar("OverlayT", bound="Overlay")


@dataclass(slots=True)
class _ShowRecord:
    """An entry shown from an intent, kept so a hot reload can show it again.

    ``replay`` is framework code, which a reload does not replace; the intent is
    resolved again by the rebuilt overlay.
    """

    intent: Any
    replay: Callable[[Any, Any], OverlayHandle[Any]]
    handle: OverlayHandle[Any]


def _find_overlay_aware(widget: Widget) -> OverlayAware[Any] | None:
    """Return the first OverlayAware widget in the subtree, looking through modifier wrappers."""
    if isinstance(widget, OverlayAware):
        return widget
    for child in widget.children:
        if isinstance(child, Widget):
            found = _find_overlay_aware(child)
            if found is not None:
                return found
    return None


def _subtree(widget: Widget) -> Iterator[Widget]:
    yield widget
    for child in widget.children:
        if isinstance(child, Widget):
            yield from _subtree(child)


class _Layers(Stack):
    """The widget of each layer. One told to stop input is still painted, and takes none."""

    def __init__(self) -> None:
        super().__init__(children=[], alignment="center", width="wt", height="wt")
        self._stopped: weakref.WeakSet[Widget] = weakref.WeakSet()

    def stop_input_of(self, layer_widget: Widget) -> None:
        self._stopped.add(layer_widget)
        shown_children_changed()

    def _hit_test_children(self, x: int, y: int) -> WidgetKernel | None:
        if not self._stopped:
            return super()._hit_test_children(x, y)
        for child in reversed(self.focus_traversal_children()):
            hit = self._hit_test_child(child, x, y)
            if hit is not None:
                return hit
        return None

    def focus_traversal_children(self) -> list[Widget]:
        return [child for child in self.children_snapshot() if child not in self._stopped]


class _LayerStack(ComposableWidget, PopGuardHost):
    """Private stack of overlay layers, newest painted on top.

    A ``pop_guard`` inside an entry registers here.
    """

    def __init__(self) -> None:
        super().__init__(width="wt", height="wt")
        self._stack: StackRuntime[_OverlayLayer] = StackRuntime()
        self._pending_dispose: dict[int, Callable[[], None]] = {}
        # Synced one layer at a time: a rebuild per push would remount every live entry.
        self._layers = _Layers()
        self._widget_by_layer: dict[int, Widget] = {}

    @property
    def layers(self) -> list[_OverlayLayer]:
        return self._stack.elements

    def push(self, layer: _OverlayLayer) -> None:
        self._stack.push(layer)
        if self._should_animate(layer):
            layer.start_enter(
                on_update=lambda: self.invalidate(),
                on_complete=lambda: self._mark_active(layer),
            )
        else:
            self._stack.mark_active(layer)
        self._add_layer_widget(layer)

    def remove(self, layer: _OverlayLayer, *, on_disposed: Callable[[], None] | None = None) -> None:
        if layer not in self._stack.elements:
            if on_disposed is not None:
                on_disposed()
            return
        if not self._stack.mark_exiting(layer):
            if on_disposed is not None:
                on_disposed()
            return
        if on_disposed is not None:
            self._pending_dispose[id(layer)] = on_disposed

        if self._should_animate(layer):
            layer.start_exit(
                on_update=lambda: self.invalidate(),
                on_complete=lambda: self._finalize_exit(layer),
            )
            return

        self._finalize_exit(layer)

    def _finalize_exit(self, layer: _OverlayLayer) -> None:
        try:
            self._stack.complete_exit(layer)
        except Exception:
            exception_once(logger, "overlay_layer_dispose_exc", "Overlay layer dispose raised")
        callback = self._pending_dispose.pop(id(layer), None)
        if callback is not None:
            try:
                callback()
            except Exception:
                exception_once(logger, "overlay_layer_on_disposed_exc", "Overlay layer on_disposed raised")
        self._remove_layer_widget(layer)

    def finish_exit_of(self, content: Widget) -> None:
        """Drop the layer whose exit motion still shows ``content``, or a widget in it, so another layer can take it."""
        exiting = [item.element for item in self._stack.entries if item.state is EntryLifecycle.EXITING]
        if not exiting:
            return
        # Not by the content alone: a side sheet gets a new wrapper at every show.
        wanted = {id(widget) for widget in _subtree(content)}
        for layer in exiting:
            shown = layer._content_widget
            if shown is not None and any(id(widget) in wanted for widget in _subtree(shown)):
                self._finalize_exit(layer)

    def stop_input_of(self, content: Widget) -> None:
        """Let all input past the layer whose exit motion still shows ``content``."""
        for item in self._stack.entries:
            layer = item.element
            if item.state is EntryLifecycle.EXITING and layer._content_widget is content:
                layer.stop_input()
                widget = self._widget_by_layer.get(id(layer))
                if widget is not None:
                    self._layers.stop_input_of(widget)

    def dispose_all(self) -> None:
        """Drop every layer at once, without exit transitions."""
        for layer in list(self._stack.elements):
            callback = self._pending_dispose.pop(id(layer), None)
            if callback is not None:
                callback()
            self._stack.complete_exit(layer)
            self._remove_layer_widget(layer)

    def _mark_active(self, layer: _OverlayLayer) -> None:
        self._stack.mark_active(layer)
        self.invalidate()

    def _should_animate(self, layer: _OverlayLayer) -> bool:
        if isinstance(layer.transition_spec, EmptyTransitionSpec):
            return False
        return getattr(self, "_app", None) is not None

    def _add_layer_widget(self, layer: _OverlayLayer) -> None:
        try:
            widget = layer.build_widget()
        except Exception:
            exception_once(logger, "overlay_layer_build_widget_exc", "Overlay layer build_widget raised")
            return
        self._widget_by_layer[id(layer)] = widget
        self._layers.add_child(widget)

    def _remove_layer_widget(self, layer: _OverlayLayer) -> None:
        widget = self._widget_by_layer.pop(id(layer), None)
        if widget is not None:
            self._layers.remove_child(widget)

    def build(self) -> Widget:
        return self._layers

    def holds(self, layer: _OverlayLayer, widget: Widget | None) -> bool:
        """Return True if ``widget`` is inside ``layer``."""
        layer_widget = self._widget_by_layer.get(id(layer))
        current: WidgetKernel | None = widget
        while current is not None:
            if current is layer_widget:
                return True
            current = current.parent
        return False

    def is_blocked_above(self, widget: Widget) -> bool:
        """Return True if an entry that traps the keyboard is above the layer holding ``widget``.

        Such an entry is shown with ``passthrough=False`` and no
        ``passthrough_rect``. A widget in no layer counts as below every layer.
        """
        blocked = False
        for layer in reversed(self.layers):
            if self.holds(layer, widget):
                return blocked
            blocked = blocked or not (layer._passthrough or layer._lets_anchor_through)
        return blocked

    # No hit_test override: a miss on every layer passes through under the auto default.


class _OverlayLayer:
    """One overlay entry on the layer stack, with its transition.

    The entry owns unmounting; the layer never unmounts, or the widget would be disposed twice.
    """

    def __init__(
        self,
        entry: OverlayEntry,
        *,
        transition: TransitionSpec | None = None,
    ) -> None:
        # The entry itself, not its builder: open_entries names each layer's entry from this stack.
        self.entry: OverlayEntry = entry
        self.transition_spec: TransitionSpec = transition or Transitions.empty()
        self.transition_state: TransitionState = TransitionState.create(self.transition_spec)
        self._transition_engine = TransitionEngine()
        self._widget: Widget | None = None
        # The keyboard half of show(passthrough=...).
        self._passthrough: bool = True
        # show(passthrough_rect=...) was given: the anchor stays usable, so the keyboard is not trapped.
        self._lets_anchor_through: bool = False
        # show(dismiss_on_back=...).
        self._dismiss_on_back: bool = True
        self._takes_input: bool = True

    def stop_input(self) -> None:
        """Keep no key, no focus and no back action from what is below this layer."""
        self._takes_input = False
        self._passthrough = True
        self._dismiss_on_back = False

    def build_widget(self) -> Widget:
        if self._widget is not None and getattr(self._widget, "_unmounted", False):
            self._widget = None
        if self._widget is None:
            self._widget = self.entry.build_widget()
        return self._widget

    @property
    def _content_widget(self) -> Widget | None:
        """The entry's content, stored on the entry so the layer and the entry never disagree."""
        return self.entry._content

    @_content_widget.setter
    def _content_widget(self, widget: Widget | None) -> None:
        self.entry._content = widget

    @property
    def transition_phase_obs(self) -> State[TransitionPhase]:
        return self.transition_state.phase_obs

    @property
    def transition_progress_obs(self) -> State[float]:
        return self.transition_state.progress_obs

    def start_enter(self, *, on_update: Callable[[], None], on_complete: Callable[[], None]) -> None:
        self.transition_phase_obs.value = TransitionPhase.ENTER
        self.transition_progress_obs.value = 0.0

        motion = self._get_motion(TransitionPhase.ENTER)

        self._transition_engine.start(
            start=0.0,
            target=1.0,
            apply=lambda v: self._apply_progress(v, on_update=on_update),
            on_complete=lambda: self._finish_enter(on_update=on_update, on_complete=on_complete),
            motion=motion,
        )

    def start_exit(self, *, on_update: Callable[[], None], on_complete: Callable[[], None]) -> None:
        self.transition_phase_obs.value = TransitionPhase.EXIT
        self.transition_progress_obs.value = 0.0

        motion = self._get_motion(TransitionPhase.EXIT)

        self._transition_engine.start(
            start=0.0,
            target=1.0,
            apply=lambda v: self._apply_progress(v, on_update=on_update),
            on_complete=on_complete,
            motion=motion,
        )

    def _get_motion(self, phase: TransitionPhase) -> Any | None:
        return resolve_phase_motion(self.transition_spec, phase)

    def _apply_progress(self, value: float, *, on_update: Callable[[], None]) -> None:
        # Only the lower bound is pinned: spatial motions overshoot 1.0 and settle.
        self.transition_progress_obs.value = max(0.0, float(value))
        on_update()

    def _finish_enter(self, *, on_update: Callable[[], None], on_complete: Callable[[], None]) -> None:
        self.transition_phase_obs.value = TransitionPhase.ACTIVE
        self.transition_progress_obs.value = 1.0
        on_update()
        on_complete()

    def dispose(self) -> None:
        self._transition_engine.dispose()
        self._widget = None


class _PassthroughRectBox(Widget):
    """Wraps the blocking layer and exempts one rect from it.

    A hit inside the rect is neither blocked nor an outside tap; it falls
    through to the content behind. The rect is in window coordinates and is
    re-read on every hit, so it can follow a moving anchor.
    """

    def __init__(
        self,
        child: Widget,
        *,
        rect_provider: Callable[[], tuple[float, float, float, float] | None],
    ) -> None:
        super().__init__(
            width=child.width_sizing,
            height=child.height_sizing,
            max_children=1,
            overflow_policy="replace_last",
        )
        self._rect_provider = rect_provider
        self.add_child(child)

    def layout(self, width: int, height: int) -> None:
        super().layout(width, height)
        child = self.children[0]
        if isinstance(child, Widget):
            child.layout(width, height)
            child.set_layout_rect(0, 0, width, height)

    def hit_test(self, x: int, y: int):
        rect: tuple[float, float, float, float] | None = None
        try:
            rect = self._rect_provider()
        except Exception:
            exception_once(logger, "overlay_passthrough_rect_provider_exc", "passthrough_rect provider raised")
        if rect is not None:
            gx, gy = 0.0, 0.0
            own = self.global_visual_rect
            if own is not None:
                gx, gy = own[0], own[1]
            rx, ry, rw, rh = rect
            if rx <= gx + x < rx + rw and ry <= gy + y < ry + rh:
                return None
        return super().hit_test(x, y)


class _DefaultOverlayLayerComposer:
    """Fallback composer: a neutral backdrop and the positioned content, nothing else."""

    # Private: a design system brings its own composer and colour.
    _BACKDROP_COLOR = (0, 0, 0, 128)

    def compose(self, context: OverlayLayerCompositionContext) -> OverlayLayerPaint:
        return OverlayLayerPaint(
            content=context.position_content(context.content),
            backdrop=(
                Box(width="wt", height="wt", background_color=self._BACKDROP_COLOR)
                if context.backdrop
                else None
            ),
        )


class Overlay(ComposableWidget):
    """Layers shown on top of the window content, newest on top.

    Show a layer with :meth:`show`; it returns a handle that closes the layer
    and can be awaited for its result.

    Unmounting the overlay removes every entry at once, with no exit motion.
    Their handles complete with ``DISPOSED``, except the entries a reload
    carries (see :meth:`snapshot_stack`).
    """

    def __init__(self, *, layer_composer: OverlayLayerComposer | None = None, key: str | None = None) -> None:
        super().__init__(width="wt", height="wt", key=key)

        self._layer_stack: _LayerStack = _LayerStack()
        self._entry_to_layer: Dict[OverlayEntry, _OverlayLayer] = {}
        # Until the entry is dismissed; after that only its handles hold the outcome.
        self._entry_to_outcome: Dict[OverlayEntry, _Outcome] = {}
        self._entry_to_timeout_cb: Dict[OverlayEntry, Callable[[float], None]] = {}
        self._layer_composer: OverlayLayerComposer = layer_composer or _DefaultOverlayLayerComposer()
        self._entry_to_record: Dict[OverlayEntry, _ShowRecord] = {}
        # Entries handed to a rebuilt overlay; disposing them here must not settle their outcomes.
        # Weak: a snapshot whose carry is never ended must not keep them.
        self._carried_entries: weakref.WeakSet[OverlayEntry] = weakref.WeakSet()

    def _cancel_timeout_if_any(self, entry: OverlayEntry) -> None:
        cb = self._entry_to_timeout_cb.pop(entry, None)
        if cb is None:
            return
        try:
            runtime.clock.unschedule(cb)
        except Exception:
            exception_once(logger, "overlay_timeout_unschedule_exc", "Overlay timeout unschedule raised")

    def _settle_entry(self, entry: OverlayEntry, result: OverlayResult[Any]) -> None:
        if entry in self._carried_entries and result.reason is OverlayDismissReason.DISPOSED:
            return
        outcome = self._entry_to_outcome.get(entry)
        if outcome is not None and outcome.settle(result):
            self._cancel_timeout_if_any(entry)

    def _close_entry(self, entry: OverlayEntry, value: Any = None) -> None:
        self._settle_entry(entry, OverlayResult(value=value, reason=OverlayDismissReason.CLOSED))
        self.remove_entry(entry)

    def _entry_content_widget(self, entry: OverlayEntry) -> Widget | None:
        layer = self._entry_to_layer.get(entry)
        if layer is None:
            return None
        return layer._content_widget

    def _is_open(self, layer: _OverlayLayer) -> bool:
        """Whether the layer's entry is not dismissed yet, so not exiting."""
        return self._entry_to_layer.get(layer.entry) is layer

    def _back_entry(self) -> OverlayEntry | None:
        """The entry a back action closes.

        ``None`` means that no entry takes the back action, that one shown with
        ``passthrough=False`` stops it, or that the entry it meets is exiting.
        """
        for layer in reversed(self._layer_stack.layers):
            if layer._dismiss_on_back:
                return layer.entry if self._is_open(layer) else None
            if not layer._passthrough:
                return None
        return None

    def takes_back_action(self) -> bool:
        """Return True if a back action, such as Esc, ends at an entry.

        It ends at the entry it closes, even one whose ``pop_guard`` refuses. It
        also ends when an entry shown with ``passthrough=False`` is on screen,
        until that entry's exit motion ends. Otherwise the back action belongs
        to the content behind the overlay.
        """
        return self._back_entry() is not None or self.occluding_content_widget() is not None

    def lets_back_action_reach(self, widget: Widget | None) -> bool:
        """Return True if ``widget`` may take a back action before the entries do.

        An open entry above ``widget`` goes first. One the back action goes
        past, shown with ``dismiss_on_back=False`` and ``passthrough=True``,
        does not.
        """
        for layer in reversed(self._layer_stack.layers):
            if self._layer_stack.holds(layer, widget):
                return True
            if layer._passthrough and not layer._dismiss_on_back:
                continue
            return not self._is_open(layer)
        return True

    def occluding_content_widget(self) -> Widget | None:
        """Return the content of the topmost entry shown with ``passthrough=False``.

        ``None`` means no such entry is open. An entry counts until its exit
        motion ends.

        It is not what the keyboard reaches: an entry with a
        ``passthrough_rect`` counts here but traps no key. Ask
        :meth:`keyboard_reachable_content_widgets` for that.
        """
        for layer in reversed(self._layer_stack.layers):
            if layer._passthrough:
                continue
            return layer._content_widget or layer._widget
        return None

    def focus_trapping_content_widget(self) -> Widget | None:
        """Return the content of the topmost entry that keeps the keyboard inside it.

        That is an entry shown with ``passthrough=False`` and no
        ``passthrough_rect``. An entry with a ``passthrough_rect``, such as a
        docked search container, leaves its anchor usable, so the focus may stay
        on the anchor. ``None`` means the keyboard reaches the content behind
        the overlay.
        """
        for layer in reversed(self._layer_stack.layers):
            if layer._passthrough or layer._lets_anchor_through:
                continue
            return layer._content_widget or layer._widget
        return None

    def keyboard_reachable_content_widgets(self) -> list[Widget] | None:
        """Return the contents the keyboard reaches while an entry traps it.

        They are the content of the entry :meth:`focus_trapping_content_widget`
        names, then the content of each entry above it, bottom to top: a
        suggestion popup opened above a dialog stays usable. ``None`` means
        nothing traps the keyboard, and the content behind the overlay is
        reachable too.
        """
        reachable: list[Widget] = []
        for layer in reversed(self._layer_stack.layers):
            content = layer._content_widget or layer._widget
            if content is not None and layer._takes_input:
                reachable.append(content)
            if not (layer._passthrough or layer._lets_anchor_through):
                reachable.reverse()
                return reachable
        return None

    def _guards_allow_dismiss(self, entry: OverlayEntry) -> bool:
        """Ask the ``pop_guard``s inside ``entry``; a refusal runs the innermost one's ``on_pop_blocked``."""
        layer = self._entry_to_layer.get(entry)
        if layer is None:
            return True
        return ask_pop_guards(self._layer_stack, self._layer_stack._widget_by_layer.get(id(layer)))

    def request_close_topmost(self) -> bool:
        """Close the entry a back action closes, unless a ``pop_guard`` in it refuses.

        See ``dismiss_on_back`` of :meth:`show` for which entry that is.

        Returns:
            ``False`` if there was no entry to close. A close a ``pop_guard``
            refuses still returns ``True``.
        """
        entry = self._back_entry()
        if entry is None:
            return False
        self._request_dismiss_entry(entry, value=None, reason=OverlayDismissReason.CLOSED)
        return True

    def _request_dismiss_entry(
        self,
        entry: OverlayEntry,
        *,
        value: Any = None,
        reason: OverlayDismissReason,
    ) -> None:
        """Dismiss an entry unless a ``pop_guard`` in it refuses."""
        if self._guards_allow_dismiss(entry):
            self._dismiss_entry_with_value(entry, value=value, reason=reason)

    def _dismiss_entry_with_value(
        self,
        entry: OverlayEntry,
        *,
        value: Any,
        reason: OverlayDismissReason,
    ) -> None:
        self._settle_entry(entry, OverlayResult(value=value, reason=reason))
        self.remove_entry(entry)

    def _dismiss_entry(self, entry: OverlayEntry, *, reason: OverlayDismissReason) -> None:
        self._settle_entry(entry, OverlayResult(value=None, reason=reason))
        self.remove_entry(entry)

    def show(
        self,
        content: Widget,
        *,
        passthrough: bool = False,
        dismiss_on_outside_tap: bool = False,
        dismiss_on_back: bool = True,
        passthrough_rect: Callable[[], tuple[float, float, float, float] | None] | None = None,
        backdrop: bool = False,
        timeout: float | None = None,
        position: OverlayPosition | None = None,
        transition: TransitionSpec | None = None,
    ) -> OverlayHandle[Any]:
        """Show content as an overlay entry.

        Args:
            content: Widget to present.
            passthrough: Whether input reaches the content behind this entry.
                ``False`` (the default) installs a full-screen blocking layer and
                occludes everything below, for both pointer and keyboard.
            dismiss_on_outside_tap: Whether tapping outside the content dismisses
                the entry. Requires ``passthrough=False``. The tap asks the
                ``pop_guard`` in the content first.
            dismiss_on_back: Whether a back action, such as Esc, dismisses the
                entry, with the reason ``CLOSED``. The back action asks the
                ``pop_guard`` in the content first. ``False`` leaves the entry
                open and does not ask it. The back action then stops at an
                entry with ``passthrough=False``. It goes past one with
                ``passthrough=True``, to the entry below and then to the
                navigator.
            passthrough_rect: Returns a window-coordinate rect the blocking layer
                leaves alone. A tap inside it reaches the content behind and does
                not dismiss. Read on every hit, so it can follow a moving anchor.
                Given, the entry does not trap the keyboard: the focus may stay
                on the anchor, and Tab reaches the content behind.
            backdrop: Whether a backdrop is painted behind the content. Visual
                only; ``passthrough`` decides input.
            timeout: Seconds after which the entry auto-dismisses, or ``None``.
                The timeout does not ask the ``pop_guard``.
            position: Where to place the content. Defaults to centered.
            transition: Enter/exit animation for the entry. Defaults to
                none: the entry appears and disappears at once.

        Returns:
            An :class:`OverlayHandle` for the shown entry.

        Raises:
            ValueError: If ``timeout`` is negative, or if ``passthrough=True`` is
                combined with ``dismiss_on_outside_tap=True``.
            RuntimeError: If the :class:`OverlayAware` widget in ``content`` is
                already open. Its open entry stays as it is.

        Notes:
            - `await handle` returns an OverlayResult.
            - Awaiting requires a running async runtime.
            - On a mounted overlay, the content mounts once, as it is shown. It
              unmounts once, after its exit motion. The other entries stay
              mounted through a show or a close.
            - Content shown again during its exit motion, in a new wrapper or
              not, ends that motion: it unmounts, and mounts for the new entry.
        """
        if timeout is not None and float(timeout) < 0:
            raise ValueError("timeout must be >= 0 or None")
        if passthrough and dismiss_on_outside_tap:
            raise ValueError(
                "passthrough=True cannot be combined with dismiss_on_outside_tap=True: "
                "a layer that lets a tap through cannot also observe it. "
                "Observing without consuming would need pass-behind (multi-target) "
                "dispatch, which the overlay does not do."
            )

        # Ahead of every change, so a refused show leaves nothing behind.
        self._raise_if_open(content)

        # The end of that exit motion would unmount the content under the new entry.
        # Before the new handle exists: content that closes its handle as it
        # unmounts closes the old one.
        self._finish_exit_of(content)

        entry: OverlayEntry

        content_widget = content

        effective_position = position or OverlayPosition.aligned("center")

        def position_content(content: Widget) -> Widget:
            return effective_position.make_position_content(content)

        def on_dispose() -> None:
            self._settle_entry(entry, OverlayResult(value=None, reason=OverlayDismissReason.DISPOSED))

        def build_layer(layer: _OverlayLayer) -> Widget:
            context = OverlayLayerCompositionContext(
                content=content_widget,
                transition_state=layer.transition_state,
                backdrop=backdrop,
                position_content=position_content,
            )
            paint = self._layer_composer.compose(context)

            layers: list[Widget] = []

            if paint.backdrop is not None:
                # A painted backdrop is a hit target; unwrapped, it would swallow the outside tap.
                layers.append(HitParticipationBox(paint.backdrop, descend_children=False, self_opaque=False))

            if not passthrough:

                def on_outside_tap() -> None:
                    self._request_dismiss_entry(entry, reason=OverlayDismissReason.OUTSIDE_TAP)

                # Invisible, yet catches every hit that reaches it.
                blocker: Widget = HitParticipationBox(
                    Container(width="wt", height="wt"), descend_children=True, self_opaque=True
                )
                if dismiss_on_outside_tap:
                    # The region wraps the box: pointer bubbling walks parents only.
                    region = ensure_interaction_region(blocker)
                    region.enable_click(on_click=on_outside_tap, any_button=True)
                    blocker = region
                if passthrough_rect is not None:
                    blocker = _PassthroughRectBox(blocker, rect_provider=passthrough_rect)
                layers.append(blocker)

            # Last, because children are hit-tested in reverse: the content before the blocker.
            layers.append(paint.content)

            if len(layers) == 1:
                return layers[0]
            return Stack(children=layers, alignment="top-left", width="wt", height="wt")

        layer_holder: dict[str, _OverlayLayer] = {}
        widget_holder: dict[str, Widget] = {}

        def build_entry_widget() -> Widget:
            layer = layer_holder.get("layer")
            if layer is None:
                return Container()
            widget = widget_holder.get("widget")
            if widget is None:
                widget = build_layer(layer)
                widget_holder["widget"] = widget
            return widget

        entry = OverlayEntry(builder=build_entry_widget, on_dispose=on_dispose)
        layer = _OverlayLayer(entry, transition=transition)
        layer_holder["layer"] = layer
        layer._content_widget = content_widget
        layer._passthrough = passthrough
        layer._lets_anchor_through = passthrough_rect is not None
        layer._dismiss_on_back = dismiss_on_back

        # Before insertion, so OverlayAware content has its handle by first build.
        handle: OverlayHandle[Any] = OverlayHandle(overlay=self, entry=entry)
        aware = _find_overlay_aware(content_widget)
        if aware is not None:
            # Raises when the content was shown again as it unmounted above.
            aware._set_overlay_handle(handle)
        self._entry_to_outcome[entry] = handle._outcome

        self._insert_entry_layer(entry, layer)

        if timeout is not None:

            def on_timeout(_dt: float) -> None:
                self._dismiss_entry(entry, reason=OverlayDismissReason.TIMEOUT)

            self._entry_to_timeout_cb[entry] = on_timeout
            runtime.clock.schedule_once(on_timeout, float(timeout))

        return handle

    @staticmethod
    def _raise_if_open(content: Widget) -> None:
        """Raise if the OverlayAware widget in ``content`` belongs to an entry that has not ended."""
        aware = _find_overlay_aware(content)
        if aware is not None:
            aware._raise_if_open()

    def _finish_exit_of(self, content: Widget) -> None:
        """End the exit motion that still shows ``content``, or a widget in it, if there is one; it unmounts."""
        self._layer_stack.finish_exit_of(content)

    def _stop_input_of(self, content: Widget) -> None:
        """Let the pointer, the keyboard and the back action past the exit motion that still shows ``content``.

        An exit motion keeps them until it ends otherwise.
        """
        self._layer_stack.stop_input_of(content)

    def hit_test(self, x: int, y: int):
        """Hit test that passes through wherever no entry is hit."""
        if not self.has_entries():
            return None
        return super().hit_test(x, y)

    def is_visually_empty(self) -> bool:
        """Whether the overlay draws nothing right now.

        With no entries it still spans the window, so its rect cannot tell empty from opaque.
        """
        return not self.has_entries()

    def build(self) -> Widget:
        return self._layer_stack

    def insert_entry(self, entry: OverlayEntry) -> None:
        """Show ``entry`` above the open entries, with no exit motion. One already open stays where it is."""
        if entry in self._entry_to_layer:
            return
        self._insert_entry_layer(entry, _OverlayLayer(entry))

    def _insert_entry_layer(self, entry: OverlayEntry, layer: _OverlayLayer) -> None:
        self._entry_to_layer[entry] = layer
        self._layer_stack.push(layer)

    def remove_entry(self, entry: OverlayEntry) -> None:
        """Remove ``entry``, after its exit motion if it has one.

        Its handle completes with ``DISPOSED``, unless it has already ended.
        """
        layer = self._entry_to_layer.pop(entry, None)
        if layer is None:
            return
        self._entry_to_record.pop(entry, None)

        self._settle_entry(entry, OverlayResult(value=None, reason=OverlayDismissReason.DISPOSED))
        self._cancel_timeout_if_any(entry)
        outcome = self._entry_to_outcome.pop(entry, None)

        self._layer_stack.remove(layer, on_disposed=entry.dispose)
        if outcome is not None:
            outcome.tell_ended()

    @property
    def open_entries(self) -> tuple[OverlayEntry, ...]:
        """The open entries, bottom to top.

        An entry stays open until its exit animation finishes, not until it is
        dismissed. To wait one out, wait for this to shrink::

            overlay.close()
            await app.wait_for(lambda: not overlay.open_entries)

        Reading this never builds a widget.
        """
        return tuple(layer.entry for layer in self._layer_stack.layers)

    def _record_for_restore(
        self,
        handle: OverlayHandle[Any],
        intent: Any,
        replay: Callable[[Any, Any], OverlayHandle[Any]],
    ) -> None:
        """Mark the entry behind ``handle`` as restorable by calling ``replay(overlay, intent)``.

        ``replay`` must pickle: a function at module or class level, or a
        ``partial`` of one. A restart writes it into its snapshot.
        """
        self._entry_to_record[handle._entry] = _ShowRecord(intent=intent, replay=replay, handle=handle)

    def _intent_records(self) -> list[_ShowRecord]:
        """Return the open entries shown from an intent, bottom to top.

        Entries shown from a widget are left out.
        """
        return [
            self._entry_to_record[entry]
            for entry in self.open_entries
            if entry in self._entry_to_record and entry in self._entry_to_layer
        ]

    def snapshot_stack(self) -> list[_ShowRecord]:
        """Return the open entries shown from an intent, bottom to top, for :meth:`restore_stack`.

        Entries shown from a widget are left out. From this call until
        :func:`end_carry`, disposing a returned entry leaves its handle
        pending, so the rebuilt overlay can finish it.
        """
        records = self._intent_records()
        self._carried_entries = weakref.WeakSet(record.handle._entry for record in records)
        return records

    def restore_stack(self, records: Sequence[_ShowRecord]) -> int:
        """Show the entries of a snapshot again on a freshly built overlay.

        Each entry takes over the handle the old one returned: an ``await``
        started before the reload receives the value chosen after it. An entry
        whose intent no longer resolves is dropped, and its handle completes
        with ``DISPOSED``. So does a record whose handle has no ``Overlay``.

        Args:
            records: What :meth:`snapshot_stack` returned before the reload.

        Returns:
            The number of entries shown again.
        """
        restored = 0
        for record in records:
            old_handle = record.handle
            old_overlay, old_entry = old_handle._overlay, old_handle._entry
            if not isinstance(old_overlay, Overlay):
                old_handle._outcome.end(OverlayResult(value=None, reason=OverlayDismissReason.DISPOSED))
                continue
            try:
                new_handle = record.replay(self, record.intent)
            except Exception:
                exception_once(logger, "overlay_restore_replay_exc", "Overlay entry could not be shown again")
                old_overlay._carried_entries.discard(old_entry)
                old_handle._outcome.end(OverlayResult(value=None, reason=OverlayDismissReason.DISPOSED))
                continue
            new_entry = new_handle._entry
            old_overlay._carried_entries.discard(old_entry)
            # The new handle may already sit on OverlayAware content; both must report the same end.
            new_handle._outcome = old_handle._outcome
            self._entry_to_outcome[new_entry] = old_handle._outcome
            old_handle._overlay = self
            old_handle._entry = new_entry
            new_record = self._entry_to_record.get(new_entry)
            if new_record is not None:
                new_record.handle = old_handle
            restored += 1
        return restored

    def on_unmount(self) -> None:
        # Leaving the tree drops every entry, so no ``await`` on a handle is left pending.
        outcomes: list[_Outcome] = []
        for entry in list(self._entry_to_layer):
            self._entry_to_layer.pop(entry, None)
            self._entry_to_record.pop(entry, None)
            self._cancel_timeout_if_any(entry)
            entry.dispose()
            outcome = self._entry_to_outcome.pop(entry, None)
            if outcome is not None:
                outcomes.append(outcome)
        self._layer_stack.dispose_all()
        for outcome in outcomes:
            outcome.tell_ended()
        super().on_unmount()

    def has_entries(self) -> bool:
        """Whether any entry is open. See :attr:`open_entries` for when one is."""
        return bool(self.open_entries)

    def clear(self) -> None:
        for entry in list(self._entry_to_layer.keys()):
            self.remove_entry(entry)
        self.invalidate()

    def close_topmost(self) -> None:
        """Same as :meth:`request_close_topmost`."""
        self.request_close_topmost()

    def close(self, value: Any = None, target: Widget | None = None) -> None:
        """Close an entry without asking a ``pop_guard`` in it.

        Its handle completes at once, and it leaves the screen at the end of
        its exit motion. A close that meets an entry in its exit motion does
        nothing: the motion goes on, the first result stays, and the entry
        below stays open.

        Args:
            value: The value the entry's result carries, with the reason
                ``CLOSED``.
            target: A widget inside the entry to close. Without it, the
                topmost entry closes, whatever its kind: a tooltip or a
                snackbar over a dialog closes instead of the dialog. A widget
                in no entry closes nothing, and a warning is logged.
        """
        if target is not None:
            layer_widget_to_entry = {
                layer._widget: entry for entry, layer in self._entry_to_layer.items() if layer._widget is not None
            }
            exiting = {layer._widget for layer in self._layer_stack.layers} - layer_widget_to_entry.keys()

            current: Widget | None = target  # type: ignore
            visited = set()

            while current is not None:
                if id(current) in visited:
                    break
                visited.add(id(current))

                if current in layer_widget_to_entry:
                    self._close_entry(layer_widget_to_entry[current], value)
                    return
                if current in exiting:
                    # A second click on a dialog's button while the dialog fades out.
                    return

                current = getattr(current, "parent", None)

            logger.warning(
                "Overlay.close called with widget target=%r, but no active overlay entry contains it.", target
            )
            return

        layers = self._layer_stack.layers
        if layers and self._is_open(layers[-1]):
            self._close_entry(layers[-1].entry, value)

    @classmethod
    def of(cls: type[OverlayT], context: Widget, root: bool = False) -> OverlayT:
        """Return the nearest ``Overlay`` above ``context``, else its window's overlay.

        An ``Overlay`` placed in the tree above ``context`` wins. Without one,
        the answer is the overlay of the window ``context`` belongs to.

        Args:
            context: A widget in the subtree from which to resolve.
            root: Skip the ancestor search and return the window's overlay.

        Raises:
            RuntimeError: If called before ``context`` is mounted (typically from
                ``__init__``), if no overlay can be resolved at all, or if the
                window's overlay is not a ``cls``.
        """
        if not root:
            overlay = find_provider(context, cls)
            if overlay is not None:
                return overlay

        window = find_window(context)
        window_overlay = window._overlay if window is not None else None
        if window_overlay is None:
            raise_if_premature_lookup(f"{cls.__name__}.of", context)
            raise RuntimeError(
                f"No {cls.__name__} found for {context.__class__.__name__}: it has no "
                f"{cls.__name__} ancestor and is not attached to a Window."
            )
        if not isinstance(window_overlay, cls):
            raise RuntimeError(
                f"The Window's overlay is a {type(window_overlay).__name__}, not a {cls.__name__}. "
                f"Pass overlay={cls.__name__} to the Window."
            )
        return window_overlay

    @classmethod
    def proxy(cls, context: Widget, root: bool = False) -> OverlayProtocol:
        """Return a stand-in for the ``Overlay`` that :meth:`of` resolves.

        Unlike :meth:`of` it can be called in ``__init__``, to hand an overlay
        to a ViewModel. Each call on it resolves the overlay at that moment.
        Before ``context`` is mounted a call raises ``RuntimeError``. After it
        is unmounted a call does nothing: ``show`` returns a handle already
        completed with ``OverlayDismissReason.DISPOSED``. It holds ``context``
        weakly.

        Args:
            context: The widget to resolve from at each call.
            root: Skip the ancestor search and use the window's overlay.

        Raises:
            RuntimeError: If called before ``super().__init__()``.
        """
        return OverlayProxy(f"{cls.__name__}.proxy", context, lambda widget: cls.of(widget, root=root))


def end_carry(records: Sequence[_ShowRecord], *, on_screen: Overlay | None) -> None:
    """End the carry :meth:`Overlay.snapshot_stack` started, whether the reload succeeded or not.

    A handle a rebuilt overlay took over is left alone. A handle whose entry is
    still open on ``on_screen`` is unmarked, so its close or its disposal
    completes it. Every other handle completes with ``DISPOSED``.

    Args:
        records: What :meth:`Overlay.snapshot_stack` returned before the reload.
        on_screen: The window's overlay once the reload has ended, or ``None``.
    """
    for record in records:
        handle = record.handle
        overlay, entry = handle._overlay, handle._entry
        if isinstance(overlay, Overlay):
            if entry not in overlay._carried_entries:
                continue
            overlay._carried_entries.discard(entry)
            if overlay is on_screen and entry in overlay._entry_to_layer:
                continue
        handle._outcome.end(OverlayResult(value=None, reason=OverlayDismissReason.DISPOSED))
