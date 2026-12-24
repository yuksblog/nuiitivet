"""Tests for the UI scale the pyglet runner keeps on a HiDPI display.

The runner is driven with a fake pyglet window and a fake GL so the frame
loop runs without a display. The fake ``draw_gpu_frame`` sets the GL viewport
to the render target it would draw into, as Skia does.
"""

from __future__ import annotations

import ctypes
import sys
from types import ModuleType, SimpleNamespace
from typing import Any, Callable, Optional

import pytest

import pyglet

from nuiitivet.backends.pyglet import runner
from nuiitivet.layout.column import Column
from nuiitivet.observable import State
from nuiitivet.runtime.app import App
from nuiitivet.runtime.renderer import RendererMode
from nuiitivet.runtime.window import Window
from nuiitivet.testing import AppHarness
from nuiitivet.widgeting.widget import Widget
from nuiitivet.widgets.raster_surface import RasterSurface


class _Leaf(Widget):
    def build(self) -> Widget:
        return self


class _FakeGL:
    """A GL whose viewport starts at the framebuffer size, as pyglet leaves it after a resize."""

    GL_VIEWPORT = 0x0BA2

    def __init__(self, width: int, height: int) -> None:
        self.viewport = (0, 0, width, height)

    def glViewport(self, x: int, y: int, w: int, h: int) -> None:
        self.viewport = (x, y, w, h)

    def glGetIntegerv(self, name: int) -> Any:
        if name == self.GL_VIEWPORT:
            return list(self.viewport)
        return 0


class _FakePygletWindow:
    """A Windows pyglet window: sizes in device pixels, the pixel ratio the display's DPI ratio."""

    WINDOW_STYLE_BORDERLESS = "borderless"
    WINDOW_STYLE_DIALOG = "dialog"
    WINDOW_STYLE_TOOL = "tool"
    WINDOW_STYLE_TRANSPARENT = "transparent"

    pixel_ratio = 1.5
    unit_ratio = 1.0

    def __init__(self, width: int, height: int, **_: Any) -> None:
        self.width = int(width * self.unit_ratio)
        self.height = int(height * self.unit_ratio)
        self.handlers: dict[str, Callable[..., Any]] = {}
        self._hwnd = 1
        self.set_size_calls: list[tuple[int, int]] = []
        self.location = (100, 100)
        self.clears = 0

    def clear(self) -> None:
        self.clears += 1

    def event(self, fn: Callable[..., Any]) -> Callable[..., Any]:
        self.handlers[fn.__name__] = fn
        return fn

    def get_pixel_ratio(self) -> float:
        return self.pixel_ratio

    def get_framebuffer_size(self) -> tuple[int, int]:
        return self.width, self.height

    def get_location(self) -> tuple[int, int]:
        return self.location

    def set_location(self, x: int, y: int) -> None:
        self.location = (x, y)

    def set_size(self, width: int, height: int) -> None:
        # The platform's window API takes window units.
        self.set_size_calls.append((width, height))
        self.width = int(width * self.unit_ratio)
        self.height = int(height * self.unit_ratio)

    def set_caption(self, caption: str) -> None:
        pass

    def set_visible(self, visible: bool) -> None:
        pass

    def activate(self) -> None:
        pass

    # The screen, in window units.
    screen = SimpleNamespace(width=1440, height=900)
    fullscreen = False

    def maximize(self) -> None:
        pass


class _FakeRetinaWindow(_FakePygletWindow):
    """A macOS pyglet window on a Retina display: set_size takes points, sizes come back in device pixels."""

    pixel_ratio = 2.0
    unit_ratio = 2.0


Realize = Callable[..., tuple[Window, _FakePygletWindow, _FakeGL]]


