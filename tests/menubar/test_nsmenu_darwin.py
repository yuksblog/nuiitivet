"""macOS-only integration tests for the NSMenu bridge's Cocoa layer.

Skipped everywhere but darwin (CI is Linux); they run in the local suite.
The AppKit action path regressed silently once — the action target's ctypes
trampolines were collected, and the resulting failure inside the callback is
swallowed by ctypes ("Exception ignored"), so a click just does nothing —
hence a test that drives the real ``sendAction:to:from:`` dispatch.
"""

from __future__ import annotations

import gc
import sys
import weakref
from dataclasses import dataclass
from typing import Any, Iterator, List

import pytest

from nuiitivet.layout.column import Column
from nuiitivet.material.text import Text
from nuiitivet.menubar.model import MenuBar
from nuiitivet.menus import MenuEntry
from nuiitivet.modifiers.on_intent import on_intent
from nuiitivet.modifiers.visible import visible
from nuiitivet.observable import State
from nuiitivet.runtime.window import Window
from nuiitivet.widgets.editable_text import EditableText
from nuiitivet.widgets.interaction import FocusNode

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="NSMenu bridge is macOS-only")


@pytest.fixture(autouse=True)
def _no_alert_sound() -> Iterator[None]:
    """Mute ``NSBeep`` in this process while a test runs.

    AppKit beeps when a shortcut matches a disabled item, as in any Mac app, and
    the tests press such shortcuts to show they do not fire. The selectors are
    private; without them the tests beep but still pass.
    """
    from pyglet.libs.darwin.cocoapy import ObjCClass, get_selector

    sound = ObjCClass("NSSound")
    if not all(sound.respondsToSelector_(get_selector(name)) for name in ("_alertType", "_setAlertType:")):
        yield
        return
    before = sound._alertType()
    sound._setAlertType_(0)
    yield
    sound._setAlertType_(before)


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
    ns_app = ObjCClass("NSApplication").sharedApplication()
    file_menu = ns_app.mainMenu().itemAtIndex_(1).submenu()
    ns_items = {"Open": file_menu.itemAtIndex_(0), "Wrap": file_menu.itemAtIndex_(1)}
    selector = get_selector("nuiitivetMenuAction:")

    assert ns_app.sendAction_to_from_(selector, builder._target, ns_items["Open"])
    assert record == ["open"]

    assert ns_app.sendAction_to_from_(selector, builder._target, ns_items["Wrap"])
    assert record == ["open", "wrap"]
    assert checked.value is True
    # Pump the clock so the scheduled NSMenuItem state sync runs; it must
    # also have marked the item checked.
    app.settle()
    assert int(ns_items["Wrap"].state()) == 1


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
    entries = model.resolved_items()[0].resolved_submenu()
    controller.install_platform_bridge()
    assert controller.native

    from pyglet.libs.darwin.cocoapy import ObjCClass, get_selector

    builder = app.app._menubar_focus_coordinator._bridge._builder
    ns_app = ObjCClass("NSApplication").sharedApplication()
    view_menu = ns_app.mainMenu().itemAtIndex_(1).submenu()
    ns_items = {
        entry.resolved_label(): view_menu.itemWithTag_(tag)
        for tag, (entry, _level) in builder._actions.items()
        if entry in entries
    }

    def ns_checked() -> list[str]:
        app.settle()
        return [label for label, item in ns_items.items() if int(item.state()) == 1]

    assert ns_checked() == ["Small"]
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


def _main_menu() -> Any:
    from pyglet.libs.darwin.cocoapy import ObjCClass

    return ObjCClass("NSApplication").sharedApplication().mainMenu()


def _titles(ns_menu: Any) -> List[str]:
    from pyglet.libs.darwin.cocoapy import cfstring_to_string

    return [cfstring_to_string(ns_menu.itemAtIndex_(i).title()) for i in range(int(ns_menu.numberOfItems()))]


def _entry(label: str, record: List[str], **kwargs: Any) -> MenuEntry:
    return MenuEntry(label, on_select=lambda: record.append(label), **kwargs)


