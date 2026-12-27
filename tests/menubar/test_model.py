"""Tests for the menu bar model: validation, factories, resolved reads."""

from __future__ import annotations

import sys

import pytest

from nuiitivet.input.shortcut import Shortcut
from nuiitivet.menubar.model import MenuBar
from nuiitivet.menus import MenuEntry, MenuRole
from nuiitivet.menubar.style import MenuBarStyle
from nuiitivet.observable import State
from tests.helpers.browser_host import in_browser


def test_action_item_normalizes_shortcut() -> None:
    item = MenuEntry("Open...", on_select=lambda: None, shortcut="Accel+O")
    assert isinstance(item.shortcut, Shortcut)
    assert item.shortcut.key == "o"


def test_item_requires_an_action() -> None:
    with pytest.raises(ValueError):
        MenuEntry("Nothing")


def test_submenu_excludes_action_properties() -> None:
    child = MenuEntry("Child", on_select=lambda: None)
    with pytest.raises(ValueError):
        MenuEntry("File", submenu=[child], on_select=lambda: None)
    with pytest.raises(ValueError):
        MenuEntry("File", submenu=[child], shortcut="Accel+F")
    with pytest.raises(ValueError):
        MenuEntry("File", submenu=[child], checked=State(False))


def test_separator_carries_nothing_else() -> None:
    separator = MenuEntry.separator()
    assert separator.is_separator
    with pytest.raises(ValueError):
        MenuEntry(on_select=lambda: None, _separator=True)


def test_standard_item_rejects_on_select() -> None:
    with pytest.raises(ValueError):
        MenuEntry("Quit", on_select=lambda: None, _role=MenuRole.QUIT)


def test_submenu_entries_must_be_items() -> None:
    with pytest.raises(TypeError):
        MenuEntry("File", submenu=["not an item"])  # type: ignore[list-item]