@pytest.fixture
def realize(monkeypatch: pytest.MonkeyPatch) -> Realize:
    """Realize a 800x600 logical Window on a fake display, 150% Windows unless told otherwise."""
    gl = _FakeGL(1, 1)

    opengl_pkg = ModuleType("OpenGL")
    opengl_pkg.GL = gl  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "OpenGL", opengl_pkg)
    monkeypatch.setitem(sys.modules, "OpenGL.GL", gl)  # type: ignore[arg-type]

    fake_skia = SimpleNamespace(GrDirectContext=SimpleNamespace(MakeGL=lambda *a: object()))
    monkeypatch.setattr(runner, "get_skia", lambda raise_if_missing=False: fake_skia)
    monkeypatch.setattr(runner, "_install_ime_patch", lambda window, win: None)
    monkeypatch.setattr(runner, "_install_first_mouse_patch", lambda window, win: None)
    monkeypatch.setattr(runner, "_install_text_command_patch", lambda: None)
    monkeypatch.setattr(runner, "_install_file_drop_patch", lambda: None)

    def fake_draw_gpu_frame(app: Any, gr_context: Any, GL: Any, skia: Any) -> bool:
        phys_w = max(1, int(app.width * app._scale))
        phys_h = max(1, int(app.height * app._scale))
        GL.glViewport(0, 0, phys_w, phys_h)
        app._dirty = False
        return True

    monkeypatch.setattr(runner, "draw_gpu_frame", fake_draw_gpu_frame)

    def _realize(
        *,
        ui_scale: Optional[float] = None,
        platform: str = "win32",
        window_class: type[_FakePygletWindow] = _FakePygletWindow,
        accessibility: bool = False,
        window: Optional[Window] = None,
        renderer: RendererMode = "gpu",
    ) -> tuple[Window, _FakePygletWindow, _FakeGL]:
        monkeypatch.setattr(pyglet.window, "Window", window_class)
        monkeypatch.setattr(sys, "platform", platform)
        if not accessibility:
            monkeypatch.setattr(runner, "_install_accessibility", lambda window, win: None)
        # Windows: the DPI API answers 144 dpi (150%).
        user32 = SimpleNamespace(GetDpiForWindow=lambda hwnd: 144)
        monkeypatch.setattr(ctypes, "windll", SimpleNamespace(user32=user32), raising=False)

        app = SimpleNamespace(_ui_scale=State(ui_scale))
        win = window if window is not None else Window(content=_Leaf(), width=800, height=600)
        runner._realize_window(app, win, event_loop=None, renderer=renderer)
        os_window = win._window
        assert isinstance(os_window, window_class)
        gl.viewport = (0, 0, os_window.width, os_window.height)
        # pyglet queues the creation-time events and replays them when the loop starts.
        os_window.handlers["on_resize"](os_window.width, os_window.height)
        os_window.handlers["on_show"]()
        win._app_for_test = app  # type: ignore[attr-defined]
        return win, os_window, gl

    return _realize


def _resize(os_window: _FakePygletWindow, width: int, height: int) -> None:
    os_window.width, os_window.height = width, height
    os_window.handlers["on_resize"](width, height)


def _count_invalidates(monkeypatch: pytest.MonkeyPatch, win: Window) -> list[bool]:
    calls: list[bool] = []
    original = win.invalidate

    def counting(immediate: bool = False, content: bool = True) -> None:
        calls.append(content)
        original(immediate=immediate, content=content)

    monkeypatch.setattr(win, "invalidate", counting)
    return calls


# --- Following the OS ---------------------------------------------------


def test_a_window_opens_at_its_logical_size_times_the_os_scale(realize: Realize) -> None:
    win, os_window, gl = realize()

    assert (os_window.width, os_window.height) == (1200, 900)
    assert win.pixel_ratio == pytest.approx(1.5)
    assert (win.width, win.height) == (800, 600)


def test_the_dpi_api_supplies_the_os_scale_when_pyglet_reports_none(
    realize: Realize, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_FakePygletWindow, "pixel_ratio", 1.0)
    win, os_window, gl = realize()

    assert win.pixel_ratio == pytest.approx(1.5)
    assert (os_window.width, os_window.height) == (1200, 900)


def test_a_display_under_96_dpi_draws_at_one(realize: Realize, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_FakePygletWindow, "pixel_ratio", 0.75)
    win, os_window, gl = realize(platform="linux")

    assert win.pixel_ratio == 1.0
    assert (os_window.width, os_window.height) == (800, 600)


def test_scale_survives_a_render_target_one_pixel_wider_than_the_window(realize: Realize) -> None:
    # 150%, 800 px: ceil(800 / 1.5) = 534 logical, 534 * 1.5 = 801 px render target.
    win, os_window, gl = realize()
    _resize(os_window, 800, 600)
    on_draw = os_window.handlers["on_draw"]

    for _ in range(3):
        on_draw()
        assert gl.viewport[2] == 801
        assert win._scale == pytest.approx(1.5)
        assert (win.width, win.height) == (534, 400)


def test_scale_follows_the_window_through_a_resize(realize: Realize) -> None:
    win, os_window, gl = realize()
    on_draw = os_window.handlers["on_draw"]

    on_draw()
    _resize(os_window, 803, 600)
    for _ in range(3):
        on_draw()
        assert win._scale == pytest.approx(1.5)
        assert (win.width, win.height) == (536, 400)


@pytest.mark.parametrize("pixel_ratio", [1.0, 1.5])
def test_an_idle_window_requests_no_frame(
    realize: Realize, monkeypatch: pytest.MonkeyPatch, pixel_ratio: float
) -> None:
    monkeypatch.setattr(_FakePygletWindow, "pixel_ratio", pixel_ratio)
    win, os_window, gl = realize()
    on_draw = os_window.handlers["on_draw"]
    on_draw()
    calls = _count_invalidates(monkeypatch, win)

    for _ in range(3):
        on_draw()

    assert calls == []
    assert (win.width, win.height) == (800, 600)


