"""Tests for the window's modifier-key mask fed by the pyglet key handlers.

X11 reports the modifiers held before a key event, macOS and Windows the
modifiers held after it. The runner is realized on a fake pyglet window, and
its key handlers are called with each platform's ``modifiers``.
"""

from __future__ import annotations

from typing import Any

import pytest
from pyglet.window import key as pyglet_key

from nuiitivet.input.codes import MOD_ALT, MOD_CTRL, MOD_SHIFT
from nuiitivet.layout.container import Container
from nuiitivet.modifiers.pointer_input import pointer_input
from nuiitivet.runtime.window import Window
from tests.helpers.fake_pyglet import FakePygletWindow, Realize, fake_realize


@pytest.fixture
def realize(monkeypatch: pytest.MonkeyPatch) -> Realize:
    """Realize a window on a fake pyglet window, as on the given ``sys.platform``."""
    return fake_realize(monkeypatch)


def _window() -> Window:
    return Window(content=Container(), width=200, height=200)


def _masks_after(os_window: FakePygletWindow, win: Window, events: list[tuple[str, int, int]]) -> list[int]:
    """Send ``(handler, symbol, pyglet modifiers)`` key events; the window's mask after each."""
    masks = []
    for handler, symbol, modifiers in events:
        os_window.handlers[handler](symbol, modifiers)
        masks.append(win.modifier_keys)
    return masks


@pytest.mark.parametrize(
    "symbol, pyglet_bit, bit",
    [
        (pyglet_key.LCTRL, pyglet_key.MOD_CTRL, MOD_CTRL),
        (pyglet_key.RCTRL, pyglet_key.MOD_CTRL, MOD_CTRL),
        (pyglet_key.LSHIFT, pyglet_key.MOD_SHIFT, MOD_SHIFT),
        (pyglet_key.RSHIFT, pyglet_key.MOD_SHIFT, MOD_SHIFT),
        (pyglet_key.LALT, pyglet_key.MOD_ALT, MOD_ALT),
        (pyglet_key.RALT, pyglet_key.MOD_ALT, MOD_ALT),
    ],
)
def test_x11_a_lone_modifier_key_holds_its_bit_from_press_to_release(
    realize: Realize, symbol: int, pyglet_bit: int, bit: int
) -> None:
    win = _window()
    os_window = realize(win, "linux")

    masks = _masks_after(os_window, win, [("on_key_press", symbol, 0), ("on_key_release", symbol, pyglet_bit)])

    assert masks == [bit, 0]


def test_x11_releasing_one_ctrl_while_the_other_is_held_keeps_ctrl(realize: Realize) -> None:
    win = _window()
    os_window = realize(win, "linux")
    ctrl = pyglet_key.MOD_CTRL

    masks = _masks_after(
        os_window,
        win,
        [
            ("on_key_press", pyglet_key.LCTRL, 0),
            ("on_key_press", pyglet_key.RCTRL, ctrl),
            ("on_key_release", pyglet_key.LCTRL, ctrl),
            ("on_key_release", pyglet_key.RCTRL, ctrl),
        ],
    )

    assert masks == [MOD_CTRL, MOD_CTRL, MOD_CTRL, 0]


def test_x11_a_second_modifier_keeps_the_first(realize: Realize) -> None:
    win = _window()
    os_window = realize(win, "linux")
    ctrl, shift = pyglet_key.MOD_CTRL, pyglet_key.MOD_SHIFT

    masks = _masks_after(
        os_window,
        win,
        [
            ("on_key_press", pyglet_key.LCTRL, 0),
            ("on_key_press", pyglet_key.LSHIFT, ctrl),
            ("on_key_release", pyglet_key.LCTRL, ctrl | shift),
            ("on_key_release", pyglet_key.LSHIFT, shift),
        ],
    )

    assert masks == [MOD_CTRL, MOD_CTRL | MOD_SHIFT, MOD_SHIFT, 0]


