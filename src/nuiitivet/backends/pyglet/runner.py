"""Pyglet interactive runner.

This module owns the pyglet dependency so the core package remains backend-agnostic.
"""

from __future__ import annotations

import io
import logging
import math
import os
import sys
import time
from typing import Any, Callable, Optional

import ctypes
import pyglet

from nuiitivet.rendering.skia import get_skia

from nuiitivet.input.cursor import MouseCursor
from nuiitivet.input.codes import (
    BUTTON_LEFT,
    BUTTON_MIDDLE,
    BUTTON_RIGHT,
    MOD_ALT,
    MOD_CTRL,
    MOD_META,
    MOD_SHIFT,
    TEXT_MOTION_BACKSPACE,
    TEXT_MOTION_DELETE,
    TEXT_MOTION_DOWN,
    TEXT_MOTION_END,
    TEXT_MOTION_HOME,
    TEXT_MOTION_LEFT,
    TEXT_MOTION_RIGHT,
    TEXT_MOTION_UP,
)

from .gpu_frame import draw_gpu_frame
from .ime.keys import ImeKeys
from .mouse_cursor_macos import macos_mouse_cursor
from .window_placement import apply_initial_position

from nuiitivet.observable.runtime import set_clock
from nuiitivet.runtime.threading import set_ui_thread
from nuiitivet.common.contained import report_contained
from nuiitivet.common.logging_once import debug_once, exception_once, exception_once_per_exc, warning_once
from nuiitivet.runtime.renderer import RendererError, RendererMode
from nuiitivet.runtime.ui_scale import resolve_ui_scale

logger = logging.getLogger(__name__)


# The pyglet system cursor each shape is shown as (``pyglet.window.Window.CURSOR_*``).
PYGLET_CURSOR_NAMES: dict[MouseCursor, str] = {
    MouseCursor.DEFAULT: pyglet.window.Window.CURSOR_DEFAULT,
    MouseCursor.POINTER: pyglet.window.Window.CURSOR_HAND,
    MouseCursor.TEXT: pyglet.window.Window.CURSOR_TEXT,
    MouseCursor.NOT_ALLOWED: pyglet.window.Window.CURSOR_NO,
    MouseCursor.CROSSHAIR: pyglet.window.Window.CURSOR_CROSSHAIR,
    MouseCursor.MOVE: pyglet.window.Window.CURSOR_SIZE,
    MouseCursor.RESIZE_LEFT_RIGHT: pyglet.window.Window.CURSOR_SIZE_LEFT_RIGHT,
    MouseCursor.RESIZE_UP_DOWN: pyglet.window.Window.CURSOR_SIZE_UP_DOWN,
    MouseCursor.RESIZE_UP_LEFT_DOWN_RIGHT: pyglet.window.Window.CURSOR_SIZE_UP_LEFT,
    MouseCursor.RESIZE_UP_RIGHT_DOWN_LEFT: pyglet.window.Window.CURSOR_SIZE_UP_RIGHT,
}


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    value = str(raw).strip().lower()
    if value in ("", "0", "false", "no", "off", "disable", "disabled"):
        return False
    if value in ("1", "true", "yes", "on", "enable", "enabled"):
        return True
    return True


# The dev-only input layers, in the order an event is offered to them. The
# source jump goes first so its chord means the same thing inside a mode as
# outside one, and so the keys that drive its open list reach the list, not
# the mode behind it. The two modes are never latched at once, so their order
# is moot.
_DEV_INPUT_LAYERS = ("_source_jump", "_comment_mode", "_layout_edit_mode")


def _dev_consumed(app: Any, hook: str, *args: Any) -> bool:
    """Offer an input event to the dev-only input layers; ``True`` if one took it.

    Absent -- production, or any run without the dev runner -- this is three
    ``getattr`` calls returning ``None``, so the input path pays nothing for it.
    A layer without the hook is skipped. A failure inside a layer must never
    swallow the human's input, so it degrades to "not consumed" and the event
    continues to the next layer and then to the app.
    """
    for attr in _DEV_INPUT_LAYERS:
        handler = getattr(getattr(app, attr, None), hook, None)
        if handler is None:
            continue
        try:
            if handler(*args):
                return True
        except Exception:
            exception_once(logger, f"pyglet{attr}_exc", f"Dev input layer {attr} raised")
    return False


def run_app(
    app: Any,
    draw_fps: Optional[float] = None,
    renderer: RendererMode = "auto",
    *,
    build_windows: Optional[Callable[[], None]] = None,
) -> None:
    """Run an interactive window for the given App-like object.

    ``renderer`` selects the drawing backend: ``"auto"`` (GPU with raster
    fallback), ``"gpu"`` (require GPU; raise on failure), or ``"cpu"`` (always
    raster). See :class:`nuiitivet.runtime.renderer.RendererMode`.

    Inside the asyncio loop, before the first event, the open windows' trees
    are built and mounted, then each gets its OS window.

    ``build_windows`` replaces ``app._build_windows`` for that build; the dev
    runner wraps it.

    When it returns, the app holds neither the ended loop nor its realize
    hook. No open window holds its OS window or the loop in ``_window`` or
    ``_event_loop`` then.
    """

    # Import here so unit tests can monkeypatch a minimal `pyglet` module
    # for raster-frame helpers without needing `pyglet.app.EventLoop`.
    from .event_loop import ResponsiveEventLoop

    # Sizes and pointer positions in device pixels on every platform; the
    # runner applies the UI scale itself.
    pyglet.options.dpi_scaling = "platform"

    if sys.platform == "win32":
        try:
            # Windows 8.1+ : PROCESS_PER_MONITOR_DPI_AWARE
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                # Vista+ : PROCESS_DPI_UNAWARE (fallback if SetProcessDpiAwareness fails?)
                # Actually try SetProcessDPIAware for older Windows
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

    try:
        # The thread that installs the clock is the thread its callbacks fire
        # on, which is what "the UI thread" has to mean for a marshalled
        # State write to land somewhere safe.
        set_ui_thread()
        set_clock(pyglet.clock)
    except Exception:
        exception_once(logger, "pyglet_set_clock_exc", "set_clock(pyglet.clock) failed")

    _patch_pyglet_cocoa_view()

    if draw_fps is not None:
        try:
            app.set_draw_fps(draw_fps)
        except Exception:
            exception_once(logger, "pyglet_set_draw_fps_exc", "app.set_draw_fps raised")

    effective_draw_fps = getattr(app, "_preferred_draw_fps", None)

    def _draw_windows(dt: float) -> None:
        for win in list(getattr(app, "windows", ()) or ()):
            render = getattr(win, "_render_frame", None)
            if callable(render):
                try:
                    render(dt)
                except RendererError:
                    raise
                except Exception:
                    exception_once(logger, "pyglet_draw_window_exc", "Window._render_frame raised")

    def _keep_running_without_windows() -> bool:
        from nuiitivet.runtime.app import ExitPolicy

        return getattr(app, "exit_policy", None) is ExitPolicy.EXPLICIT

    def _realize(win: Any) -> None:
        _realize_window(app, win, event_loop, renderer)

    def _start() -> None:
        build = build_windows if build_windows is not None else getattr(app, "_build_windows", None)
        if callable(build):
            build()
        # Windows opened while the loop runs are realized immediately through
        # this hook; the ones already open (the main window, and any opened
        # before run() or while the trees mounted) are realized here, in open order.
        setattr(app, "_realize_window_hook", _realize)
        for win in list(getattr(app, "windows", ()) or ()):
            _realize(win)

        try:
            install_tray = getattr(app, "_install_tray", None)
            if callable(install_tray):
                install_tray()
        except Exception:
            exception_once(logger, "pyglet_install_tray_exc", "Tray icon install raised")

        try:
            install_badge = getattr(app, "_install_badge", None)
            if callable(install_badge):
                install_badge(lambda: _main_window_handle(app))
        except Exception:
            exception_once(logger, "pyglet_install_badge_exc", "App badge install raised")

        try:
            install_single_instance = getattr(app, "_install_single_instance", None)
            if callable(install_single_instance):
                install_single_instance()
        except Exception:
            exception_once(logger, "pyglet_install_single_instance_exc", "Single-instance listener start raised")

    previous_loop = getattr(pyglet.app, "event_loop", None)
    event_loop = ResponsiveEventLoop(
        _draw_windows,
        effective_draw_fps,
        keep_running_without_windows=_keep_running_without_windows,
        on_start=_start,
    )
    setattr(app, "_event_loop", event_loop)
    # After the platform loop has started, when AppKit has set its own quit handler.
    event_loop.push_handlers(on_enter=lambda: _set_quit_handler(app.exit))

    # IMPORTANT: align observable runtime clock with the actual event-loop clock
    # that is ticked in ResponsiveEventLoop.run()/run_async().
    try:
        set_clock(event_loop.clock)
    except Exception:
        exception_once(logger, "pyglet_set_event_loop_clock_exc", "set_clock(event_loop.clock) failed")

    try:
        event_loop.run()
    finally:
        _clean_up_run(app, event_loop, previous_loop)


