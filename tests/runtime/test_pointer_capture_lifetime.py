"""No pointer capture outlives the mount of its widget."""

from typing import Any, Optional

from nuiitivet.input.pointer import PointerEvent, PointerEventType
from nuiitivet.runtime import app_events
from nuiitivet.runtime.pointer import PointerCaptureManager
from nuiitivet.widgeting.widget import Widget


class _App:
    def __init__(self) -> None:
        self.root: Optional[Any] = None
        self._last_hover_target: Optional[Widget] = None
        self._pointer_capture_manager = PointerCaptureManager()

    def invalidate(self, immediate: bool = False) -> None:
        pass


class _Root:
    def __init__(self, widget: Widget) -> None:
        self.widget = widget

    def hit_test(self, x: int, y: int) -> Widget:
        return self.widget


class _UnmountsOnPress(Widget):
    def on_pointer_event(self, event: PointerEvent) -> bool:
        if event.type is PointerEventType.PRESS:
            self.unmount()
        return True


def test_press_handler_that_unmounts_its_widget_keeps_no_capture() -> None:
    app = _App()
    widget = _UnmountsOnPress()
    widget.mount(app)
    app.root = _Root(widget)

    app_events.dispatch_mouse_press(app, 5, 5)

    assert app._pointer_capture_manager.owner_of(1) is None


def test_capture_from_an_unmount_hook_does_not_stick() -> None:
    app = _App()
    widget = Widget()
    widget.mount(app)
    event = PointerEvent.mouse_event(7, PointerEventType.PRESS, 0, 0)
    captured: list[bool] = []
    widget._add_unmount_hook(lambda: captured.append(widget.capture_pointer(event)))

    widget.unmount()

    assert captured == [False]
    assert app._pointer_capture_manager.owner_of(7) is None