def test_x11_the_key_events_carry_the_mask_the_window_holds(realize: Realize, monkeypatch: pytest.MonkeyPatch) -> None:
    win = _window()
    os_window = realize(win, "linux")
    seen: list[tuple[str, str, int]] = []
    monkeypatch.setattr(win, "_dispatch_key_press", lambda name, mask: seen.append(("press", name, mask)))
    monkeypatch.setattr(win, "_dispatch_key_release", lambda name, mask: seen.append(("release", name, mask)))

    _masks_after(
        os_window,
        win,
        [
            ("on_key_press", pyglet_key.LCTRL, 0),
            ("on_key_press", pyglet_key.A, pyglet_key.MOD_CTRL),
            ("on_key_release", pyglet_key.A, pyglet_key.MOD_CTRL),
            ("on_key_release", pyglet_key.LCTRL, pyglet_key.MOD_CTRL),
        ],
    )

    assert seen == [
        ("press", "lctrl", MOD_CTRL),
        ("press", "a", MOD_CTRL),
        ("release", "a", MOD_CTRL),
        ("release", "lctrl", 0),
    ]


def test_x11_a_modifier_held_through_a_focus_loss_stays_held(realize: Realize) -> None:
    win = _window()
    os_window = realize(win, "linux")
    ctrl = pyglet_key.MOD_CTRL

    os_window.handlers["on_key_press"](pyglet_key.LCTRL, 0)
    os_window.handlers["on_deactivate"]()
    # Back in the window with LCtrl still down: the right one goes down and up.
    masks = _masks_after(
        os_window, win, [("on_key_press", pyglet_key.RCTRL, ctrl), ("on_key_release", pyglet_key.RCTRL, ctrl)]
    )

    assert masks == [MOD_CTRL, MOD_CTRL]


def test_x11_a_modifier_pressed_before_the_window_saw_it_stays_held(realize: Realize) -> None:
    win = _window()
    os_window = realize(win, "linux")
    ctrl = pyglet_key.MOD_CTRL

    # LCtrl went down in another window: the first event here is the right one's press.
    masks = _masks_after(
        os_window,
        win,
        [
            ("on_key_press", pyglet_key.RCTRL, ctrl),
            ("on_key_release", pyglet_key.RCTRL, ctrl),
            ("on_key_release", pyglet_key.LCTRL, ctrl),
        ],
    )

    assert masks == [MOD_CTRL, MOD_CTRL, 0]


def test_x11_a_key_event_drops_a_modifier_whose_release_was_lost(realize: Realize) -> None:
    win = _window()
    os_window = realize(win, "linux")
    ctrl = pyglet_key.MOD_CTRL

    os_window.handlers["on_key_press"](pyglet_key.LCTRL, 0)
    # LCtrl came up unseen: the next event reports no Ctrl held before it.
    masks = _masks_after(
        os_window,
        win,
        [
            ("on_key_press", pyglet_key.A, 0),
            ("on_key_press", pyglet_key.RCTRL, 0),
            ("on_key_release", pyglet_key.RCTRL, ctrl),
        ],
    )

    assert masks == [0, MOD_CTRL, 0]


def test_x11_on_modifier_keys_change_fires_at_the_press_and_at_the_release(
    realize: Realize, nuiitivet_app: Any
) -> None:
    seen: list[int] = []
    surface = Container(width=200, height=200).modifier(
        pointer_input(on_modifier_keys_change=lambda e: seen.append(e.modifier_keys))
    )
    win = nuiitivet_app(surface, size=(200, 200)).window
    os_window = realize(win, "linux")
    win._dispatch_mouse_motion(100, 100)

    os_window.handlers["on_key_press"](pyglet_key.LCTRL, 0)
    assert seen == [MOD_CTRL]

    os_window.handlers["on_key_release"](pyglet_key.LCTRL, pyglet_key.MOD_CTRL)
    assert seen == [MOD_CTRL, 0]


@pytest.mark.parametrize("platform", ["darwin", "win32"])
def test_after_the_event_platforms_take_the_mask_the_event_reports(realize: Realize, platform: str) -> None:
    win = _window()
    os_window = realize(win, platform)
    ctrl = pyglet_key.MOD_CTRL

    masks = _masks_after(
        os_window,
        win,
        [
            ("on_key_press", pyglet_key.LCTRL, ctrl),
            ("on_key_press", pyglet_key.RCTRL, ctrl),
            ("on_key_release", pyglet_key.LCTRL, ctrl),
            ("on_key_release", pyglet_key.RCTRL, 0),
            # A mask that disagrees with the key's direction is still taken as reported.
            ("on_key_press", pyglet_key.LSHIFT, 0),
            ("on_key_release", pyglet_key.LSHIFT, pyglet_key.MOD_SHIFT),
        ],
    )

    assert masks == [MOD_CTRL, MOD_CTRL, MOD_CTRL, 0, 0, MOD_SHIFT]