@pytest.mark.parametrize("asks", [False, True], ids=["plain", "with an intent entry"])
def test_a_submenu_follows_its_state(nuiitivet_app, asks: bool) -> None:
    """The items, the shortcuts, and the grey of an empty submenu; also where AppKit asks before use."""
    record: List[str] = []
    entries: State[List[MenuEntry]] = State([])
    others = [MenuEntry("Save", intent=Save())] if asks else []
    model = MenuBar([MenuEntry("File", submenu=[MenuEntry("Recent", submenu=entries), *others])])
    app = nuiitivet_app(Text("content"), size=(400, 300), menu=model)
    app.window._menubar_controller.install_platform_bridge()
    file_menu = _main_menu().itemAtIndex_(1).submenu()
    recent = file_menu.itemAtIndex_(0)

    def look() -> tuple[bool, List[str]]:
        app.settle()
        file_menu.update()  # What AppKit does as the menu opens.
        return bool(recent.isEnabled()), _titles(recent.submenu())

    assert look() == (False, [])

    entries.value = [_entry("a", record), _entry("b", record, shortcut="Accel+S")]
    assert look() == (True, ["a", "b"])
    recent.submenu().performActionForItemAtIndex_(0)
    _main_menu().performKeyEquivalent_(_save_shortcut_event())
    app.settle()
    assert record == ["a", "b"]

    entries.value = [_entry("a", record)]
    assert look() == (True, ["a"])
    _main_menu().performKeyEquivalent_(_save_shortcut_event())
    app.settle()
    assert record == ["a", "b"]

    entries.value = []
    assert look() == (False, [])
    app.settle()


def test_the_main_menu_follows_the_state_of_the_bar(nuiitivet_app) -> None:
    record: List[str] = []
    file = MenuEntry("File", submenu=[_entry("Open", record)])
    names = State(["a"])
    recent = MenuEntry("Recent", submenu=names.map(lambda now: [_entry(name, record) for name in now]))
    items = State([file])
    app = nuiitivet_app(Text("content"), size=(400, 300), menu=MenuBar(items))
    app.window._menubar_controller.install_platform_bridge()

    items.value = [recent, file]
    app.settle()
    main = _main_menu()
    assert int(main.numberOfItems()) == 3
    assert _titles(main.itemAtIndex_(1).submenu()) == ["a"]
    assert _titles(main.itemAtIndex_(2).submenu()) == ["Open"]

    names.value = ["b", "c"]
    app.settle()
    assert _titles(_main_menu().itemAtIndex_(1).submenu()) == ["b", "c"]

    items.value = [file]
    app.settle()
    assert int(_main_menu().numberOfItems()) == 2


def test_a_wrong_entry_leaves_the_macos_menu_as_it_was(nuiitivet_app, caplog: pytest.LogCaptureFixture) -> None:
    record: List[str] = []
    entries: State[Any] = State([_entry("a", record)])
    items: State[Any] = State([MenuEntry("File", submenu=[MenuEntry("Recent", submenu=entries)])])
    app = nuiitivet_app(Text("content"), size=(400, 300), menu=MenuBar(items))
    app.window._menubar_controller.install_platform_bridge()

    entries.value = ["b"]
    app.settle()
    file_menu = _main_menu().itemAtIndex_(1).submenu()
    assert _titles(file_menu.itemAtIndex_(0).submenu()) == ["a"]
    assert "menu" in caplog.text

    entries.value = [_entry("b", record)]
    items.value = ["View"]
    app.settle()
    assert int(_main_menu().numberOfItems()) == 2


def test_a_menu_built_of_a_state_follows_it(nuiitivet_app) -> None:
    """What the tray hands to the system: the whole menu is one State."""
    from nuiitivet.menus.nsmenu import NSMenuBuilder

    record: List[str] = []
    entries = State([_entry("a", record)])
    app = nuiitivet_app(Text("content"), size=(400, 300))
    builder = NSMenuBuilder(lambda entry: None)
    ns_menu = builder.new_menu("Tray", entries)

    entries.value = [_entry("a", record), _entry("b", record)]
    app.settle()
    assert _titles(ns_menu) == ["a", "b"]

    builder.dispose()
    assert not entries._subs


