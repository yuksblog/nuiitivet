"""Tests for the TrayIcon model: validation, install wiring, activation.

Platform bridges (Cocoa, Win32, StatusNotifierItem) are substituted; what is under test is the
model contract every platform shares — the ``installed`` State, the
never-crash install policy, and the activation path.
"""

from __future__ import annotations

import logging
from typing import Any, List

import pytest

from nuiitivet.menus import MenuEntry
from nuiitivet.observable import State
from nuiitivet.platform.tray import TrayIcon
from nuiitivet.runtime.app import App
from nuiitivet.runtime.window import Window
from nuiitivet.widgeting.widget import Widget
from tests.helpers.two_writes import TwoWrites


class _Root(Widget):
    pass


def _app(**kwargs: Any) -> App:
    return App(Window(content=_Root()), **kwargs)


class _FakeBridge:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls: List[str] = []

    def install(self) -> None:
        self.calls.append("install")
        if self.fail:
            raise RuntimeError("no tray host")

    def uninstall(self) -> None:
        self.calls.append("uninstall")


def _wire(monkeypatch: pytest.MonkeyPatch, bridge: _FakeBridge) -> None:
    monkeypatch.setattr(TrayIcon, "_create_bridge", lambda self: bridge)


# ---- Model validation ------------------------------------------------------


def test_menu_rejects_non_items() -> None:
    with pytest.raises(TypeError):
        TrayIcon(menu=["Open"])  # type: ignore[list-item]
    with pytest.raises(TypeError):
        TrayIcon(menu=State(["Open"]))  # type: ignore[list-item]


def test_menu_reads_the_state() -> None:
    first, second = MenuEntry("a", on_select=lambda: None), MenuEntry("b", on_select=lambda: None)
    entries = State([first])
    tray = TrayIcon(menu=entries)
    assert tray.menu == (first,)

    entries.value = [first, second]
    assert tray.menu == (first, second)


def test_dock_visibility_validated() -> None:
    for value in ("always", "auto", "never"):
        assert TrayIcon(dock_visibility=value).dock_visibility == value
    with pytest.raises(ValueError):
        TrayIcon(dock_visibility="sometimes")


def test_defaults() -> None:
    tray = TrayIcon()
    assert tray.menu == ()
    assert tray.icon_path is None
    assert tray.dock_visibility == "always"
    assert tray.installed.value is False


def test_app_rejects_non_tray() -> None:
    with pytest.raises(TypeError):
        _app(tray=object())  # type: ignore[arg-type]


# ---- Install wiring --------------------------------------------------------


def test_install_and_uninstall_flip_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    bridge = _FakeBridge()
    _wire(monkeypatch, bridge)
    tray = TrayIcon()
    app = _app(tray=tray)
    assert app.tray is tray

    app._install_tray()
    assert tray.installed.value is True
    app._install_tray()  # second install is a no-op
    assert bridge.calls == ["install"]

    app._uninstall_tray()
    assert tray.installed.value is False
    assert bridge.calls == ["install", "uninstall"]


def test_install_failure_never_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    _wire(monkeypatch, _FakeBridge(fail=True))
    tray = TrayIcon()
    app = _app(tray=tray)
    app._install_tray()  # must not propagate
    assert tray.installed.value is False
    app._uninstall_tray()  # nothing installed; still a no-op
    assert tray.installed.value is False


def test_failed_install_uninstalls_what_it_left(monkeypatch: pytest.MonkeyPatch) -> None:
    bridge = _FakeBridge(fail=True)
    _wire(monkeypatch, bridge)
    tray = TrayIcon()
    tray._install(_app())
    assert bridge.calls == ["install", "uninstall"]

    # The next install builds a fresh bridge.
    retry = _FakeBridge()
    _wire(monkeypatch, retry)
    tray._install(_app())
    assert retry.calls == ["install"]
    assert tray.installed.value is True


def test_host_reports_flip_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    bridge = _FakeBridge()
    _wire(monkeypatch, bridge)
    tray = TrayIcon()
    tray._install(_app())

    tray._set_showing(bridge, False)
    assert tray.installed.value is False
    tray._set_showing(bridge, True)
    assert tray.installed.value is True

    # A report from a bridge that is no longer installed changes nothing.
    tray._set_showing(_FakeBridge(), False)
    assert tray.installed.value is True
    tray._uninstall()
    tray._set_showing(bridge, True)
    assert tray.installed.value is False