def _set_quit_handler(handler: Callable[[], None]) -> None:
    """macOS: route Cmd+Q, the Dock's Quit and a logout to ``handler``."""
    if sys.platform != "darwin":
        return
    try:
        from .quit_macos import set_quit_handler

        set_quit_handler(handler)
    except Exception:
        exception_once(logger, "pyglet_set_quit_handler_exc", "Setting the macOS quit handler raised")


def _begin_quit_exit() -> None:
    """macOS: from now on Ctrl+C and SIGTERM end the process, and a quit Apple Event waits for the exit's reply."""
    if sys.platform != "darwin":
        return
    try:
        from .quit_macos import begin_exit

        begin_exit()
    except Exception:
        exception_once(logger, "pyglet_begin_quit_exit_exc", "Clearing the macOS quit handler raised")


def _resume_quit_events() -> None:
    """macOS: reply to the quit Apple Events the app held while it exited, a logout's among them."""
    if sys.platform != "darwin":
        return
    try:
        from .quit_macos import resume_quit_events

        resume_quit_events()
    except Exception:
        exception_once(logger, "pyglet_resume_quit_events_exc", "Replying to the macOS quit events raised")


def _clean_up_run(app: Any, event_loop: Any, previous_loop: Any) -> None:
    """Call the app's ``on_exit``, then release what the run holds, even when ``on_exit`` raises."""
    # First: a Ctrl+C or a SIGTERM while on_exit runs ends the process; a logout then waits for on_exit.
    _begin_quit_exit()
    try:
        run_on_exit = getattr(app, "_run_on_exit", None)
        if callable(run_on_exit):
            run_on_exit()
    finally:
        _release_run(app, event_loop, previous_loop)


def _release_run(app: Any, event_loop: Any, previous_loop: Any) -> None:
    """Release the single-instance lock, uninstall the badge and the tray, detach the ended loop, restore pyglet's."""
    try:
        uninstall_single_instance = getattr(app, "_uninstall_single_instance", None)
        if callable(uninstall_single_instance):
            uninstall_single_instance()
    except Exception:
        exception_once(logger, "pyglet_uninstall_single_instance_exc", "Releasing the single-instance lock raised")
    try:
        uninstall_badge = getattr(app, "_uninstall_badge", None)
        if callable(uninstall_badge):
            uninstall_badge()
    except Exception:
        exception_once(logger, "pyglet_uninstall_badge_exc", "App badge uninstall raised")
    try:
        uninstall_tray = getattr(app, "_uninstall_tray", None)
        if callable(uninstall_tray):
            uninstall_tray()
    except Exception:
        exception_once(logger, "pyglet_uninstall_tray_exc", "Tray icon uninstall raised")
    try:
        setattr(app, "_realize_window_hook", None)
        setattr(app, "_event_loop", None)
        for win in list(getattr(app, "windows", ()) or ()):
            setattr(win, "_event_loop", None)
            setattr(win, "_window", None)
    except Exception:
        exception_once(logger, "pyglet_cleanup_app_state_exc", "Failed to clear event-loop/window state")

    try:
        if previous_loop is not None and previous_loop is not event_loop:
            pyglet.app.event_loop = previous_loop
        else:
            from pyglet.app.base import EventLoop as _DefaultEventLoop

            pyglet.app.event_loop = _DefaultEventLoop()
    except Exception:
        exception_once(logger, "pyglet_restore_event_loop_exc", "Failed to restore pyglet.app.event_loop")
    # Last: a logout that waits on the reply goes on once the app's exit work is done.
    _resume_quit_events()


def _main_window_handle(app: Any) -> Optional[int]:
    """The main window's ``HWND``; ``None`` off Windows and while the window is not realized."""
    window = getattr(app._main_window, "_window", None)
    hwnd = getattr(window, "_hwnd", None)
    return int(hwnd) if hwnd else None


def load_app_icon(path: Any) -> Any:
    """Decode the App's icon file for ``Window.set_icon``; ``None``, logged once, when it cannot be read."""
    try:
        return pyglet.image.load(str(path))
    except Exception:
        exception_once(logger, "pyglet_app_icon_load_exc", "App icon could not be loaded: %s", path)
        return None


def _apply_app_icon(owner_app: Any, window: Any) -> None:
    path = getattr(owner_app, "icon_path", None)
    if path is None:
        return
    image = load_app_icon(path)
    if image is None:
        return
    try:
        window.set_icon(image)
    except Exception:
        exception_once(logger, "pyglet_set_icon_exc", "Window.set_icon raised")


