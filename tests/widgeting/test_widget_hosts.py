from nuiitivet.input.pointer import PointerEvent
from nuiitivet.widgeting.widget import Widget


class DummyWidget(Widget):

    def build(self):  # pragma: no cover - builder host not exercised here
        return self


def test_scroll_hooks_run_before_pointer_hooks():
    widget = DummyWidget()
    order = []

    def scroll_hook(event):
        order.append(("scroll", event.type))
        return False

    def pointer_hook(event):
        order.append(("pointer", event.type))
        return False

    widget.register_input_hook("scroll", scroll_hook)
    widget.register_input_hook("pointer", pointer_hook)

    event = PointerEvent.scroll_event(1, 0, 0, 0.0, -1.0)
    widget.dispatch_pointer_event(event)

    assert order[0][0] == "scroll"
    assert order[1][0] == "pointer"