def test_a_draw_picks_up_a_resize_with_no_resize_event(realize: Realize) -> None:
    win, os_window, gl = realize()
    on_draw = os_window.handlers["on_draw"]

    on_draw()
    os_window.width, os_window.height = 1203, 900
    on_draw()

    assert (win.width, win.height) == (802, 600)


def test_a_draw_picks_up_a_pixel_ratio_change(realize: Realize, monkeypatch: pytest.MonkeyPatch) -> None:
    win, os_window, gl = realize()
    on_draw = os_window.handlers["on_draw"]
    on_draw()
    calls = _count_invalidates(monkeypatch, win)

    os_window.pixel_ratio = 2.0
    on_draw()

    assert win._scale == pytest.approx(2.0)
    assert (win.width, win.height) == (600, 450)
    assert calls == [True]


def test_a_failed_first_raster_frame_still_clears_the_window(
    realize: Realize, monkeypatch: pytest.MonkeyPatch
) -> None:
    win, os_window, gl = realize(renderer="cpu")
    monkeypatch.setattr(runner, "_draw_raster_frame", lambda app, skia: False)

    os_window.handlers["on_draw"]()

    assert getattr(win, "_last_image") is None
    assert os_window.clears == 1


# --- A scale the app sets ----------------------------------------------


def test_scale_one_draws_one_logical_pixel_per_device_pixel_through_a_resize(realize: Realize) -> None:
    win, os_window, gl = realize(ui_scale=1.0)
    on_draw = os_window.handlers["on_draw"]

    assert (os_window.width, os_window.height) == (800, 600)
    _resize(os_window, 1000, 700)
    on_draw()

    assert win.pixel_ratio == 1.0
    assert (win.width, win.height) == (1000, 700)
    assert gl.viewport[2:] == (1000, 700)


def test_a_scale_other_than_the_os_scale(realize: Realize) -> None:
    win, os_window, gl = realize(ui_scale=1.25)

    assert win.pixel_ratio == pytest.approx(1.25)
    assert (os_window.width, os_window.height) == (1000, 750)
    assert (win.width, win.height) == (800, 600)


def test_a_click_lands_on_the_logical_point_under_the_pointer(
    realize: Realize, monkeypatch: pytest.MonkeyPatch
) -> None:
    win, os_window, gl = realize(ui_scale=1.25)
    presses: list[tuple[int, int]] = []
    monkeypatch.setattr(win, "_dispatch_mouse_press", lambda x, y, **kw: presses.append((x, y)))

    # pyglet's y grows upward from the bottom edge, in device pixels.
    os_window.handlers["on_mouse_press"](250, 750 - 125, 1, 0)

    assert presses == [(200, 100)]


def test_a_scale_written_while_running_keeps_the_device_size(
    realize: Realize, monkeypatch: pytest.MonkeyPatch
) -> None:
    win, os_window, gl = realize()
    calls = _count_invalidates(monkeypatch, win)

    win._app_for_test._ui_scale.value = 1.0  # type: ignore[attr-defined]
    win._apply_ui_scale()

    assert (os_window.width, os_window.height) == (1200, 900)
    assert win.pixel_ratio == 1.0
    assert (win.width, win.height) == (1200, 900)
    assert win._last_layout_size is None
    assert calls == [True]


def test_resize_takes_logical_pixels(realize: Realize) -> None:
    win, os_window, gl = realize(ui_scale=1.25)

    win.resize(400, 300)

    assert os_window.set_size_calls[-1] == (500, 375)


# --- macOS: window units are points -------------------------------------


def test_retina_scale_one_opens_at_half_the_points(realize: Realize) -> None:
    win, os_window, gl = realize(ui_scale=1.0, platform="darwin", window_class=_FakeRetinaWindow)

    assert os_window.set_size_calls[-1] == (400, 300)
    assert (os_window.width, os_window.height) == (800, 600)
    assert win.pixel_ratio == 1.0
    assert (win.width, win.height) == (800, 600)


def test_retina_follows_the_os_without_resizing(realize: Realize) -> None:
    win, os_window, gl = realize(platform="darwin", window_class=_FakeRetinaWindow)

    assert os_window.set_size_calls == []
    assert win.pixel_ratio == 2.0
    assert (win.width, win.height) == (800, 600)


def test_retina_resize_takes_logical_pixels(realize: Realize) -> None:
    win, os_window, gl = realize(ui_scale=1.0, platform="darwin", window_class=_FakeRetinaWindow)

    win.resize(400, 300)

    assert os_window.set_size_calls[-1] == (200, 150)


