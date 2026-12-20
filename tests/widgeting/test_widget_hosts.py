from nuiitivet.input.pointer import PointerEvent
from nuiitivet.widgeting.widget import Widget


class DummyWidget(Widget):

    def __init__(self) -> None:
        super().__init__()
        self.order: list[str] = []

    def build(self):  # pragma: no cover - builder host not exercised here
        return self

    def on_scroll_event(self, event: PointerEvent) -> bool:
        self.order.append("scroll")
        return False

    def on_pointer_event(self, event: PointerEvent) -> bool:
        self.order.append("pointer")
        return False


def test_scroll_handler_runs_before_pointer_handler():
    widget = DummyWidget()

    event = PointerEvent.scroll_event(1, 0, 0, 0.0, -1.0)
    widget.dispatch_pointer_event(event)

    assert widget.order == ["scroll", "pointer"]