def test_quit_factory_is_platform_aware(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    quit_mac = MenuEntry.quit()
    assert quit_mac.role is MenuRole.QUIT
    assert quit_mac.resolved_label() == "Quit"
    assert quit_mac.shortcut is not None and quit_mac.shortcut.key == "q"

    monkeypatch.setattr(sys, "platform", "win32")
    quit_win = MenuEntry.quit()
    assert quit_win.resolved_label() == "Exit"
    assert quit_win.shortcut is None


@pytest.mark.parametrize(
    ("platform", "quit_label", "maximize_label"),
    [("MacIntel", "Quit", "Zoom"), ("Win32", "Exit", "Maximize")],
)
def test_standard_item_labels_in_a_browser_follow_the_host_os(
    monkeypatch: pytest.MonkeyPatch, platform: str, quit_label: str, maximize_label: str
) -> None:
    in_browser(monkeypatch, platform)

    assert MenuEntry.quit().resolved_label() == quit_label
    assert MenuEntry.maximize().resolved_label() == maximize_label


def test_a_browser_on_a_mac_gets_no_gesture_the_browser_keeps(monkeypatch: pytest.MonkeyPatch) -> None:
    in_browser(monkeypatch, "MacIntel")

    assert MenuEntry.quit().shortcut is None
    assert MenuEntry.minimize().shortcut is None


@pytest.mark.parametrize("platform", ["MacIntel", "Win32"])
def test_close_window_in_a_browser_gets_no_gesture_the_browser_keeps(
    monkeypatch: pytest.MonkeyPatch, platform: str
) -> None:
    in_browser(monkeypatch, platform)

    assert MenuEntry.close_window().shortcut is None
    assert MenuEntry.close_window(shortcut="Accel+W").shortcut is None
    assert MenuEntry.close_window(shortcut=" primary + w ").shortcut is None
    assert MenuEntry.close_window(shortcut=Shortcut.parse("Accel+W")).shortcut is None
    assert MenuEntry.close_window(shortcut=None).shortcut is None
    assert MenuEntry.close_window(shortcut="Accel+Shift+X").shortcut == Shortcut.parse("Accel+Shift+X")
    assert MenuEntry.close_window(shortcut="Accel+Shift+W").shortcut == Shortcut.parse("Accel+Shift+W")


@pytest.mark.parametrize(
    ("platform", "kept_by_the_browser", "free"),
    [("MacIntel", "Cmd+W", "Ctrl+W"), ("Win32", "Ctrl+W", "Meta+W")],
)
def test_close_window_in_a_browser_compares_the_keys_pressed(
    monkeypatch: pytest.MonkeyPatch, platform: str, kept_by_the_browser: str, free: str
) -> None:
    in_browser(monkeypatch, platform)

    assert MenuEntry.close_window(shortcut=kept_by_the_browser).shortcut is None
    assert MenuEntry.close_window(shortcut=free).shortcut == Shortcut.parse(free)


@pytest.mark.parametrize("platform", ["darwin", "win32", "linux"])
def test_close_window_on_the_desktop_gets_the_gesture_as_written(
    monkeypatch: pytest.MonkeyPatch, platform: str
) -> None:
    monkeypatch.setattr(sys, "platform", platform)

    assert MenuEntry.close_window().shortcut == Shortcut.parse("Accel+W")
    assert MenuEntry.close_window(shortcut="Accel+W").shortcut == Shortcut.parse("Accel+W")
    assert MenuEntry.close_window(shortcut="Accel+Shift+X").shortcut == Shortcut.parse("Accel+Shift+X")
    assert MenuEntry.close_window(shortcut=None).shortcut is None


def test_an_entry_of_the_app_keeps_its_gesture_in_a_browser(monkeypatch: pytest.MonkeyPatch) -> None:
    in_browser(monkeypatch, "MacIntel")

    entry = MenuEntry("Close Tab", on_select=lambda: None, shortcut="Accel+W")

    assert entry.shortcut == Shortcut.parse("Accel+W")


def test_the_macos_desktop_gets_the_minimize_gesture(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")

    minimize_entry = MenuEntry.minimize()

    assert minimize_entry.shortcut is not None and minimize_entry.shortcut.key == "m"


def test_standard_factories_set_roles() -> None:
    assert MenuEntry.close_window().role is MenuRole.CLOSE_WINDOW
    assert MenuEntry.minimize().role is MenuRole.MINIMIZE
    assert MenuEntry.maximize().role is MenuRole.MAXIMIZE
    assert MenuEntry.restore().role is MenuRole.RESTORE
    assert MenuEntry.full_screen().role is MenuRole.FULL_SCREEN


def test_resolved_reads_follow_states() -> None:
    label = State("Save")
    enabled = State(False)
    item = MenuEntry(label, on_select=lambda: None, enabled=enabled)
    assert item.resolved_label() == "Save"
    assert item.resolved_enabled() is False
    label.value = "Save All"
    enabled.value = True
    assert item.resolved_label() == "Save All"
    assert item.resolved_enabled() is True


def test_menu_bar_validates_items_and_keeps_style() -> None:
    style = MenuBarStyle(bar_height=40)
    bar = MenuBar([MenuEntry("File", submenu=[MenuEntry.quit()])], style=style)
    assert bar.style is style
    with pytest.raises(TypeError):
        MenuBar(["File"])  # type: ignore[list-item]


def test_submenu_and_separator_reject_a_group() -> None:
    child = MenuEntry("Child", on_select=lambda: None)
    with pytest.raises(ValueError):
        MenuEntry("File", submenu=[child], group=State("a"), option="a")
    with pytest.raises(ValueError):
        MenuEntry(group=State("a"), option="a", _separator=True)


def test_radio_entry_takes_group_and_option_together() -> None:
    with pytest.raises(ValueError):
        MenuEntry("Small", group=State("small"))
    with pytest.raises(ValueError):
        MenuEntry("Small", on_select=lambda: None, option="small")


def test_radio_entry_is_not_also_a_check_box() -> None:
    with pytest.raises(ValueError):
        MenuEntry("Small", group=State("small"), option="small", checked=State(False))


def test_radio_group_must_be_a_state() -> None:
    with pytest.raises(TypeError):
        MenuEntry("Small", group="small", option="small")  # type: ignore[arg-type]


def test_radio_entry_needs_no_on_select() -> None:
    entry = MenuEntry("Small", group=State("small"), option="small")
    assert entry.on_select is None
    assert entry.is_checkable


def test_radio_entry_is_checked_while_the_group_holds_its_option() -> None:
    size = State("small")
    small = MenuEntry("Small", group=size, option="small")
    large = MenuEntry("Large", group=size, option="large")
    assert (small.resolved_checked(), large.resolved_checked()) == (True, False)
    size.value = "large"
    assert (small.resolved_checked(), large.resolved_checked()) == (False, True)


def test_radio_option_may_be_none() -> None:
    size: State[str | None] = State(None)
    auto = MenuEntry("Automatic", group=size, option=None)
    assert auto.resolved_checked() is True


def test_apply_check_writes_the_option_and_keeps_it() -> None:
    size = State("small")
    large = MenuEntry("Large", group=size, option="large")
    large.apply_check()
    assert size.value == "large"
    large.apply_check()
    assert size.value == "large"
    assert large.resolved_checked() is True


def test_apply_check_leaves_a_read_only_group_alone() -> None:
    size = State("small")
    is_large = MenuEntry("Large", group=size.map(lambda v: v), option="large", on_select=lambda: None)
    is_large.apply_check()
    assert size.value == "small"


def test_apply_check_toggles_a_check_box() -> None:
    wrap = State(False)
    entry = MenuEntry("Wrap", on_select=lambda: None, checked=wrap)
    entry.apply_check()
    assert wrap.value is True
    entry.apply_check()
    assert wrap.value is False


def test_live_states_list_the_states_that_change_rendering() -> None:
    label = State("Small")
    size = State("small")
    radio = MenuEntry(label, group=size, option="small", enabled=True)
    assert radio.live_states() == (label, size)
    wrap = State(False)
    check = MenuEntry("Wrap", on_select=lambda: None, checked=wrap)
    assert check.live_states() == (wrap,)
    assert MenuEntry("Open", on_select=lambda: None).is_checkable is False


def test_radio_entry_on_a_read_only_group_needs_on_select() -> None:
    size = State("small")
    with pytest.raises(ValueError):
        MenuEntry("Large", group=size.map(lambda v: v), option="large")


def test_option_reads_none_off_a_radio_entry() -> None:
    assert MenuEntry("Open", on_select=lambda: None).option is None


def test_tree_live_states_lists_a_shared_group_once() -> None:
    size = State("small")
    label = State("More")
    entries = [
        MenuEntry("Small", group=size, option="small"),
        MenuEntry(label, submenu=[MenuEntry("Large", group=size, option="large")]),
    ]
    assert MenuEntry.tree_live_states(entries) == (size, label)
