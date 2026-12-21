"""macOS-only integration tests for the NSMenu bridge's Cocoa layer.

Skipped everywhere but darwin (CI is Linux); they run in the local suite.
The AppKit action path regressed silently once — the action target's ctypes
trampolines were collected, and the resulting failure inside the callback is
swallowed by ctypes ("Exception ignored"), so a click just does nothing —
hence a test that drives the real ``sendAction:to:from:`` dispatch.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Any, List

import pytest

from nuiitivet.layout.column import Column
from nuiitivet.material.text import Text
from nuiitivet.menubar.model import MenuBar
from nuiitivet.menus import MenuEntry
from nuiitivet.modifiers.on_intent import on_intent
from nuiitivet.modifiers.visible import visible
from nuiitivet.observable import State

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="NSMenu bridge is macOS-only")


def test_appkit_send_action_reaches_on_select(nuiitivet_app) -> None:
    record: List[str] = []
    checked = State(False)
    model = MenuBar(
        [
            MenuEntry(
                "File",
                submenu=[
                    MenuEntry("Open", on_select=lambda: record.append("open"), shortcut="Accel+O"),
                    MenuEntry("Wrap", on_select=lambda: record.append("wrap"), checked=checked),
                ],
            )
        ]
    )
    app = nuiitivet_app(Text("content"), size=(400, 300), menu=model)
    controller = app.window._menubar_controller
    controller.install_platform_bridge()
    assert controller.native

    from pyglet.libs.darwin.cocoapy import ObjCClass, get_selector

    bridge = app.app._menubar_focus_coordinator._bridge
    assert bridge is not None
    builder = bridge._builder
    assert builder is not None
    ns_items = {}
    for obj in builder._retained:
        if hasattr(obj, "tag") and obj.action() is not None:
            ns_items[int(obj.tag())] = obj
    by_label = {action.resolved_label(): tag for tag, action in enumerate(builder._actions)}

    ns_app = ObjCClass("NSApplication").sharedApplication()
    selector = get_selector("nuiitivetMenuAction:")

    assert ns_app.sendAction_to_from_(selector, builder._target, ns_items[by_label["Open"]])
    assert record == ["open"]

    assert ns_app.sendAction_to_from_(selector, builder._target, ns_items[by_label["Wrap"]])
    assert record == ["open", "wrap"]
    assert checked.value is True
    # Pump the clock so the scheduled NSMenuItem state sync runs; it must
    # also have marked the item checked.
    app.settle()
    assert int(ns_items[by_label["Wrap"]].state()) == 1


def test_main_menu_structure_matches_plan(nuiitivet_app) -> None:
    model = MenuBar(
        [
            MenuEntry(
                "File",
                submenu=[
                    MenuEntry("Open", on_select=lambda: None),
                    MenuEntry.separator(),
                    MenuEntry.quit(),
                ],
            ),
            MenuEntry("Edit", submenu=[MenuEntry("Undo", on_select=lambda: None)]),
        ]
    )
    app = nuiitivet_app(Text("content"), size=(400, 300), menu=model)
    controller = app.window._menubar_controller
    controller.install_platform_bridge()

    from pyglet.libs.darwin.cocoapy import ObjCClass, cfstring_to_string

    main = ObjCClass("NSApplication").sharedApplication().mainMenu()
    titles = [
        cfstring_to_string(main.itemAtIndex_(i).title()) for i in range(int(main.numberOfItems()))
    ]
    # App menu first (holding the relocated Quit), then the author's menus.
    assert titles[1:] == ["File", "Edit"]
    file_menu = main.itemAtIndex_(1).submenu()
    # Quit left File; the trailing separator went with it.
    assert int(file_menu.numberOfItems()) == 1


def test_radio_entries_agree_with_the_in_app_bar(nuiitivet_app) -> None:
    size = State("small")
    model = MenuBar(
        [
            MenuEntry(
                "View",
                submenu=[
                    MenuEntry("Small", group=size, option="small"),
                    MenuEntry("Large", group=size, option="large"),
                ],
            )
        ]
    )
    app = nuiitivet_app(Text("content"), size=(400, 300), menu=model)
    controller = app.window._menubar_controller
    entries = model.items[0].submenu
    assert entries is not None
    controller.install_platform_bridge()
    assert controller.native

    from pyglet.libs.darwin.cocoapy import ObjCClass, get_selector

    builder = app.app._menubar_focus_coordinator._bridge._builder
    ns_items = {}
    for obj in builder._retained:
        if hasattr(obj, "tag") and obj.action() is not None:
            ns_items[builder._actions[int(obj.tag())].resolved_label()] = obj

    def ns_checked() -> list[str]:
        app.settle()
        return [label for label, item in ns_items.items() if int(item.state()) == 1]

    assert ns_checked() == ["Small"]
    ns_app = ObjCClass("NSApplication").sharedApplication()
    selector = get_selector("nuiitivetMenuAction:")
    for pick in ["Large", "Large", "Small"]:
        assert ns_app.sendAction_to_from_(selector, builder._target, ns_items[pick])
        assert size.value == pick.lower()
        # The in-app popup draws its check from the same read.
        assert [entry.label for entry in entries if entry.resolved_checked()] == [pick]
        assert ns_checked() == [pick]


@dataclass(frozen=True)
class Save:
    pass


def _save_shortcut_event() -> Any:
    from pyglet.libs.darwin.cocoapy import NSPoint, ObjCClass, get_NSString

    key_down, command = 10, 1 << 20
    make = (
        "keyEventWithType_location_modifierFlags_timestamp_windowNumber_context_"
        "characters_charactersIgnoringModifiers_isARepeat_keyCode_"
    )
    text = get_NSString("s")
    return getattr(ObjCClass("NSEvent"), make)(
        key_down, NSPoint(0, 0), command, 0.0, 0, None, text, text, False, 1
    )


def test_appkit_asks_for_the_handler_of_an_intent_entry(nuiitivet_app) -> None:
    """The handler comes, changes and goes with no State of the entry changing."""
    record: List[Save] = []
    shown, able, checked = State(False), State(True), State(False)
    model = MenuBar(
        [
            MenuEntry(
                "File",
                submenu=[
                    MenuEntry("Save", intent=Save(), shortcut="Accel+S"),
                    MenuEntry("Recent", submenu=[MenuEntry("a.txt", on_select=lambda: None)], enabled=False),
                ],
            )
        ]
    )
    content = Column(
        [
            Text("pane").modifier(
                on_intent(Save, record.append, enabled=able, checked=checked, label="Save pane")
                | visible(shown)
            )
        ]
    )
    app = nuiitivet_app(content, size=(400, 300), menu=model)
    app.window._menubar_controller.install_platform_bridge()

    from pyglet.libs.darwin.cocoapy import ObjCClass, cfstring_to_string

    main = ObjCClass("NSApplication").sharedApplication().mainMenu()
    file_menu = main.itemAtIndex_(1).submenu()
    save, recent = file_menu.itemAtIndex_(0), file_menu.itemAtIndex_(1)

    def look() -> tuple[str, bool, bool]:
        app.settle()
        file_menu.update()  # What AppKit does as the menu opens.
        assert not recent.isEnabled()
        return cfstring_to_string(save.title()), bool(save.isEnabled()), int(save.state()) == 1

    def press() -> None:
        app.settle()
        main.performKeyEquivalent_(_save_shortcut_event())

    assert look() == ("Save", False, False)
    press()
    assert record == []

    # The shortcut works with the menu not opened since the handler appeared.
    shown.value = True
    press()
    assert record == [Save()]
    assert look() == ("Save pane", True, False)

    able.value, checked.value = False, True
    press()
    assert record == [Save()]
    assert look() == ("Save pane", False, True)

    shown.value = False
    assert look() == ("Save", False, False)
    app.settle()