def test_a_bar_not_installed_again_still_follows(nuiitivet_app) -> None:
    """An invalid entry deep in the tree refuses the new bar; the one on screen keeps working."""
    record: List[str] = []
    recent: State[Any] = State([_entry("a", record)])
    title = State("File")
    model = MenuBar([MenuEntry(title, submenu=[_entry("Open", record), MenuEntry("Recent", submenu=recent)])])
    app = nuiitivet_app(Text("content"), size=(400, 300), menu=model)
    app.window._menubar_controller.install_platform_bridge()

    recent.value = ["wrong"]
    title.value = "Document"
    app.settle()
    _main_menu().itemAtIndex_(1).submenu().performActionForItemAtIndex_(0)
    assert record == ["Open"]

    recent.value = [_entry("b", record)]
    title.value = "Page"
    app.settle()
    recent_menu = _main_menu().itemAtIndex_(1).submenu().itemAtIndex_(1).submenu()
    assert _titles(recent_menu) == ["b"]


@pytest.mark.parametrize("asks", [False, True], ids=["plain", "with an intent entry"])
def test_a_title_follows_its_entry_without_a_rebuild(nuiitivet_app, asks: bool) -> None:
    """A disabled title greys its items and stops their shortcuts; also where AppKit asks before use."""
    record: List[str] = []
    label, enabled, undo = State("Edit"), State(False), State(True)
    others = [MenuEntry("Print", intent=Save())] if asks else []
    save = _entry("Save", record, shortcut="Accel+S")
    model = MenuBar(
        [
            MenuEntry(
                label,
                submenu=[_entry("Undo", record, enabled=undo), MenuEntry("More", submenu=[save]), *others],
                enabled=enabled,
            )
        ]
    )
    app = nuiitivet_app(Text("content"), size=(400, 300), menu=model)
    app.window._menubar_controller.install_platform_bridge()
    title = _main_menu().itemAtIndex_(1)
    menu = title.submenu()

    def look() -> tuple[str, bool, bool, bool]:
        from pyglet.libs.darwin.cocoapy import cfstring_to_string

        app.settle()
        menu.update()  # What AppKit does as the menu opens.
        assert cfstring_to_string(title.title()) == cfstring_to_string(menu.title())
        record.clear()
        _main_menu().performKeyEquivalent_(_save_shortcut_event())
        shown = [bool(menu.itemAtIndex_(i).isEnabled()) for i in range(2)]
        return cfstring_to_string(menu.title()), shown[0], shown[1], record == ["Save"]

    assert look() == ("Edit", False, False, False)

    label.value, enabled.value = "Edit Document", True
    assert look() == ("Edit Document", True, True, True)

    undo.value = False
    assert look() == ("Edit Document", False, True, True)

    enabled.value = False
    undo.value = True
    assert look() == ("Edit Document", False, False, False)
    assert title.isEnabled()  # macOS keeps the title open to read.
    assert _main_menu().itemAtIndex_(1).ptr.value == title.ptr.value
    app.settle()


def test_an_item_follows_its_state_while_a_wrong_menu_is_refused(nuiitivet_app) -> None:
    record: List[str] = []
    able = State(False)
    submenu: State[Any] = State([_entry("Save", record, shortcut="Accel+S", enabled=able)])
    app = nuiitivet_app(Text("content"), size=(400, 300), menu=MenuBar([MenuEntry("File", submenu=submenu)]))
    app.window._menubar_controller.install_platform_bridge()

    submenu.value = ["wrong"]
    app.settle()
    able.value = True
    app.settle()
    _main_menu().performKeyEquivalent_(_save_shortcut_event())
    assert record == ["Save"]