def _realize_window(owner_app: Any, win: Any, event_loop: Any, renderer: RendererMode = "auto") -> None:
    """Create and wire the OS window for one open ``Window``.

    Everything window-scoped lives here: the pyglet window and its event
    handlers, the per-window GPU state, HiDPI tracking, and the IME patch.
    Called once per ``Window`` — for windows already open when ``run_app``
    starts, and through ``app._realize_window_hook`` for windows opened while
    the loop is running.
    """
    debug_keys = _env_flag("NUIITIVET_DEBUG_KEYS", default=False)
    debug_keys_filter_raw = os.environ.get("NUIITIVET_DEBUG_KEYS_FILTER", "").strip().lower()
    debug_keys_filter = {k.strip() for k in debug_keys_filter_raw.split(",") if k.strip()}

    # On Linux pyglet runs on X11, which alone reports the modifiers held before a key event.
    x11_modifier_keys = _X11ModifierKeys() if sys.platform == "linux" else None
    auto_recreate_always = False
    auto_recreate_probe_used = False
    last_resize_raw = None
    last_resize_logical = None
    last_pixel_ratio = None
    try:
        setattr(win, "_dirty", True)
        setattr(win, "_last_image", None)
    except Exception:
        exception_once(logger, "pyglet_init_app_state_exc", "Failed to initialize win state (_dirty/_last_image)")

    caption = None
    style = None
    try:
        title_val = getattr(win, "_title_value", None)
        if isinstance(title_val, str):
            caption = title_val
        elif title_val is not None and hasattr(title_val, "value"):
            v = title_val.value
            if v is not None:
                caption = str(v)
    except Exception:
        exception_once(logger, "pyglet_get_title_exc", "Failed to get window title")

    try:
        chrome = getattr(win, "chrome", None)
        if chrome is None:
            # chrome=None → bare borderless
            style = pyglet.window.Window.WINDOW_STYLE_BORDERLESS
        else:
            chrome_type = type(chrome).__name__
            if chrome_type == "OSChrome":
                variant = getattr(chrome, "variant", "default")
                _variant_map = {
                    "dialog": pyglet.window.Window.WINDOW_STYLE_DIALOG,
                    "tool": pyglet.window.Window.WINDOW_STYLE_TOOL,
                    "borderless": pyglet.window.Window.WINDOW_STYLE_BORDERLESS,
                    "transparent": pyglet.window.Window.WINDOW_STYLE_TRANSPARENT,
                }
                style = _variant_map.get(variant)  # None → OS default
            elif chrome_type == "CustomChrome":
                # Always borderless for custom chrome — WINDOW_STYLE_TRANSPARENT
                # restores OS decorations on macOS and is not needed here.
                # Corner rounding is applied in the render layer (gpu_frame.py).
                style = pyglet.window.Window.WINDOW_STYLE_BORDERLESS
    except Exception:
        exception_once(logger, "pyglet_get_chrome_exc", "Failed to determine window style from chrome")

    # A window hidden before realization starts hidden (start-in-tray)
    # instead of flashing on screen.
    visible_obs = getattr(win, "_visible_obs", None)
    show_on_create = True if visible_obs is None else bool(visible_obs.value)
    try:
        window = pyglet.window.Window(
            width=getattr(win, "width", 0),
            height=getattr(win, "height", 0),
            caption=caption,
            style=style,
            vsync=False,
            resizable=getattr(win, "resizable", True),
            file_drops=True,
            # Shown after the setup below: the accessibility bridge must be
            # installed on a window that was never visible.
            visible=False,
        )
    except Exception:
        logger.error(
            "Failed to create the application window. App.run() requires a display; "
            "headless environments cannot run an interactive window and should render "
            "offscreen via App.render_to_png() instead.",
            exc_info=True,
        )
        raise

    def _get_windows_dpi_scale() -> float:
        if sys.platform != "win32":
            return 1.0
        try:
            hwnd = getattr(window, "_hwnd", None)
            if not hwnd:
                try:
                    user32 = ctypes.windll.user32
                    get_system_dpi = getattr(user32, "GetDpiForSystem", None)
                    if get_system_dpi is None:
                        return 1.0
                    dpi = int(get_system_dpi())
                    if dpi <= 0:
                        return 1.0
                    return max(1.0, float(dpi) / 96.0)
                except Exception:
                    return 1.0
            user32 = ctypes.windll.user32
            get_dpi = getattr(user32, "GetDpiForWindow", None)
            if get_dpi is not None:
                dpi = int(get_dpi(hwnd))
                if dpi > 0:
                    return max(1.0, float(dpi) / 96.0)

            try:
                monitor = user32.MonitorFromWindow(hwnd, 2)
            except Exception:
                monitor = None

            if monitor:
                try:
                    shcore = ctypes.windll.shcore
                    get_dpi_monitor = getattr(shcore, "GetDpiForMonitor", None)
                    if get_dpi_monitor is None:
                        return 1.0
                    dpi_x = ctypes.c_uint()
                    dpi_y = ctypes.c_uint()
                    MDT_EFFECTIVE_DPI = 0
                    res = int(get_dpi_monitor(monitor, MDT_EFFECTIVE_DPI, ctypes.byref(dpi_x), ctypes.byref(dpi_y)))
                    if res == 0 and dpi_x.value > 0:
                        return max(1.0, float(dpi_x.value) / 96.0)
                except Exception:
                    return 1.0
                try:
                    get_scale_factor = getattr(shcore, "GetScaleFactorForMonitor", None)
                    if get_scale_factor is None:
                        return 1.0
                    scale_factor = ctypes.c_int()
                    res = int(get_scale_factor(monitor, ctypes.byref(scale_factor)))
                    if res == 0 and scale_factor.value > 0:
                        return max(1.0, float(scale_factor.value) / 100.0)
                except Exception:
                    return 1.0
            try:
                gdi32 = ctypes.windll.gdi32
                target_hwnd = hwnd if hwnd else 0
                hdc = user32.GetDC(target_hwnd)
                LOGPIXELSX = 88
                dpi = int(gdi32.GetDeviceCaps(hdc, LOGPIXELSX))
                user32.ReleaseDC(target_hwnd, hdc)
                if dpi > 0:
                    return max(1.0, float(dpi) / 96.0)
            except Exception:
                return 1.0
            return 1.0
        except Exception:
            return 1.0

    def _os_scale() -> float:
        """The scale the OS chose for this window's display."""
        try:
            scale = float(window.get_pixel_ratio())
        except Exception:
            debug_once(logger, "pyglet_window_pixel_ratio_exc", "window.get_pixel_ratio() failed")
            scale = 1.0
        if sys.platform == "win32" and scale <= 1.0:
            scale = max(scale, _get_windows_dpi_scale())
        # An X11 display under 96 dpi reports less than 1.0.
        return max(1.0, scale)

    def _window_unit_ratio() -> float:
        """Device pixels per unit of pyglet's set_size and set_location."""
        if sys.platform != "darwin":
            return 1.0
        try:
            ratio = float(window.get_pixel_ratio())
        except Exception:
            return 1.0
        return ratio if ratio > 0 else 1.0

    def _effective_scale() -> float:
        ui_scale = getattr(owner_app, "_ui_scale", None)
        requested = getattr(ui_scale, "value", None)
        return resolve_ui_scale(requested, _os_scale())

    # The window opens at its logical size times the effective scale.
    try:
        scale = _effective_scale()
        unit_ratio = _window_unit_ratio()
        win._set_scale(scale)
        win._window_unit_ratio = unit_ratio
        log_w = int(getattr(win, "width", 800))
        log_h = int(getattr(win, "height", 600))
        fb_w, fb_h = window.get_framebuffer_size()
        if (int(math.ceil(fb_w / scale - 1e-6)), int(math.ceil(fb_h / scale - 1e-6))) != (log_w, log_h):
            window.set_size(int(round(log_w * scale / unit_ratio)), int(round(log_h * scale / unit_ratio)))
    except Exception:
        exception_once(logger, "pyglet_initial_resize_exc", "Failed to size the window for its UI scale")

    setattr(win, "_window", window)
    setattr(win, "_event_loop", event_loop)

    _apply_app_icon(owner_app, window)

    def _show_mouse_cursor(cursor: MouseCursor) -> None:
        # pyglet's close() drops the context: a press that closed the window still resets its cursor after.
        if window._context is None:
            return
        native = macos_mouse_cursor(cursor)
        if native is None:
            native = window.get_system_mouse_cursor(PYGLET_CURSOR_NAMES[cursor])
        window.set_mouse_cursor(native)

    win._mouse_cursor_sink = _show_mouse_cursor

    ime_keys = ImeKeys(lambda: _appkit_event_time())

    # X11 has no call for it here: there the composition moves on with the focus.
    if sys.platform in ("darwin", "win32"):
        win._ime_discard_sink = lambda: _discard_ime_conversation(window)

    # The window (and on macOS the NSApplication) now exists: give the App a
    # chance to attach platform integrations that need it (the menu bar's
    # NSMenu bridge).
    try:
        notify_window_created = getattr(win, "_on_window_created", None)
        if callable(notify_window_created):
            notify_window_created()
    except Exception:
        exception_once(logger, "pyglet_on_window_created_exc", "App._on_window_created raised")

    # Apply State title now that the window exists
    try:
        title_val = getattr(win, "_title_value", None)
        if title_val is not None and hasattr(title_val, "value"):
            v = title_val.value
            window.set_caption(str(v) if v is not None else "")
    except Exception:
        exception_once(logger, "pyglet_apply_obs_title_exc", "Failed to apply State title to window")

    try:
        pos = getattr(win, "window_position", None)
        if pos is not None:
            apply_initial_position(window, pos, _window_unit_ratio())
    except Exception:
        exception_once(logger, "pyglet_window_position_exc", "Failed to apply initial window position")

    # Skia / GL setup
    gpu_enabled = False
    gr_context = None
    GL = None
    skia = get_skia(raise_if_missing=False)
    if renderer == "cpu":
        # Software/raster renderer requested: skip GPU initialization entirely.
        logger.info("renderer='cpu': using software (raster) rendering")
    elif skia is None:
        if renderer == "gpu":
            raise RuntimeError("renderer='gpu' was requested but the Skia backend is unavailable.")
        warning_once(
            logger,
            "pyglet_renderer_skia_unavailable",
            "Skia unavailable; using software (raster) rendering",
        )
    else:
        try:
            from OpenGL import GL as _GL  # type: ignore

            GL = _GL
        except Exception:
            debug_once(logger, "pyglet_opengl_import_exc", "Failed to import OpenGL.GL")
            GL = None

        try:
            gr_context = skia.GrDirectContext.MakeGL()
        except Exception:
            debug_once(logger, "pyglet_grdirectcontext_makegl_exc", "GrDirectContext.MakeGL() failed")
            gr_context = None
        if gr_context is None:
            try:
                gr_context = skia.GrDirectContext.MakeGL(None)
            except Exception:
                debug_once(logger, "pyglet_grdirectcontext_makegl_none_exc", "GrDirectContext.MakeGL(None) failed")
                gr_context = None

        gpu_enabled = gr_context is not None and GL is not None
        if not gpu_enabled:
            if renderer == "gpu":
                raise RuntimeError(
                    "renderer='gpu' was requested but the GPU backend could not be initialized "
                    "(GrDirectContext.MakeGL failed or OpenGL is unavailable). This environment "
                    "may lack a usable GPU or OpenGL context."
                )
            # renderer == "auto": degrade to software rendering.
            warning_once(
                logger,
                "pyglet_renderer_auto_gpu_unavailable",
                "GPU renderer unavailable; falling back to software (raster) rendering",
            )

    def _recreate_gl_context(reason: str) -> None:
        nonlocal gr_context, gpu_enabled
        if skia is None or GL is None:
            return
        try:
            gr_context = skia.GrDirectContext.MakeGL()
            if gr_context is None:
                gr_context = skia.GrDirectContext.MakeGL(None)
            gpu_enabled = gr_context is not None and GL is not None
            # The cached full frame is a GPU image bound to the old context; it is
            # invalid on the new one. Drop it and force a fresh full paint so the
            # next frame re-snapshots against the recreated context.
            setattr(win, "_gpu_frame_cache", None)
            setattr(win, "_gpu_frame_cache_size", None)
            setattr(win, "_paint_dirty", True)
        except Exception:
            gpu_enabled = False
            exception_once(logger, "pyglet_recreate_gl_context_exc", "Failed to recreate GL context")

    def _should_auto_recreate(raw_w: int, raw_h: int, logical_w: int, logical_h: int, scale: float) -> bool:
        if scale <= 1.0:
            return False
        if last_resize_raw is None or last_resize_logical is None:
            return False
        prev_raw_w, prev_raw_h = last_resize_raw
        prev_log_w, prev_log_h = last_resize_logical
        if prev_raw_w <= 0 or prev_raw_h <= 0 or prev_log_w <= 0 or prev_log_h <= 0:
            return False
        RAW_GROW_THRESHOLD = 1.2
        LOGICAL_SHRINK_THRESHOLD = 0.85
        raw_area = raw_w * raw_h
        prev_raw_area = prev_raw_w * prev_raw_h
        logical_area = logical_w * logical_h
        prev_logical_area = prev_log_w * prev_log_h
        raw_grew = raw_area >= int(prev_raw_area * RAW_GROW_THRESHOLD)
        logical_shrank = logical_area <= int(prev_logical_area * LOGICAL_SHRINK_THRESHOLD)
        return raw_grew and logical_shrank

    _install_ime_patch(window, win)
    _install_text_command_patch()
    _install_file_drop_patch()
    _install_first_mouse_patch(window, win)
    accessibility = _install_accessibility(window, win)

    if sys.platform == "win32":
        # A close request can just hide the window. is_open turns false on
        # actual close, while the HWND and its GL context are still valid.
        def release_on_close(is_open: bool) -> None:
            if is_open:
                return
            subscription.dispose()
            if accessibility is not None:
                accessibility.detach()
            if gr_context is None:
                return

            # A collected Skia context can call GL after pyglet has destroyed
            # the window. Release it here, on its own context.
            previous = pyglet.gl.current_context
            try:
                window.switch_to()
                win._gpu_frame_cache = None
                win._gpu_frame_cache_size = None
                gr_context.releaseResourcesAndAbandonContext()
            except Exception:
                gr_context.abandonContext()
                exception_once(logger, "pyglet_release_gl_context_exc", "Failed to release the window's GL resources")
            finally:
                if previous is not None and previous is not pyglet.gl.current_context:
                    previous.set_current()

        # A ViewModel that opens this window in its constructor can stop before the window closes.
        subscription = win.is_open._attach(release_on_close)

    if show_on_create:
        try:
            win._show_os_window()
        except Exception:
            exception_once(logger, "pyglet_show_window_exc", "Failed to show the window")

    def _update_app_size_from_window(source: str, width: int, height: int) -> None:
        nonlocal last_resize_raw, last_resize_logical, last_pixel_ratio
        nonlocal auto_recreate_always, auto_recreate_probe_used
        changed = True
        try:
            try:
                fb_w, fb_h = window.get_framebuffer_size()
                raw_w, raw_h = int(fb_w), int(fb_h)
            except Exception:
                raw_w, raw_h = int(width), int(height)

            # Ignore minimize/hidden 0-size events to avoid collapsing layout.
            if raw_w <= 0 or raw_h <= 0:
                return

            try:
                last_pixel_ratio = float(window.get_pixel_ratio())
            except Exception:
                last_pixel_ratio = None
            scale = _effective_scale()
            win._window_unit_ratio = _window_unit_ratio()
            # Rounded up: the render target covers the framebuffer.
            logical_w = max(1, int(math.ceil(raw_w / scale - 1e-6)))
            logical_h = max(1, int(math.ceil(raw_h / scale - 1e-6)))

            prev_scale = win._scale
            win.width = logical_w
            win.height = logical_h
            win._set_scale(scale)

            if (
                not auto_recreate_always
                and gpu_enabled
                and _should_auto_recreate(raw_w, raw_h, logical_w, logical_h, scale)
            ):
                if auto_recreate_probe_used:
                    auto_recreate_always = True
                else:
                    auto_recreate_probe_used = True
                _recreate_gl_context("auto-resize")

            changed = (
                (raw_w, raw_h) != last_resize_raw
                or (win.width, win.height) != last_resize_logical
                or prev_scale != scale
            )
            last_resize_raw = (raw_w, raw_h)
            last_resize_logical = (win.width, win.height)

        except Exception:
            exception_once(logger, "pyglet_on_resize_set_size_exc", "Failed to set win.width/win.height")

        if not changed:
            return
        try:
            win.invalidate(immediate=True)
        except Exception:
            exception_once(logger, "pyglet_on_resize_invalidate_exc", "win.invalidate raised")

    @window.event
    def on_draw():
        # The tree is pushed after a frame that changed something; a frame
        # that only re-presents has nothing new to say.
        dirty = bool(getattr(win, "_dirty", False)) or getattr(win, "_last_image", None) is None
        _draw_frame()
        if accessibility is not None and dirty:
            accessibility.sync()

    def _draw_frame():
        nonlocal gpu_enabled
        try:
            # IME state is per window: each window publishes its own geometry
            # into its own IMEManager, focused or not.
            wx, wy = window.get_location()
            win.ime.update_window_info(wx, wy, window.width, window.height)
        except Exception:
            exception_once(logger, "pyglet_on_draw_ime_update_exc", "IME window info update raised")

        try:
            win_w = int(getattr(window, "width", 0))
            win_h = int(getattr(window, "height", 0))
        except Exception:
            win_w = 0
            win_h = 0
        # Compare pyglet's readings with the readings of the last update: win holds
        # logical sizes and a DPI-derived scale, which differ from them off 100%.
        try:
            pixel_ratio_changed = float(window.get_pixel_ratio()) != last_pixel_ratio
        except Exception:
            pixel_ratio_changed = False

        if (win_w and win_h) and ((win_w, win_h) != last_resize_raw or pixel_ratio_changed):
            _update_app_size_from_window("on_draw", win_w, win_h)

        if gpu_enabled and gr_context is not None and GL is not None:
            try:
                ok = bool(draw_gpu_frame(win, gr_context, GL, skia))
            except Exception as exc:
                # The layout and the paint of the tree run inside, the app's widgets among it.
                owner = type(win.root).__name__
                exception_once_per_exc(logger, f"pyglet_on_draw_gpu_frame_exc:{owner}", "draw_gpu_frame raised")
                report_contained(exc, owner=owner, site="frame")
                ok = False
            if ok:
                return
            if renderer == "gpu":
                logger.error("renderer='gpu': GPU frame rendering failed")
                raise RendererError("renderer='gpu' was requested but GPU frame rendering failed.")
            gpu_enabled = False

        if getattr(win, "_dirty", False) or getattr(win, "_last_image", None) is None:
            _draw_raster_frame(win, skia)

        # Cleared even with no frame to present: pyglet flips the back buffer
        # after every draw, and an unpainted one shows garbage.
        try:
            window.clear()
        except Exception:
            exception_once(logger, "pyglet_on_draw_window_clear_exc", "window.clear raised")

        _present_raster_frame(win, renderer)

    @window.event
    def on_show():
        try:
            setattr(win, "_last_image", None)
        except Exception:
            pass
        try:
            _update_app_size_from_window("on_show", window.width, window.height)
        except Exception:
            exception_once(logger, "pyglet_on_show_resize_exc", "Failed to sync size on show")
        # On-demand drawing skips frames while clean, so a newly shown window
        # (which may have a discarded/undefined back buffer) must explicitly
        # request a repaint rather than relying on a cadence frame arriving.
        # The tree content is unchanged, so the GPU path may re-blit its cached
        # full frame (content=False) instead of re-walking the tree.
        try:
            win.invalidate(immediate=True, content=False)
        except Exception:
            exception_once(logger, "pyglet_on_show_invalidate_exc", "win.invalidate raised")

    @window.event
    def on_hide():
        pass

    @window.event
    def on_activate():
        try:
            win._set_os_active(True)
        except Exception:
            exception_once(logger, "pyglet_on_activate_os_active_exc", "OS-active focus hook raised")
        if accessibility is not None:
            accessibility.set_view_focused(True)
        # Best-effort keep-above: a parent activated while a modal child is
        # open hands the OS focus back to the child (the parent's input is
        # blocked anyway).
        try:
            modal_child = win._modal_child()
            if modal_child is not None:
                child_os = getattr(modal_child, "_window", None)
                if child_os is not None and hasattr(child_os, "activate"):
                    child_os.activate()
        except Exception:
            exception_once(logger, "pyglet_on_activate_modal_child_exc", "Modal child activate raised")
        try:
            setattr(win, "_last_image", None)
        except Exception:
            pass
        try:
            _update_app_size_from_window("on_activate", window.width, window.height)
        except Exception:
            exception_once(logger, "pyglet_on_activate_resize_exc", "Failed to sync size on activate")
        # Regaining focus can follow the compositor discarding our surface; force
        # a repaint so on-demand drawing does not leave a stale frame on screen.
        # The tree content is unchanged, so the GPU path may re-blit its cached
        # full frame (content=False) instead of re-walking the tree.
        try:
            win.invalidate(immediate=True, content=False)
        except Exception:
            exception_once(logger, "pyglet_on_activate_invalidate_exc", "win.invalidate raised")

    @window.event
    def on_deactivate():
        # Focus left the window, so key-up events for anything currently held
        # will be delivered to another win and never reach us. Clear the
        # authoritative modifier-key mask and the Escape latch so a key released
        # while inactive cannot leave permanently-wrong state behind.
        try:
            win._set_os_active(False)
        except Exception:
            exception_once(logger, "pyglet_on_deactivate_os_active_exc", "OS-active focus hook raised")
        if accessibility is not None:
            accessibility.set_view_focused(False)
        # After the model committed its pending composition (in _set_os_active):
        # drop the OS input method's conversation for this window, so refocusing
        # it later cannot resume marked text the widget no longer holds.
        _discard_ime_conversation(window)
        try:
            win._clear_modifier_keys()
        except Exception:
            exception_once(logger, "pyglet_on_deactivate_clear_modifier_keys_exc", "Failed to clear modifier-key mask")

    @window.event
    def on_resize(width, height):
        if auto_recreate_always and gpu_enabled:
            _recreate_gl_context("resize")
        _update_app_size_from_window("on_resize", width, height)

    win._ui_scale_sink = lambda: _update_app_size_from_window("ui_scale", window.width, window.height)

    def _to_logical(x: int, y: int) -> tuple[int, int]:
        scale = float(win._scale)
        x_log = int(x / scale)
        y_log = int(y / scale)
        y_conv = int(getattr(win, "height", 0)) - y_log
        return x_log, y_conv

    def _normalize_scroll_delta(scroll_x: float, scroll_y: float) -> tuple[float, float]:
        """Normalize Pyglet raw scroll values to the win convention.

        Convention: positive scroll_y = move content downward (offset increases),
        positive scroll_x = move content rightward (offset increases).

        On macOS, Pyglet negates AppKit's ``deltaY`` so vertical values already
        match the win convention, but ``deltaX`` is passed through with AppKit's
        native sign, which is opposite to the win convention.  Negate scroll_x to
        compensate while leaving scroll_y unchanged.  On Windows and Linux,
        Pyglet reports scroll_y > 0 for wheel-forward (up), which is opposite to
        the win convention, so both axes are negated.
        """
        if sys.platform == "darwin":
            return -scroll_x, scroll_y
        # Windows and Linux: negate to match win convention
        return -scroll_x, -scroll_y

    @window.event
    def on_mouse_press(x, y, button, modifiers):
        x_log, y_conv = _to_logical(x, y)
        button_n = _normalize_mouse_button(button)
        modifier_keys = _normalize_modifiers(modifiers)
        # Dev-only: a chorded press is a source jump, and while a mode is
        # latched any press is the human aiming a mark or a drag. Either
        # is consumed *before* dispatch -- letting it through would fire the
        # button they were merely pointing at.
        if _dev_consumed(win, "on_mouse_press", win, x_log, y_conv, modifier_keys):
            return True
        try:
            win._dispatch_mouse_press(x_log, y_conv, button=button_n, modifier_keys=modifier_keys)
        except Exception:
            exception_once(logger, "pyglet_on_mouse_press_dispatch_exc", "Mouse press dispatch raised")
        # Dev-only: record the human's click for the interaction journal.
        # Only the real input path reaches here; the agent's synthesized
        # clicks enter below at ``_dispatch_*``, so this captures the human alone.
        recorder = getattr(win, "_interaction_recorder", None)
        if recorder is not None:
            try:
                recorder.on_mouse_press(win, x_log, y_conv)
            except Exception:
                exception_once(logger, "pyglet_on_mouse_press_record_exc", "Interaction record raised")

    @window.event
    def on_mouse_release(x, y, button, modifiers):
        x_log, y_conv = _to_logical(x, y)
        button_n = _normalize_mouse_button(button)
        modifier_keys = _normalize_modifiers(modifiers)
        # Dev-only: release is where a jump or a mark resolves -- travel
        # distance tells a click from a drag.
        if _dev_consumed(win, "on_mouse_release", win, x_log, y_conv, modifier_keys):
            return True
        try:
            win._dispatch_mouse_release(x_log, y_conv, button=button_n, modifier_keys=modifier_keys)
        except Exception:
            exception_once(logger, "pyglet_on_mouse_release_dispatch_exc", "Mouse release dispatch raised")

    @window.event
    def on_mouse_motion(x, y, dx, dy):
        x_log, y_conv = _to_logical(x, y)
        # Dev-only: tracks the pick candidate under the cursor for the overlay's
        # hover highlight.
        if _dev_consumed(win, "on_mouse_motion", win, x_log, y_conv):
            return True
        try:
            # pyglet's move reports no modifiers, so the window fills in the keys it holds.
            win._dispatch_mouse_motion(x_log, y_conv)
        except Exception:
            exception_once(logger, "pyglet_on_mouse_motion_dispatch_exc", "Mouse motion dispatch raised")

    @window.event
    def on_mouse_drag(x, y, dx, dy, buttons, modifiers):
        x_log, y_conv = _to_logical(x, y)
        buttons_n = _normalize_mouse_buttons(buttons)
        modifier_keys = _normalize_modifiers(modifiers)
        # Dev-only: a drag mid-mark is the human sweeping out a region.
        # Routed to the same hook as a plain move, which tells the two apart by
        # whether a press is outstanding.
        if _dev_consumed(win, "on_mouse_motion", win, x_log, y_conv, modifier_keys):
            return True
        try:
            win._dispatch_mouse_motion(x_log, y_conv, buttons=buttons_n, modifier_keys=modifier_keys)
        except Exception:
            exception_once(logger, "pyglet_on_mouse_drag_dispatch_exc", "Mouse drag dispatch raised")

    @window.event
    def on_mouse_scroll(x, y, scroll_x, scroll_y):
        x_log, y_conv = _to_logical(x, y)
        scroll_x_n, scroll_y_n = _normalize_scroll_delta(scroll_x, scroll_y)
        # Dev-only: the wheel must not move the app under an open list.
        if _dev_consumed(win, "on_mouse_scroll", win, x_log, y_conv, scroll_x_n, scroll_y_n):
            return True
        handler = None
        try:
            handler = win._dispatch_mouse_scroll(x_log, y_conv, scroll_x_n, scroll_y_n)
        except Exception:
            exception_once(logger, "pyglet_on_mouse_scroll_dispatch_exc", "Mouse scroll dispatch raised")
        # Dev-only: record the human's scroll for the interaction journal.
        # The recorder takes the *consuming region* the dispatch returned, so a
        # wheel event no region took is dropped -- nothing moved to report.
        recorder = getattr(win, "_interaction_recorder", None)
        if recorder is not None:
            try:
                recorder.on_mouse_scroll(handler, scroll_x_n, scroll_y_n)
            except Exception:
                exception_once(logger, "pyglet_on_mouse_scroll_record_exc", "Interaction record raised")

    @window.event
    def on_file_drop(x, y, paths):
        # AppKit reports a drop in points, the other events in device pixels.
        ratio = _window_unit_ratio()
        x_log, y_conv = _to_logical(x * ratio, y * ratio)
        if _dev_consumed(win, "on_file_drop", win, x_log, y_conv, paths):
            return True
        try:
            win._dispatch_file_drop(x_log, y_conv, paths)
        except Exception:
            exception_once(logger, "pyglet_on_file_drop_dispatch_exc", "File drop dispatch raised")

    @window.event
    def on_key_press(symbol, modifiers):
        key_name, modifier_keys = _normalize_key(symbol, modifiers)
        if x11_modifier_keys is not None:
            modifier_keys = x11_modifier_keys.after_key(symbol, modifier_keys, pressed=True)

        try:
            win._set_modifier_keys(modifier_keys)
        except Exception:
            exception_once(logger, "pyglet_on_key_press_set_modifier_keys_exc", "Failed to update modifier-key mask")

        if ime_keys.erased_all(key_name, modifier_keys):
            on_ime_composition("", 0, 0)
        # Passed on, an Escape that cancels a conversion would close the dialog the
        # text field is in, and an Enter that confirms one would submit.
        ime_took_key = ime_keys.takes_press(key_name, modifier_keys)
        if ime_took_key and key_name == "escape":
            return True

        # Dev-only: the modes own their Ctrl+Shift chords, and every key while
        # one is latched. Checked before the recorder and the escape latch so a
        # mode's own exit key reaches it rather than closing a dialog behind it.
        #
        # Returning ``True`` is load-bearing, not tidiness: pyglet treats a falsy
        # return as "not handled" and runs the next handler in the stack, whose
        # default ESC behaviour closes the window. Falling out of here without a
        # value would quit the win on the mode's own exit key.
        if _dev_consumed(win, "on_key_press", win, key_name, modifier_keys):
            return True
        # Checked after the modes: their inline field tells its confirming Enter itself.
        if ime_took_key:
            return True

        # Dev-only: record semantic keys (shortcuts / navigation) for the
        # interaction journal. Recorded here -- before dispatch -- so escape is
        # captured too; the recorder drops bare typing and
        # any key the focused field types, so field content never enters the journal.
        recorder = getattr(win, "_interaction_recorder", None)
        if recorder is not None:
            try:
                into_text = win._text_input_claims(key_name, modifier_keys)
                recorder.on_key_press(key_name, modifier_keys, into_text=into_text)
            except Exception:
                exception_once(logger, "pyglet_on_key_press_record_exc", "Interaction record raised")

        try:
            handled = bool(win._dispatch_key_press(key_name, modifier_keys))
        except Exception:
            exception_once(logger, "pyglet_on_key_press_dispatch_exc", "Key press dispatch raised")
            handled = False

        if debug_keys:
            kn = str(key_name).strip().lower()
            if not debug_keys_filter or kn in debug_keys_filter:
                ts = time.perf_counter()
                print(f"[nuiitivet] key_press t={ts:.6f} key={kn} mods={modifier_keys} handled={handled}")

        if handled:
            try:
                win.invalidate()
            except Exception:
                exception_once(logger, "pyglet_on_key_press_invalidate_exc", "win.invalidate raised")
            # Tell pyglet the event was handled so default handlers (e.g. ESC-to-exit)
            # do not run.
            return True
        # pyglet's own default closes the window on Escape; the app decides
        # what Escape does, so nothing it leaves alone reaches that default.
        return str(key_name).strip().lower() == "escape"

    @window.event
    def on_key_release(symbol, modifiers):
        key_name, modifier_keys = _normalize_key(symbol, modifiers)
        if x11_modifier_keys is not None:
            modifier_keys = x11_modifier_keys.after_key(symbol, modifier_keys, pressed=False)

        try:
            win._set_modifier_keys(modifier_keys)
        except Exception:
            exception_once(logger, "pyglet_on_key_release_set_modifier_keys_exc", "Failed to update modifier-key mask")

        ime_took_key = ime_keys.takes_release(key_name)

        # Dev-only: a latched mode consumed the press, so its release must not
        # reach the focused widget on its own.
        if _dev_consumed(win, "on_key_release", win, key_name, modifier_keys):
            return True
        if ime_took_key:
            return True

        try:
            # The release of an Escape press a back action took runs it inside
            # _dispatch_key_release; every other release is delivered to the
            # focused node. No press is ever synthesized from a release.
            handled = bool(win._dispatch_key_release(key_name, modifier_keys))
        except Exception:
            exception_once(logger, "pyglet_on_key_release_dispatch_exc", "Key release dispatch raised")
            handled = False

        if debug_keys:
            kn = str(key_name).strip().lower()
            if not debug_keys_filter or kn in debug_keys_filter:
                ts = time.perf_counter()
                print(f"[nuiitivet] key_release t={ts:.6f} key={kn} mods={modifier_keys} handled={handled}")

        if handled:
            try:
                win.invalidate()
            except Exception:
                exception_once(logger, "pyglet_on_key_release_invalidate_exc", "win.invalidate raised")
            return True
        return False

    @window.event
    def on_text(text):
        enter_told = ime_keys.note_text(text)
        if _dev_consumed(win, "on_text", win, text):
            try:
                win.invalidate()
            except Exception:
                exception_once(logger, "pyglet_on_text_invalidate_exc", "win.invalidate raised")
            return True
        try:
            handled = bool(win._dispatch_text(text))
        except Exception:
            exception_once(logger, "pyglet_on_text_dispatch_exc", "Text dispatch raised")
            handled = False
        if enter_told:
            # After a commit the field holds back the next Enter as the confirming one, which it never gets.
            win._commit_ime_composition()
        # Dev-only: record a content-free "typed here" marker. Only the
        # printable/non-control payload counts as typing -- Enter/Tab emit control
        # characters (\r, \t) through on_text on some platforms, which would leave
        # a phantom "text" marker beside every commit. The text itself is never
        # passed to the recorder, so field values never leak; we branch on it only
        # to tell real typing from a control key.
        recorder = getattr(win, "_interaction_recorder", None)
        if recorder is not None and any(ch.isprintable() for ch in text):
            try:
                recorder.on_text()
            except Exception:
                exception_once(logger, "pyglet_on_text_record_exc", "Interaction record raised")
        if handled:
            try:
                win.invalidate()
            except Exception:
                exception_once(logger, "pyglet_on_text_invalidate_exc", "win.invalidate raised")

    @window.event
    def on_text_motion(motion):
        ime_keys.note_command()
        motion_code = _normalize_text_motion(motion)
        if motion_code is None:
            return
        if _dev_consumed(win, "on_text_motion", win, motion_code, False):
            try:
                win.invalidate()
            except Exception:
                exception_once(logger, "pyglet_on_text_motion_invalidate_exc", "win.invalidate raised")
            return True
        try:
            handled = bool(win._dispatch_text_motion(motion_code, select=False))
        except Exception:
            exception_once(logger, "pyglet_on_text_motion_dispatch_exc", "Text motion dispatch raised")
            handled = False
        if handled:
            try:
                win.invalidate()
            except Exception:
                exception_once(logger, "pyglet_on_text_motion_invalidate_exc", "win.invalidate raised")

    @window.event
    def on_text_motion_select(motion):
        ime_keys.note_command()
        motion_code = _normalize_text_motion(motion)
        if motion_code is None:
            return
        if _dev_consumed(win, "on_text_motion", win, motion_code, True):
            try:
                win.invalidate()
            except Exception:
                exception_once(logger, "pyglet_on_text_motion_invalidate_exc", "win.invalidate raised")
            return True
        try:
            handled = bool(win._dispatch_text_motion(motion_code, select=True))
        except Exception:
            exception_once(logger, "pyglet_on_text_motion_select_dispatch_exc", "Text motion select dispatch raised")
            handled = False
        if handled:
            try:
                win.invalidate()
            except Exception:
                exception_once(logger, "pyglet_on_text_motion_select_invalidate_exc", "win.invalidate raised")

    @window.event
    def on_ime_composition(text, start, length):
        if _dev_consumed(win, "on_ime_composition", win, text, start, length):
            ime_keys.note_composition(text, start, length)
            try:
                win.invalidate()
            except Exception:
                exception_once(logger, "pyglet_on_ime_composition_invalidate_exc", "win.invalidate raised")
            return True
        try:
            handled = bool(win._dispatch_ime_composition(text, start, length))
        except Exception:
            exception_once(logger, "pyglet_on_ime_composition_dispatch_exc", "IME composition dispatch raised")
            handled = False
        if handled:
            ime_keys.note_composition(text, start, length)
            try:
                win.invalidate()
            except Exception:
                exception_once(logger, "pyglet_on_ime_composition_invalidate_exc", "win.invalidate raised")

    @window.event
    def on_close():
        # The OS close button routes through the Window's close_action policy
        # ("close" | "hide"); the App's exit policy decides whether the app
        # exits after an actual close.
        try:
            win._handle_close_request()
        except Exception:
            exception_once(logger, "pyglet_on_close_exc", "Window close request raised")
        return True

    # The window was shown before on_show was wired, and an idle loop draws only on request.
    win.invalidate()


