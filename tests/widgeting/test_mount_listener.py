"""The mount listener is called with each widget as its mount begins."""

from __future__ import annotations

from typing import Any, Iterator, List

import pytest

from nuiitivet.widgeting import widget_lifecycle
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgeting.widget_lifecycle import set_mount_listener


class _Logging(Widget):
    def __init__(self, name: str, log: List[str]) -> None:
        super().__init__()
        self.name = name
        self.log = log
        self._add_pre_mount_hook(lambda: log.append(f"{name}: hook"))

    def on_mount(self) -> None:
        self.log.append(f"{self.name}: on_mount")
        super().on_mount()

    def build(self) -> Widget:
        return self


@pytest.fixture(autouse=True)
def no_listener_is_left() -> Iterator[None]:
    yield
    set_mount_listener(None)


def test_the_listener_is_called_ahead_of_the_hooks_and_on_mount_parent_first() -> None:
    log: List[str] = []
    parent, child = _Logging("parent", log), _Logging("child", log)
    parent.add_child(child)

    def listen(widget: Any) -> None:
        log.append(f"{widget.name}: listener, mounted={widget._mounted}")

    set_mount_listener(listen)

    parent.mount("app")

    assert log == [
        "parent: listener, mounted=False",
        "parent: hook",
        "parent: on_mount",
        "child: listener, mounted=False",
        "child: hook",
        "child: on_mount",
    ]


def test_a_widget_already_mounted_is_not_given_to_the_listener_again() -> None:
    log: List[str] = []
    widget = _Logging("widget", log)
    widget.mount("app")
    seen: List[Any] = []
    set_mount_listener(seen.append)

    widget.mount("app")

    assert seen == []


@pytest.mark.nuiitivet(callback_errors="off")
def test_a_listener_that_raises_does_not_stop_the_mount() -> None:
    log: List[str] = []
    widget = _Logging("widget", log)

    def raises(mounting: Any) -> None:
        raise RuntimeError("the listener raised")

    set_mount_listener(raises)

    widget.mount("app")

    assert log == ["widget: hook", "widget: on_mount"]


def test_setting_a_listener_returns_the_one_it_replaces() -> None:
    def first(widget: Any) -> None:
        pass

    assert set_mount_listener(first) is None
    assert set_mount_listener(None) is first
    assert widget_lifecycle._mount_listener is None
