# mypy: warn-unused-ignores
"""What ``bind()`` accepts and when it disposes.

The file-level ``warn-unused-ignores`` makes mypy fail if ``bind()`` ever
accepts an object without ``dispose()``: the ignore below would go unused.
"""

from __future__ import annotations

from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.box import Box


class _DummyApp:
    def invalidate(self, immediate: bool = False) -> None:
        del immediate


class _Resource:
    """A plain object with ``dispose()``: no framework base class."""

    def __init__(self) -> None:
        self.dispose_calls = 0

    def dispose(self) -> None:
        self.dispose_calls += 1


def _rejects_object_without_dispose(widget: Widget) -> None:
    widget.bind(42)  # type: ignore[arg-type]


def test_plain_object_is_disposed_once_at_unmount() -> None:
    widget = Box()
    resource = _Resource()
    widget.bind(resource)
    widget.mount(_DummyApp())

    assert resource.dispose_calls == 0
    widget.unmount()
    assert resource.dispose_calls == 1

    widget.mount(_DummyApp())
    widget.unmount()
    assert resource.dispose_calls == 1


def test_object_bound_after_unmount_waits_for_the_next_unmount() -> None:
    widget = Box()
    widget.mount(_DummyApp())
    widget.unmount()
    resource = _Resource()
    widget.bind(resource)

    widget.unmount()
    assert resource.dispose_calls == 0

    widget.mount(_DummyApp())
    widget.unmount()
    assert resource.dispose_calls == 1