def _draw_raster_frame(app: Any, skia: Any) -> bool:
    try:
        img: Any
        render_frame = getattr(app, "_render_display_frame", None)
        if callable(render_frame):
            scale = float(getattr(app, "_scale", 1.0))
            snapshot = render_frame(scale=scale)

            # Fast path: avoid PNG encode/decode and upload raw pixels directly.
            # skia.Image.tobytes() returns RGBA (top-to-bottom).
            if hasattr(snapshot, "tobytes") and callable(getattr(snapshot, "tobytes")):
                rgba = snapshot.tobytes()
                width = int(snapshot.width())
                height = int(snapshot.height())
                pitch = -width * 4
                img = pyglet.image.ImageData(width, height, "RGBA", rgba, pitch=pitch)
            else:
                png_bytes = app._render_to_png_bytes()
                buf = io.BytesIO(png_bytes)
                img = pyglet.image.load("", file=buf)
        else:
            png_bytes = app._render_to_png_bytes()
            buf = io.BytesIO(png_bytes)
            img = pyglet.image.load("", file=buf)

        setattr(app, "_last_image", img)
        setattr(app, "_dirty", False)
        return True
    except Exception:
        exception_once(logger, "pyglet_draw_raster_frame_exc", "Failed to draw raster frame")
        return False