def test_app_without_tray_hooks_are_noops() -> None:
    app = _app()
    assert app.tray is None
    app._install_tray()
    app._uninstall_tray()


# ---- Activation ------------------------------------------------------------


def _installed_tray(
    monkeypatch: pytest.MonkeyPatch, app: App, **tray_kwargs: Any
) -> TrayIcon:
    tray = TrayIcon(**tray_kwargs)
    _wire(monkeypatch, _FakeBridge())
    tray._install(app)
    return tray


def test_activate_toggles_checked(monkeypatch: pytest.MonkeyPatch) -> None:
    tray = _installed_tray(monkeypatch, _app())
    checked = State(False)
    item = MenuEntry("Wrap", on_select=lambda: None, checked=checked)
    tray._activate_item(item)
    assert checked.value is True


def test_activate_selects_a_radio_option(monkeypatch: pytest.MonkeyPatch) -> None:
    tray = _installed_tray(monkeypatch, _app())
    size = State("small")
    large = MenuEntry("Large", group=size, option="large")
    tray._activate_item(large)
    tray._activate_item(large)
    assert size.value == "large"


def test_activate_runs_on_select(monkeypatch: pytest.MonkeyPatch) -> None:
    tray = _installed_tray(monkeypatch, _app())
    record: List[str] = []
    tray._activate_item(MenuEntry("Open", on_select=lambda: record.append("open")))
    assert record == ["open"]


@pytest.mark.parametrize("off", ["item", "submenu"])
def test_an_entry_disabled_while_the_menu_is_open_does_not_run(monkeypatch: pytest.MonkeyPatch, off: str) -> None:
    tray = _installed_tray(monkeypatch, _app())
    record: List[str] = []
    able = {"item": State(True), "submenu": State(True)}
    item = MenuEntry("Open", on_select=lambda: record.append("open"), enabled=able["item"])
    more = MenuEntry("More", submenu=[item], enabled=able["submenu"])
    tray._activate_item(item, (more,))
    able[off].value = False
    tray._activate_item(item, (more,))
    assert record == ["open"]


def test_activate_quit_exits_the_app(monkeypatch: pytest.MonkeyPatch) -> None:
    app = _app()
    exits: List[int] = []
    monkeypatch.setattr(app, "exit", lambda exit_code=0: exits.append(exit_code))
    tray = _installed_tray(monkeypatch, app)
    tray._activate_item(MenuEntry.quit())
    assert exits == [0]


def test_activate_window_scoped_role_is_ignored(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    app = _app()
    exits: List[int] = []
    monkeypatch.setattr(app, "exit", lambda exit_code=0: exits.append(exit_code))
    tray = _installed_tray(monkeypatch, app)
    with caplog.at_level(logging.WARNING):
        tray._activate_item(MenuEntry.minimize())
    assert exits == []
    assert any("tray menu" in message for message in caplog.messages)


def test_fire_activate(monkeypatch: pytest.MonkeyPatch) -> None:
    record: List[str] = []
    tray = _installed_tray(monkeypatch, _app(), on_activate=lambda: record.append("hit"))
    tray._fire_activate()
    assert record == ["hit"]

    silent = _installed_tray(monkeypatch, _app())
    silent._fire_activate()  # no handler; a no-op


def test_a_tray_menu_entry_writes_in_one_batch(monkeypatch: pytest.MonkeyPatch) -> None:
    two = TwoWrites()
    tray = _installed_tray(monkeypatch, _app())

    tray._activate_item(MenuEntry("Clear", on_select=two.write))

    assert two.received == [11]


def test_on_activate_writes_in_one_batch(monkeypatch: pytest.MonkeyPatch) -> None:
    two = TwoWrites()
    tray = _installed_tray(monkeypatch, _app(), on_activate=two.write)

    tray._fire_activate()

    assert two.received == [11]


@pytest.mark.nuiitivet(callback_errors="off")
def test_a_feedback_loop_in_on_select_is_logged_not_raised_into_the_os(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """The batch's flush raises on a derivation in a feedback loop; the tray's native callback must not see it."""
    source = State(0)
    echo = source.map(lambda value: value)
    keep = echo.subscribe(lambda value: setattr(source, "value", value + 1))  # writes what it reads
    tray = _installed_tray(monkeypatch, _app())

    def on_select() -> None:
        source.value = 1

    with caplog.at_level(logging.ERROR):
        tray._activate_item(MenuEntry("Loop", on_select=on_select))
    keep.dispose()

    assert any("A batch flush raised (owner=TrayIcon)" in message for message in caplog.messages)