@pytest.mark.parametrize("to", ["another app", "a window without a menu", "a window with its own menu"])
def test_an_item_follows_the_text_committed_as_the_window_loses_focus(nuiitivet_app, to: str) -> None:
    """The commit runs in a batch: the item's derived ``enabled`` reaches AppKit after it, on the next tick."""
    from pyglet.libs.darwin.cocoapy import cfstring_to_string

    text = State("")
    field = EditableText(text)
    copy = MenuEntry("Copy", on_select=lambda: None, enabled=State.compute(lambda: bool(text.value)))
    app = nuiitivet_app(field, size=(400, 300), menu=MenuBar([MenuEntry("Edit", submenu=[copy])]))
    window = app.window
    window._menubar_controller.install_platform_bridge()
    other: Window | None = None
    if to != "another app":
        menu = MenuBar([MenuEntry("View", submenu=[_entry("Zoom", [])])]) if to.endswith("own menu") else None
        other = Window(content=Text("other"), width=200, height=200, menu=menu).open()
        app.settle()
        other._menubar_controller.install_platform_bridge()

    def copy_enabled() -> bool:
        app.settle()
        title = _main_menu().itemAtIndex_(1)
        assert cfstring_to_string(title.title()) == "Edit"
        return bool(title.submenu().itemAtIndex_(0).isEnabled())

    window.request_focus(field.get_node(FocusNode))
    window._set_os_active(True)
    assert not copy_enabled()

    window._dispatch_ime_composition("ka", 2, 0)
    window._set_os_active(False)
    if other is not None:
        other._set_os_active(True)
    app.settle()
    assert text.value == "ka"
    if other is None or other.menu is None:
        assert copy_enabled()

    if other is not None:
        other._set_os_active(False)
    window._set_os_active(True)
    assert copy_enabled()


@pytest.mark.parametrize("off", ["item", "title", "submenu", "intent"])
def test_an_entry_disabled_since_the_last_tick_does_not_fire(nuiitivet_app, off: str) -> None:
    """The item on screen is grey from the next clock tick on; a click can come before it."""
    record: List[str] = []
    able = {name: State(True) for name in ("item", "title", "submenu", "intent")}
    model = MenuBar(
        [
            MenuEntry(
                "File",
                submenu=[
                    _entry("Open", record, enabled=able["item"]),
                    MenuEntry("Save", intent=Save(), enabled=able["intent"]),
                    MenuEntry("More", submenu=[_entry("Export", record)], enabled=able["submenu"]),
                ],
                enabled=able["title"],
            )
        ]
    )
    content = Text("pane").modifier(on_intent(Save, lambda _: record.append("Save")))
    app = nuiitivet_app(content, size=(400, 300), menu=model)
    app.window._menubar_controller.install_platform_bridge()
    app.settle()

    from pyglet.libs.darwin.cocoapy import ObjCClass, get_selector

    builder = app.app._menubar_focus_coordinator._bridge._builder
    ns_app = ObjCClass("NSApplication").sharedApplication()
    file_menu = _main_menu().itemAtIndex_(1).submenu()
    items = [file_menu.itemAtIndex_(0), file_menu.itemAtIndex_(1)]
    items.append(file_menu.itemAtIndex_(2).submenu().itemAtIndex_(0))

    def choose_all() -> List[str]:
        record.clear()
        for item in items:
            ns_app.sendAction_to_from_(get_selector("nuiitivetMenuAction:"), builder._target, item)
        return list(record)

    assert choose_all() == ["Open", "Save", "Export"]
    able[off].value = False
    assert choose_all() == {
        "item": ["Save", "Export"],
        "title": [],
        "submenu": ["Open", "Save"],
        "intent": ["Open", "Export"],
    }[off]
    app.settle()


def test_quit_exits_once_the_last_window_with_a_menu_is_collected(
    nuiitivet_app, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = nuiitivet_app(Text("content"), size=(400, 300))
    app.window._menubar_controller.install_platform_bridge()
    menu = MenuBar([MenuEntry("Tools", submenu=[_entry("Run", [])])])
    second = Window(content=Text("tools"), width=200, height=200, menu=menu).open()
    second._menubar_controller.install_platform_bridge()
    second._set_os_active(True)
    app.settle()
    assert int(_main_menu().numberOfItems()) == 2

    gone = weakref.ref(second)
    second.close()
    app.settle()
    del second
    gc.collect()
    assert gone() is None

    exits: List[int] = []
    monkeypatch.setattr(app.app, "exit", lambda exit_code=0: exits.append(exit_code))
    assert int(_main_menu().numberOfItems()) == 1
    _main_menu().itemAtIndex_(0).submenu().performActionForItemAtIndex_(0)
    assert exits == [0]