def _present_raster_frame(win: Any, renderer: RendererMode) -> None:
    """Blit the raster frame held in ``win._last_image`` onto the window.

    Does nothing when no frame has been drawn yet.

    Raises:
        RendererError: The blit raised. The original exception is chained.
    """
    img = getattr(win, "_last_image", None)
    if img is None:
        return
    try:
        img.blit(0, 0)
    except Exception as exc:
        # The raster path is the last renderer left when this runs, so a frame
        # it cannot present leaves nothing to fall back to; a swallowed error
        # here is a blank window that looks healthy.
        logger.error("renderer=%r: the raster path could not present a frame (image.blit raised)", renderer)
        raise RendererError(f"renderer={renderer!r}: the raster path could not present a frame.") from exc


def _install_ime_patch(window: object, win: object) -> None:
    """Install the platform IME hook for one OS window.

    ``window`` is the pyglet window, ``win`` the nuiitivet Window model whose
    per-window :class:`~nuiitivet.platform.ime.IMEManager` the hook reads.
    """
    try:
        import sys

        if sys.platform == "darwin":
            from .ime.macos import install_patch

            install_patch(window, win)
        elif sys.platform == "win32":
            from .ime.windows import install_patch

            install_patch(window, win)
        elif sys.platform == "linux":
            from .ime.linux import install_patch

            install_patch(window, win)
    except Exception:
        exception_once(logger, "pyglet_install_ime_patch_exc", "Failed to install IME patch")


