"""A menu assigned to a window opened without one: the warning, and where it stays silent."""

from __future__ import annotations

import logging
from typing import List

import pytest

from nuiitivet.layout.column import Column
from nuiitivet.material.text import Text
from nuiitivet.menubar.model import MenuBar
from nuiitivet.menubar.nsmenu import NSMenuBridge
from nuiitivet.menubar.slots import MenuBarArea
from nuiitivet.menus.model import MenuEntry
from nuiitivet.runtime.window import Window
from nuiitivet.widgeting.widget import ComposableWidget, Widget

_WARNING = "no MenuBarArea is mounted"


def _model(label: str = "Edit") -> MenuBar:
    return MenuBar([MenuEntry(label, submenu=[MenuEntry("Undo", on_select=lambda: None)])])


@pytest.fixture
def no_native_bar(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stand in for Windows and Linux: no macOS global bar takes the model."""
    monkeypatch.setattr(NSMenuBridge, "is_supported", staticmethod(lambda: False))


def _warnings(caplog: pytest.LogCaptureFixture) -> List[str]:
    return [message for message in caplog.messages if _WARNING in message]


class _AssignsOnMount(ComposableWidget):
    """Assigns the window's menu in on_mount, as an app whose menu binds to the root's state does."""

    def __init__(self, *, area: bool = False, assign_before_super: bool = False) -> None:
        super().__init__(width="wt", height="wt")
        self._area = area
        self._assign_before_super = assign_before_super

    def on_mount(self) -> None:
        if self._assign_before_super:
            Window.of(self).menu = _model()
        super().on_mount()
        if not self._assign_before_super:
            Window.of(self).menu = _model()

    def build(self) -> Widget:
        children: List[Widget] = [Text("content")]
        if self._area:
            children.insert(0, MenuBarArea())
        return Column(children=children)


@pytest.mark.usefixtures("no_native_bar")
def test_late_menu_with_no_slot_warns_and_is_not_drawn(nuiitivet_app, caplog: pytest.LogCaptureFixture) -> None:
    app = nuiitivet_app(Text("content"), size=(800, 600))
    with caplog.at_level(logging.WARNING):
        app.window.menu = _model()
        app.settle()
    assert len(_warnings(caplog)) == 1
    assert app.query(label="Edit") is None


@pytest.mark.usefixtures("no_native_bar")
def test_menu_assigned_in_on_mount_warns_once_the_tree_is_mounted(
    nuiitivet_app, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        app = nuiitivet_app(_AssignsOnMount(), size=(800, 600))
    assert len(_warnings(caplog)) == 1
    assert app.query(label="Edit") is None


@pytest.mark.usefixtures("no_native_bar")
@pytest.mark.parametrize("assign_before_super", [False, True])
def test_menu_assigned_in_on_mount_with_an_area_does_not_warn(
    nuiitivet_app, caplog: pytest.LogCaptureFixture, assign_before_super: bool
) -> None:
    # Assigned before super().on_mount(), the menu lands before the area mounts.
    with caplog.at_level(logging.WARNING):
        app = nuiitivet_app(_AssignsOnMount(area=True, assign_before_super=assign_before_super), size=(800, 600))
    assert _warnings(caplog) == []
    assert app.get(label="Edit") is not None


@pytest.mark.usefixtures("no_native_bar")
def test_menu_assigned_by_a_pushed_screen_before_its_area_mounts_does_not_warn(
    nuiitivet_app, caplog: pytest.LogCaptureFixture
) -> None:
    app = nuiitivet_app(Text("home"), size=(800, 600))
    with caplog.at_level(logging.WARNING):
        app.window.navigator.push(_AssignsOnMount(area=True, assign_before_super=True))
        app.settle()
    assert _warnings(caplog) == []
    assert app.get(label="Edit") is not None


@pytest.mark.usefixtures("no_native_bar")
def test_late_menu_with_a_mounted_area_does_not_warn(nuiitivet_app, caplog: pytest.LogCaptureFixture) -> None:
    app = nuiitivet_app(Column(children=[MenuBarArea(), Text("content")]), size=(800, 600))
    with caplog.at_level(logging.WARNING):
        app.window.menu = _model()
        app.settle()
    assert _warnings(caplog) == []
    assert app.get(label="Edit") is not None


@pytest.mark.usefixtures("no_native_bar")
def test_replacing_a_menu_given_at_construction_does_not_warn(
    nuiitivet_app, caplog: pytest.LogCaptureFixture
) -> None:
    app = nuiitivet_app(Text("content"), size=(800, 600), menu=_model("File"))
    with caplog.at_level(logging.WARNING):
        app.window.menu = None
        app.window.menu = _model()
        app.settle()
    assert _warnings(caplog) == []
    assert app.get(label="Edit") is not None


@pytest.mark.usefixtures("no_native_bar")
def test_assigning_none_does_not_warn(nuiitivet_app, caplog: pytest.LogCaptureFixture) -> None:
    app = nuiitivet_app(Text("content"), size=(800, 600))
    with caplog.at_level(logging.WARNING):
        app.window.menu = None
        app.settle()
    assert _warnings(caplog) == []


@pytest.mark.usefixtures("no_native_bar")
def test_menu_assigned_before_a_window_opens_gets_the_default_slot(
    nuiitivet_app, caplog: pytest.LogCaptureFixture
) -> None:
    app = nuiitivet_app(Text("main"), size=(800, 600))
    second = Window(content=Text("second"), width=400, height=300)
    second._attach_app(app.app)
    try:
        with caplog.at_level(logging.WARNING):
            second.menu = _model()
            second.open()
            app.settle()
        assert _warnings(caplog) == []
        assert second._menubar_controller.active_slot() is not None
    finally:
        second.close()


@pytest.mark.usefixtures("no_native_bar")
def test_each_window_with_a_late_menu_warns(nuiitivet_app, caplog: pytest.LogCaptureFixture) -> None:
    app = nuiitivet_app(Text("main"), size=(800, 600))
    second = Window(content=Text("second"), width=400, height=300, title="Second")
    second._attach_app(app.app)
    second.open()
    try:
        with caplog.at_level(logging.WARNING):
            app.window.menu = _model()
            second.menu = _model()
            app.settle()
        warnings = _warnings(caplog)
        assert len(warnings) == 2
        assert any("'Second'" in message for message in warnings)
    finally:
        second.close()


@pytest.mark.usefixtures("no_native_bar")
def test_a_window_closed_before_the_check_does_not_warn(nuiitivet_app, caplog: pytest.LogCaptureFixture) -> None:
    app = nuiitivet_app(Text("main"), size=(800, 600))
    second = Window(content=Text("second"), width=400, height=300)
    second._attach_app(app.app)
    second.open()
    with caplog.at_level(logging.WARNING):
        second.menu = _model()
        second.close()
        app.settle()
    assert _warnings(caplog) == []


def test_late_menu_does_not_warn_where_the_macos_global_bar_shows_it(
    monkeypatch: pytest.MonkeyPatch, nuiitivet_app, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(NSMenuBridge, "is_supported", staticmethod(lambda: True))
    app = nuiitivet_app(Text("content"), size=(800, 600))
    with caplog.at_level(logging.WARNING):
        app.window.menu = _model()
        app.settle()
    assert _warnings(caplog) == []
