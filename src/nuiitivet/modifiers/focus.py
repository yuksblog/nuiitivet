from typing import Optional

from ..widgeting.callbacks import invoke_event_handler
from ..widgeting.modifier import ModifierElement
from ..widgeting.widget import Widget
from ..widgets.interaction import (
    FocusChangeCallback,
    FocusNode,
    FocusSource,
    InteractionHostMixin,
    InteractionNode,
    KeyHandler,
    ensure_interaction_region,
)


class _FocusableHandlers(InteractionNode):
    """The handlers ``focusable()`` gave its host's ``FocusNode``; one per host.

    Its forwarders sit on the ``FocusNode`` from the apply, and from each
    mount, to the next unmount. A node still focused at the unmount keeps the
    focus-change forwarder until it reports the focus gone, so the app hears
    it.
    """

    def __init__(self) -> None:
        super().__init__()
        self._focus_change: Optional[FocusChangeCallback] = None
        self._key: Optional[KeyHandler] = None
        self._key_up: Optional[KeyHandler] = None
        # Set at an unmount that leaves the node focused, until the focus goes.
        self._awaiting_blur = False

    def take(
        self,
        on_focus_change: Optional[FocusChangeCallback],
        on_key: Optional[KeyHandler],
        on_key_up: Optional[KeyHandler],
    ) -> None:
        """Replace the handler of each kind given; keep those of the kinds not given."""
        if on_focus_change is not None:
            self._focus_change = self._kept(on_focus_change)
        if on_key is not None:
            self._key = self._kept(on_key)
        if on_key_up is not None:
            self._key_up = self._kept(on_key_up)

    def install(self) -> None:
        """Put the forwarders on the host's ``FocusNode``."""
        node = self._focus_node()
        if node is None:
            return
        node.add_focus_change_listener(self._forward_focus_change)
        node.add_key_handler(self._forward_key)
        node.add_key_up_handler(self._forward_key_up)

    def on_host_mount(self) -> None:
        self._awaiting_blur = False
        self.install()

    def on_host_unmount(self) -> None:
        node = self._focus_node()
        if node is None:
            return
        node.remove_key_handler(self._forward_key)
        node.remove_key_up_handler(self._forward_key_up)
        if node.state.focused:
            self._awaiting_blur = True
        else:
            node.remove_focus_change_listener(self._forward_focus_change)

    def _focus_node(self) -> Optional[FocusNode]:
        host = self.region
        node = host.get_node(FocusNode) if host is not None else None
        return node if isinstance(node, FocusNode) else None

    def _forward_focus_change(self, focused: bool, source: FocusSource) -> None:
        callback = self._focus_change
        if callback is not None:
            owner_name = type(self.owner).__name__ if self.owner is not None else "<none>"
            invoke_event_handler(
                callback,
                focused,
                source,
                error_key="focusable_focus_change",
                error_msg="focusable() on_focus_change raised",
                owner_name=owner_name,
            )
        if not focused and self._awaiting_blur:
            self._awaiting_blur = False
            node = self._focus_node()
            if node is not None:
                node.remove_focus_change_listener(self._forward_focus_change)

    def _forward_key(self, key: str, modifier_keys: int) -> bool:
        handler = self._key
        return bool(handler(key, modifier_keys)) if handler is not None else False

    def _forward_key_up(self, key: str, modifier_keys: int) -> bool:
        handler = self._key_up
        return bool(handler(key, modifier_keys)) if handler is not None else False


class FocusableModifier(ModifierElement):
    """Element that ``focusable()`` builds."""

    def __init__(
        self,
        enabled: bool = True,
        on_focus_change: Optional[FocusChangeCallback] = None,
        on_key: Optional[KeyHandler] = None,
        on_key_up: Optional[KeyHandler] = None,
    ) -> None:
        self.enabled = enabled
        self.on_focus_change = on_focus_change
        self.on_key = on_key
        self.on_key_up = on_key_up

    def apply(self, widget: Widget) -> Widget:
        if not self.enabled:
            return widget

        # A widget that takes focus itself, or delegates focus to an inner
        # child (such as TextField -> EditableText), exposes its focus target.
        target: Optional[InteractionHostMixin] = (
            widget.focus_target() if isinstance(widget, InteractionHostMixin) else None
        )
        region: InteractionHostMixin
        if target is not None:
            region = target
        else:
            wrapper = ensure_interaction_region(widget)
            region, widget = wrapper, wrapper

        if region.get_node(FocusNode) is None:
            region.add_node(FocusNode())

        handlers = region.get_node(_FocusableHandlers)
        if not isinstance(handlers, _FocusableHandlers):
            handlers = _FocusableHandlers()
            region.add_node(handlers)
            mount_host = region if isinstance(region, Widget) else widget
            mount_host.add_mount_callback(handlers.on_host_mount)
            mount_host.add_unmount_callback(handlers.on_host_unmount)
        handlers.take(self.on_focus_change, self.on_key, self.on_key_up)
        handlers.install()
        return widget


def focusable(
    enabled: bool = True,
    on_focus_change: Optional[FocusChangeCallback] = None,
    on_key: Optional[KeyHandler] = None,
    on_key_up: Optional[KeyHandler] = None,
) -> FocusableModifier:
    """Make the widget take keyboard focus and hear its focus and keys.

    A widget that already takes focus itself, such as a ``Clickable`` or a
    button, is changed in place and stays one Tab stop: its own focus and
    key handling runs first, these handlers after it. Any other widget is
    wrapped in an ``InteractionRegion`` with its sizing; an
    ``InteractionRegion`` is reused. Applied again to the same widget, each
    handler given replaces the one of its kind an earlier ``focusable()``
    gave.

    Args:
        enabled: Whether the widget is focusable. ``False`` leaves the widget
                as it is.
        on_focus_change: Callback invoked as ``on_focus_change(focused, source)``
                when focus state changes.
        on_key: Callback invoked as ``on_key(key, modifier_keys)`` when a key is
                pressed while focused. ``modifier_keys`` is a bitmask of the held
                modifier keys (``MOD_SHIFT``, ``MOD_CTRL``, ...). Return True to
                stop propagation (bubbling). A key the widget's own handling
                consumes, such as Space on a button, does not reach it.
        on_key_up: Callback invoked as ``on_key_up(key, modifier_keys)`` when a
                key is released while focused. Bubbles to ancestor focusables and
                stops on a truthy return, exactly like ``on_key``.

    Returns:
        The modifier to apply.
    """
    return FocusableModifier(enabled, on_focus_change, on_key, on_key_up)