def _install_text_command_patch() -> None:
    """macOS: raise text motions for the caret keys pyglet drops. No-op off macOS."""
    try:
        if sys.platform == "darwin":
            from .text_commands_macos import install_patch

            install_patch()
    except Exception:
        exception_once(logger, "pyglet_install_text_command_patch_exc", "Failed to install the text command patch")


def _install_file_drop_patch() -> None:
    """macOS: answer a file drop as accepted, so Finder does not slide it back. No-op off macOS."""
    try:
        if sys.platform == "darwin":
            from .file_drop_macos import install_patch

            install_patch()
    except Exception:
        exception_once(logger, "pyglet_install_file_drop_patch_exc", "Failed to install the file drop patch")


def _appkit_event_time() -> Optional[float]:
    """macOS: the timestamp of the event being handled, or ``None`` outside one. Always ``None`` off macOS."""
    try:
        if sys.platform == "darwin":
            from .text_commands_macos import _event_time

            return _event_time()
    except Exception:
        exception_once(logger, "pyglet_appkit_event_time_exc", "Failed to read the AppKit event's timestamp")
    return None


def _discard_ime_conversation(window: object) -> None:
    """Drop the OS input method's pending conversation for ``window``.

    Called on OS focus loss, and when the focus leaves a text input with a
    composition open, after the model side committed it: without this, the
    input method resumes marked text that the widget already turned into
    committed text. No-op on platforms without an implementation.
    """
    try:
        import sys

        if sys.platform == "darwin":
            from .ime.macos import discard_conversation

            discard_conversation(window)
        elif sys.platform == "win32":
            from .ime.windows import discard_conversation

            discard_conversation(window)
    except Exception:
        exception_once(logger, "pyglet_discard_ime_conversation_exc", "Failed to discard IME conversation")