# --- What follows the scale ---------------------------------------------


def test_accessibility_rects_follow_the_ui_scale(realize: Realize, monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("accesskit")
    from nuiitivet.backends.pyglet import accessibility

    ratios: list[Callable[[], float]] = []

    class _Bridge:
        def __init__(self, win: Any, pixel_ratio: Callable[[], float], defer: Any) -> None:
            ratios.append(pixel_ratio)

        def set_view_focused(self, focused: bool) -> None:
            pass

    platform_module = ModuleType("accessibility_windows")
    platform_module.install = lambda window, bridge: None  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "nuiitivet.backends.pyglet.accessibility_windows", platform_module)
    monkeypatch.setattr(accessibility, "AccessKitBridge", _Bridge)
    monkeypatch.setattr(pyglet.app, "platform_event_loop", SimpleNamespace(post_event=None), raising=False)
    monkeypatch.setattr(_FakePygletWindow, "event_types", [], raising=False)
    monkeypatch.setattr(_FakePygletWindow, "register_event_type", classmethod(lambda cls, name: None), raising=False)
    realize(ui_scale=1.25, accessibility=True)

    assert [ratio() for ratio in ratios] == [1.25]


@pytest.mark.parametrize("trigger", ["os", "app"])
def test_a_scale_change_relays_out_a_fixed_size_raster_surface(realize: Realize, trigger: str) -> None:
    asked: list[tuple[int, int]] = []

    def draw(_value: int, w: int, h: int) -> bytes:
        asked.append((w, h))
        return bytes(w * h * 4)

    # Inside a Column: a layout skips a child that is clean at the same logical size.
    surface = RasterSurface.draw(State(0), draw, width=200, height=100)
    with AppHarness(Column([surface]), size=(800, 600), app=App) as harness:
        win, os_window, gl = realize(ui_scale=None if trigger == "os" else 1.5, window=harness.window)
        harness.settle()
        assert asked[-1] == (300, 150)

        if trigger == "os":
            os_window.pixel_ratio = 3.0
            os_window.handlers["on_draw"]()
        else:
            win._app_for_test._ui_scale.value = 3.0  # type: ignore[attr-defined]
            win._apply_ui_scale()
        harness.settle()

        assert asked[-1] == (600, 300)
        assert surface.pixel_ratio == 3.0


# --- Retina: sizes pyglet reports in device pixels go back in points ----


def test_retina_restore_after_maximize_keeps_the_size(realize: Realize, monkeypatch: pytest.MonkeyPatch) -> None:
    win, os_window, gl = realize(platform="darwin", window_class=_FakeRetinaWindow)

    win.maximize()
    os_window.width, os_window.height = 2880, 1800
    win.restore()

    assert os_window.set_size_calls[-1] == (800, 600)
    assert (os_window.width, os_window.height) == (1600, 1200)


def test_retina_center_uses_the_size_in_points(realize: Realize) -> None:
    win, os_window, gl = realize(platform="darwin", window_class=_FakeRetinaWindow)

    win.center()

    assert os_window.location == ((1440 - 800) // 2, (900 - 600) // 2)


def test_retina_initial_position_uses_the_size_in_points(monkeypatch: pytest.MonkeyPatch) -> None:
    from nuiitivet.backends.pyglet import window_placement
    from nuiitivet.backends.pyglet.window_placement import FrameExtents, ScreenRect
    from nuiitivet.runtime.window_sizing import parse_window_position

    screen = object()
    monkeypatch.setattr(window_placement, "_target_screen", lambda window, index: screen)
    monkeypatch.setattr(window_placement, "work_area_of", lambda s, window: ScreenRect(0, 0, 1440, 900))
    monkeypatch.setattr(window_placement, "frame_extents_of", lambda window: FrameExtents())
    os_window = _FakeRetinaWindow(800, 600)

    window_placement.apply_initial_position(os_window, parse_window_position("center"), unit_ratio=2.0)

    assert os_window.location == ((1440 - 800) // 2, (900 - 600) // 2)


def test_retina_file_drop_lands_under_the_pointer(realize: Realize, monkeypatch: pytest.MonkeyPatch) -> None:
    win, os_window, gl = realize(platform="darwin", window_class=_FakeRetinaWindow)
    drops: list[tuple[int, int]] = []
    monkeypatch.setattr(win, "_dispatch_file_drop", lambda x, y, paths: drops.append((x, y)))

    # AppKit: points from the bottom-left of an 800x600-point window.
    os_window.handlers["on_file_drop"](600, 150, ["/tmp/a.txt"])

    assert drops == [(600, 450)]