# The pyglet window event an accessibility action is posted as; its one
# argument is the callable to run.
_ACCESSIBILITY_ACTION_EVENT = "on_accessibility_action"


def _install_accessibility(window: Any, win: Any) -> Any:
    """Hand ``win``'s semantics tree to the OS through AccessKit, where a bridge exists.

    Returns the bridge, or ``None`` on a platform without one or when the
    install fails; the app runs on without accessibility either way. The
    window must not have been shown yet.
    """
    if sys.platform not in ("darwin", "win32", "linux"):
        return None
    try:
        from .accessibility import AccessKitBridge

        if sys.platform == "darwin":
            from .accessibility_macos import install
        elif sys.platform == "win32":
            from .accessibility_windows import install
        else:
            from .accessibility_linux import install

        # An action, or on Linux the first ask, may arrive on another thread.
        # A posted event runs on the loop's thread and wakes the loop.
        if _ACCESSIBILITY_ACTION_EVENT not in pyglet.window.Window.event_types:
            pyglet.window.Window.register_event_type(_ACCESSIBILITY_ACTION_EVENT)
        setattr(window, _ACCESSIBILITY_ACTION_EVENT, lambda run: run())
        platform_loop = pyglet.app.platform_event_loop

        bridge = AccessKitBridge(
            win,
            pixel_ratio=lambda: float(win.pixel_ratio),
            defer=lambda run: platform_loop.post_event(window, _ACCESSIBILITY_ACTION_EVENT, run),
        )
        install(window, bridge)
        bridge.set_view_focused(True)
        return bridge
    except Exception:
        exception_once(logger, "pyglet_install_accessibility_exc", "Failed to install the accessibility bridge")
        return None


def _install_first_mouse_patch(window: object, win: object) -> None:
    """macOS: patch ``acceptsFirstMouse:`` so the activating click is delivered.

    ``window`` is the pyglet window, ``win`` the nuiitivet Window model whose
    ``accepts_first_mouse`` decides the answer. No-op off macOS.
    """
    try:
        if sys.platform == "darwin":
            from .first_mouse_macos import install_patch

            install_patch(window, bool(getattr(win, "accepts_first_mouse", True)))
    except Exception:
        exception_once(
            logger,
            "pyglet_install_first_mouse_patch_exc",
            "Failed to install acceptsFirstMouse patch",
        )


def _patch_pyglet_cocoa_view() -> None:
    try:
        import sys

        if sys.platform != "darwin":
            return

        from pyglet.window.cocoa import pyglet_view
        from pyglet.libs.darwin.cocoapy import runtime

        # Patch ObjCInstance.__getattr__ to handle missing _window on PygletView
        # This is needed because ToggleFullScreen (and other window ops) can cause
        # PygletView to receive events while temporarily detached or recreated,
        # leading to missing _window attribute on the ObjCInstance wrapper.
        if not getattr(runtime, "_nuiitivet_getattr_patched", False):
            original_getattr = runtime.ObjCInstance.__getattr__

            class DummyWindow:
                def __setattr__(self, key, value):
                    pass

                def __getattr__(self, key):
                    # Return a dummy callable that does nothing, to handle method calls
                    return lambda *args, **kwargs: None

            dummy_window = DummyWindow()

            def safe_getattr(self, name):
                try:
                    return original_getattr(self, name)
                except AttributeError:
                    if name == "_window":
                        try:
                            if self.objc_class.name == b"PygletView":
                                return dummy_window
                        except Exception:
                            pass
                    raise

            runtime.ObjCInstance.__getattr__ = safe_getattr  # type: ignore[method-assign]
            setattr(runtime, "_nuiitivet_getattr_patched", True)

        if getattr(pyglet_view, "_nuiitivet_patched", False):
            return

        original_getMousePosition = pyglet_view.getMousePosition

        def safe_getMousePosition(self, nsevent):
            # Check for _window. If patched getattr returns dummy, check if it's the dummy.
            # Or just let it proceed, as dummy.context will be None and getMousePosition handles that.
            if not hasattr(self, "_window"):
                return 0, 0
            return original_getMousePosition(self, nsevent)

        pyglet_view.getMousePosition = safe_getMousePosition
        setattr(pyglet_view, "_nuiitivet_patched", True)

    except ImportError:
        pass
    except Exception:
        exception_once(logger, "pyglet_cocoa_view_patch_exc", "Failed to patch pyglet cocoa view")


def _normalize_modifiers(pyglet_modifiers: int) -> int:
    """Translate a pyglet modifier bitmask into nuiitivet's MOD_* mask."""
    try:
        keymod = pyglet.window.key

        modifier_keys = 0
        if pyglet_modifiers & keymod.MOD_SHIFT:
            modifier_keys |= MOD_SHIFT
        if pyglet_modifiers & keymod.MOD_CTRL:
            modifier_keys |= MOD_CTRL
        if pyglet_modifiers & keymod.MOD_ALT:
            modifier_keys |= MOD_ALT
        # Map Command to META on macOS
        if pyglet_modifiers & getattr(keymod, "MOD_COMMAND", 0):
            modifier_keys |= MOD_META
        return modifier_keys
    except Exception:
        exception_once(logger, "pyglet_normalize_modifiers_exc", "Failed to normalize modifier mapping")
        return 0


def _normalize_mouse_button(pyglet_button: int) -> Optional[int]:
    """Translate a single pyglet mouse button into a backend-neutral ``BUTTON_*``.

    Returns ``None`` for an unrecognized button so the event carries no button
    rather than leaking a raw pyglet value.
    """
    try:
        mouse = pyglet.window.mouse

        if pyglet_button == mouse.LEFT:
            return BUTTON_LEFT
        if pyglet_button == mouse.MIDDLE:
            return BUTTON_MIDDLE
        if pyglet_button == mouse.RIGHT:
            return BUTTON_RIGHT
    except Exception:
        exception_once(logger, "pyglet_normalize_mouse_button_exc", "Failed to normalize mouse button")
    return None


def _normalize_mouse_buttons(pyglet_buttons: int) -> int:
    """Translate a pyglet held-button bit mask into a ``BUTTON_*`` bit mask."""
    try:
        mouse = pyglet.window.mouse

        buttons = 0
        if pyglet_buttons & mouse.LEFT:
            buttons |= BUTTON_LEFT
        if pyglet_buttons & mouse.MIDDLE:
            buttons |= BUTTON_MIDDLE
        if pyglet_buttons & mouse.RIGHT:
            buttons |= BUTTON_RIGHT
        return buttons
    except Exception:
        exception_once(logger, "pyglet_normalize_mouse_buttons_exc", "Failed to normalize mouse buttons")
        return 0


def _normalize_key(symbol: int, pyglet_modifiers: int) -> tuple[str, int]:
    """Translate a pyglet key symbol and modifier mask into nuiitivet's key name and MOD_* mask.

    The modifier mask is resolved independently of the key name so that a failure
    to name the key never silently drops the modifiers, and vice versa.
    """
    modifier_keys = _normalize_modifiers(pyglet_modifiers)

    try:
        keymod = pyglet.window.key

        if symbol == keymod.TAB:
            name = "tab"
        elif symbol == keymod.SPACE:
            name = "space"
        elif symbol in (keymod.ENTER, keymod.RETURN):
            name = "enter"
        else:
            name = keymod.symbol_string(symbol).lower()
    except Exception:
        exception_once(logger, "pyglet_normalize_key_name_exc", "Failed to normalize key name")
        name = ""

    return name, modifier_keys


# The MOD_* bit each modifier key holds down.
_MODIFIER_KEY_BITS: dict[int, int] = {
    pyglet.window.key.LSHIFT: MOD_SHIFT,
    pyglet.window.key.RSHIFT: MOD_SHIFT,
    pyglet.window.key.LCTRL: MOD_CTRL,
    pyglet.window.key.RCTRL: MOD_CTRL,
    pyglet.window.key.LALT: MOD_ALT,
    pyglet.window.key.RALT: MOD_ALT,
}


class _X11ModifierKeys:
    """The modifier keys a window holds down, kept from X11's key events.

    X11 reports the modifiers held just before a key event. A modifier key's
    press lacks its own bit, and its release still carries it. This keeps the
    press state of each modifier key, so releasing one Ctrl while the other is
    held keeps Ctrl.
    """

    def __init__(self) -> None:
        self._held: set[int] = set()

    def after_key(self, symbol: int, modifier_keys: int, *, pressed: bool) -> int:
        """The MOD_* mask held once the press or release of ``symbol`` is done."""
        # The event is right about every modifier but the key's own, so one it reports up is up.
        self._held = {held for held in self._held if modifier_keys & _MODIFIER_KEY_BITS[held]}
        bit = _MODIFIER_KEY_BITS.get(symbol)
        if bit is None:
            return modifier_keys
        if pressed:
            if modifier_keys & bit and not self._holds(bit):
                # The other key of the pair went down before the window saw it.
                self._held.update(key for key, key_bit in _MODIFIER_KEY_BITS.items() if key_bit == bit)
            self._held.add(symbol)
        else:
            self._held.discard(symbol)
        if self._holds(bit):
            return modifier_keys | bit
        return modifier_keys & ~bit

    def _holds(self, bit: int) -> bool:
        return any(_MODIFIER_KEY_BITS[held] == bit for held in self._held)


def _normalize_text_motion(motion: int) -> Optional[int]:
    """Translate a pyglet text-motion constant into nuiitivet's TEXT_MOTION_* code.

    A move to the file's edge is a move to the line's. ``None`` for a motion
    nuiitivet has no code for: word and page moves, copy and paste.
    """
    # pyglet numbers its motions from 1 as nuiitivet does, so an unmapped one
    # passed through as it is would read as another motion.
    try:
        keymod = pyglet.window.key

        mapping = {
            keymod.MOTION_BACKSPACE: TEXT_MOTION_BACKSPACE,
            keymod.MOTION_DELETE: TEXT_MOTION_DELETE,
            keymod.MOTION_LEFT: TEXT_MOTION_LEFT,
            keymod.MOTION_RIGHT: TEXT_MOTION_RIGHT,
            keymod.MOTION_BEGINNING_OF_LINE: TEXT_MOTION_HOME,
            keymod.MOTION_END_OF_LINE: TEXT_MOTION_END,
            keymod.MOTION_BEGINNING_OF_FILE: TEXT_MOTION_HOME,
            keymod.MOTION_END_OF_FILE: TEXT_MOTION_END,
            keymod.MOTION_UP: TEXT_MOTION_UP,
            keymod.MOTION_DOWN: TEXT_MOTION_DOWN,
        }
        return mapping.get(int(motion))
    except Exception:
        exception_once(logger, "pyglet_normalize_text_motion_exc", "Failed to normalize text motion")
    return None
