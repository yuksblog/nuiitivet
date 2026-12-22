"""Tests for the single-instance lock, its channel and the reopen event.

The lock and the channel are exercised for real on macOS and Linux, across
processes started with ``subprocess``. The Windows ones run against a fake
Win32 in ``test_single_instance_win32.py``.
"""

from __future__ import annotations

import os
import queue
import socket
import subprocess
import sys
import textwrap
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Iterator, List, Optional, Tuple

import pytest

from nuiitivet.observable import runtime
from nuiitivet.platform import single_instance

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="flock and Unix sockets are POSIX-only")

_TIMEOUT = 5.0


class _QueueClock:
    """Collects the callbacks handed to the UI thread; the test runs them."""

    def __init__(self) -> None:
        self.scheduled: "queue.Queue[Callable[[float], None]]" = queue.Queue()

    def schedule_once(self, fn: Callable[[float], None], delay: float) -> None:
        self.scheduled.put(fn)

    def run_next(self) -> None:
        self.scheduled.get(timeout=_TIMEOUT)(0.0)

    def assert_empty(self, wait: float = 0.3) -> None:
        with pytest.raises(queue.Empty):
            self.scheduled.get(timeout=wait)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> _QueueClock:
    clock = _QueueClock()
    monkeypatch.setattr(runtime, "clock", clock)
    return clock


@pytest.fixture
def name() -> Iterator[str]:
    name = f"nuiitivet-test-{uuid.uuid4().hex[:12]}"
    yield name
    held = single_instance._held.get(name)
    if held is not None:
        held.close()


def _run(script: str, *args: str, cwd: Optional[Path] = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", textwrap.dedent(script), *args],
        capture_output=True,
        text=True,
        timeout=30,
        cwd=cwd,
    )


_TRY_LOCK = """
import sys
from nuiitivet.platform import single_instance
print(single_instance.acquire(sys.argv[1]) is not None)
"""


def _received() -> Tuple[List[Tuple[List[str], str]], Callable[[List[str], str], None]]:
    got: List[Tuple[List[str], str]] = []
    return got, lambda argv, cwd: got.append((argv, cwd))


# ---- The lock ---------------------------------------------------------------


@posix_only
def test_a_second_process_does_not_get_the_lock(name: str) -> None:
    assert single_instance.acquire(name) is not None

    result = _run(_TRY_LOCK, name)

    assert result.stdout.strip() == "False", result.stderr


@posix_only
def test_close_releases_the_lock_and_removes_the_socket(name: str) -> None:
    from nuiitivet.platform import single_instance_posix as posix

    instance = single_instance.acquire(name)
    assert instance is not None
    sock = posix.socket_path(single_instance.instance_key(name))
    assert sock.exists()

    instance.close()

    assert not sock.exists()
    assert _run(_TRY_LOCK, name).stdout.strip() == "True"


@posix_only
def test_a_crashed_holder_blocks_no_later_launch(name: str, clock: _QueueClock) -> None:
    from nuiitivet.platform import single_instance_posix as posix

    crash = """
    import os, signal, sys
    from nuiitivet.platform import single_instance
    assert single_instance.acquire(sys.argv[1]) is not None
    os.kill(os.getpid(), signal.SIGKILL)
    """
    result = _run(crash, name)
    assert result.returncode == -9, result.stderr
    stale = posix.socket_path(single_instance.instance_key(name))
    assert stale.exists()  # left behind by the killed holder

    instance = single_instance.acquire(name)

    assert instance is not None
    got, handler = _received()
    instance.start(handler)
    assert single_instance.send(name, ["app", "a.txt"], "/somewhere")
    clock.run_next()
    assert got == [(["app", "a.txt"], "/somewhere")]


def test_a_stale_socket_file_is_replaced(name: str, clock: _QueueClock) -> None:
    if sys.platform == "win32":
        pytest.skip("POSIX-only")
    from nuiitivet.platform import single_instance_posix as posix

    stale = posix.socket_path(single_instance.instance_key(name))
    dead = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    dead.bind(str(stale))
    dead.close()  # the file stays, and nothing listens on it

    instance = single_instance.acquire(name)

    assert instance is not None
    got, handler = _received()
    instance.start(handler)
    assert single_instance.send(name, ["app"], "/x")
    clock.run_next()
    assert got == [(["app"], "/x")]


def test_the_lock_file_lives_in_a_directory_private_to_the_user(name: str) -> None:
    if sys.platform == "win32":
        pytest.skip("POSIX-only")
    from nuiitivet.platform import single_instance_posix as posix

    directory = posix.runtime_dir()

    info = directory.stat()
    assert info.st_uid == os.getuid()
    assert not info.st_mode & 0o022


def test_private_temp_dir_refuses_a_directory_others_can_write(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    if sys.platform == "win32":
        pytest.skip("POSIX-only")
    else:
        from nuiitivet.platform import single_instance_posix as posix

        monkeypatch.setattr(posix.tempfile, "gettempdir", lambda: str(tmp_path))
        shared = tmp_path / f"nuiitivet-{os.getuid()}"
        shared.mkdir(mode=0o777)
        shared.chmod(0o777)

        with pytest.raises(PermissionError):
            posix._private_temp_dir()


# ---- The channel ------------------------------------------------------------


@posix_only
def test_a_launch_sends_its_argv_and_cwd(name: str, clock: _QueueClock, tmp_path: Path) -> None:
    from nuiitivet.runtime.app import App
    from nuiitivet.runtime.window import Window
    from nuiitivet.material.text import Text

    app = App(Window(content=lambda: Text("first")))
    got: List[Tuple[List[str], str]] = []
    assert app.request_single_instance_lock(name, on_second_instance=lambda argv, cwd: got.append((argv, cwd)))
    app._install_single_instance()
    second = """
    import sys
    from nuiitivet.runtime.app import App
    from nuiitivet.runtime.window import Window
    from nuiitivet.material.text import Text

    app = App(Window(content=lambda: Text("second")))
    print(app.request_single_instance_lock(sys.argv[1]))
    """

    result = _run(second, name, "report.txt", cwd=tmp_path)

    assert result.stdout.strip() == "False", result.stderr
    clock.run_next()
    assert got == [(["-c", name, "report.txt"], str(tmp_path.resolve()))]


@posix_only
def test_a_launch_before_start_is_handed_on_at_start(name: str, clock: _QueueClock) -> None:
    instance = single_instance.acquire(name)
    assert instance is not None
    assert single_instance.send(name, ["early"], "/e")
    clock.assert_empty()

    got, handler = _received()
    instance.start(handler)

    clock.run_next()
    assert got == [(["early"], "/e")]


@posix_only
def test_the_handler_runs_only_through_the_clock(name: str, clock: _QueueClock) -> None:
    instance = single_instance.acquire(name)
    assert instance is not None
    threads: List[threading.Thread] = []
    instance.start(lambda argv, cwd: threads.append(threading.current_thread()))

    assert single_instance.send(name, ["x"], "/x")
    time.sleep(0.2)
    assert threads == []

    clock.run_next()
    assert threads == [threading.current_thread()]


def test_a_malformed_message_is_dropped(name: str, clock: _QueueClock) -> None:
    if sys.platform == "win32":
        pytest.skip("POSIX-only")
    from nuiitivet.platform import single_instance_posix as posix

    instance = single_instance.acquire(name)
    assert instance is not None
    got, handler = _received()
    instance.start(handler)
    for junk in (b"not json", b'{"argv": "a", "cwd": "/"}', b"[1, 2]"):
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        client.connect(str(posix.socket_path(single_instance.instance_key(name))))
        client.sendall(junk)
        client.close()

    assert single_instance.send(name, ["ok"], "/ok")
    clock.run_next()
    assert got == [(["ok"], "/ok")]
    clock.assert_empty()


@posix_only
def test_close_ends_the_thread_and_hands_on_nothing(
    name: str, clock: _QueueClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(single_instance, "SEND_TIMEOUT", 0.2)
    instance = single_instance.acquire(name)
    assert instance is not None
    got, handler = _received()
    instance.start(handler)
    assert _listener_threads()

    instance.close()

    deadline = time.monotonic() + _TIMEOUT
    while _listener_threads() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert not _listener_threads()
    assert not single_instance.send(name, ["late"], "/l")
    clock.assert_empty()


@posix_only
def test_a_large_launch_before_start_is_read_at_once(name: str, clock: _QueueClock) -> None:
    # Far past what a Unix socket buffers: the send ends only if the holder reads before its loop runs.
    big = ["x" * 300_000]
    instance = single_instance.acquire(name)
    assert instance is not None

    assert single_instance.send(name, big, "/big")

    got, handler = _received()
    instance.start(handler)
    clock.run_next()
    assert got == [(big, "/big")]


@posix_only
def test_launches_before_start_are_handed_on_in_order(name: str, clock: _QueueClock) -> None:
    instance = single_instance.acquire(name)
    assert instance is not None
    for n in range(3):
        assert single_instance.send(name, [str(n)], "/")
    deadline = time.monotonic() + _TIMEOUT
    while len(instance._pending) < 3 and time.monotonic() < deadline:
        time.sleep(0.01)

    got, handler = _received()
    instance.start(handler)
    for _ in range(3):
        clock.run_next()
    assert got == [(["0"], "/"), (["1"], "/"), (["2"], "/")]


def _listener_threads() -> List[threading.Thread]:
    return [t for t in threading.enumerate() if t.name == "nuiitivet-single-instance"]


@posix_only
def test_the_listener_never_keeps_the_process_alive(name: str) -> None:
    script = """
    import sys
    from nuiitivet.platform import single_instance
    instance = single_instance.acquire(sys.argv[1])
    instance.start(lambda argv, cwd: None)
    print("started", flush=True)
    """

    result = _run(script, name)

    assert result.stdout.strip() == "started", result.stderr
    assert result.returncode == 0
    assert _run(_TRY_LOCK, name).stdout.strip() == "True"


@posix_only
def test_send_gives_up_when_no_holder_answers(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(single_instance, "SEND_TIMEOUT", 0.2)

    started = time.monotonic()
    assert not single_instance.send(name, ["x"], "/x")
    assert time.monotonic() - started < 2.0


def test_a_second_request_for_a_held_name_gets_the_same_lock(name: str) -> None:
    first = single_instance.acquire(name)

    assert first is not None
    assert single_instance.acquire(name) is first


# ---- Messages and keys ------------------------------------------------------


def test_instance_key_keeps_safe_characters_and_tells_names_apart() -> None:
    a = single_instance.instance_key("My App/1")
    b = single_instance.instance_key("My App:1")

    assert a.startswith("My_App_1-")
    assert a != b
    assert len(single_instance.instance_key("x" * 500)) <= 29


@pytest.mark.parametrize(
    "data",
    [b"\xff", b"null", b'{"argv": [1], "cwd": "/"}', b'{"argv": [], "cwd": 3}', b'{"cwd": "/"}'],
)
def test_decode_message_refuses_anything_but_argv_and_cwd(data: bytes) -> None:
    assert single_instance.decode_message(data) is None


def test_encode_then_decode_round_trips() -> None:
    data = single_instance.encode_message(["app", "ファイル.txt"], "/ホーム")

    assert single_instance.decode_message(data) == (["app", "ファイル.txt"], "/ホーム")


# ---- The App ----------------------------------------------------------------


class _FakeInstance:
    def __init__(self, name: str) -> None:
        self.name = name
        self.handler: Optional[Callable[[List[str], str], None]] = None
        self.closed = 0

    def start(self, handler: Callable[[List[str], str], None]) -> None:
        self.handler = handler

    def close(self) -> None:
        self.closed += 1


def _app() -> Any:
    from nuiitivet.runtime.app import App
    from nuiitivet.runtime.window import Window
    from nuiitivet.material.text import Text

    return App(Window(content=lambda: Text("x")))


def test_request_sends_argv_and_cwd_and_returns_false_when_held(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: List[Tuple[str, List[str], str]] = []

    def send(name: str, argv: List[str], cwd: str) -> bool:
        sent.append((name, argv, cwd))
        return True

    monkeypatch.setattr(single_instance, "acquire", lambda name: None)
    monkeypatch.setattr(single_instance, "send", send)
    monkeypatch.setattr(sys, "argv", ["app.py", "a.txt"])

    assert _app().request_single_instance_lock("demo") is False
    assert sent == [("demo", ["app.py", "a.txt"], os.getcwd())]


def test_a_launch_no_holder_answers_runs_once_the_lock_is_free(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeInstance("demo")
    results: List[Optional[_FakeInstance]] = [None, fake]
    monkeypatch.setattr(single_instance, "acquire", lambda name: results.pop(0))
    monkeypatch.setattr(single_instance, "send", lambda name, argv, cwd: False)
    app = _app()

    assert app.request_single_instance_lock("demo") is True
    assert app._single_instance is fake


def test_a_launch_no_holder_answers_exits_while_the_lock_is_held(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(single_instance, "acquire", lambda name: None)
    monkeypatch.setattr(single_instance, "send", lambda name, argv, cwd: False)

    assert _app().request_single_instance_lock("demo") is False


def test_the_default_reaction_shows_the_main_window(monkeypatch: pytest.MonkeyPatch) -> None:
    from nuiitivet.runtime.window import Window

    fake = _FakeInstance("demo")
    monkeypatch.setattr(single_instance, "acquire", lambda name: fake)
    summoned: List[Any] = []
    monkeypatch.setattr(Window, "show", lambda self: summoned.append(self))
    app = _app()

    assert app.request_single_instance_lock("demo") is True
    app._install_single_instance()
    assert fake.handler is not None
    fake.handler(["app"], "/")

    assert summoned == [app.main_window]


def test_the_default_reaction_shows_an_open_window_once_the_main_one_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from nuiitivet.runtime.window import Window
    from nuiitivet.material.text import Text

    fake = _FakeInstance("demo")
    monkeypatch.setattr(single_instance, "acquire", lambda name: fake)
    summoned: List[Any] = []
    monkeypatch.setattr(Window, "show", lambda self: summoned.append(self))
    app = _app()
    other = Window(content=lambda: Text("other"))
    app._windows = [other]  # the main window was closed; another stays open
    app.request_single_instance_lock("demo")
    app._install_single_instance()
    assert fake.handler is not None

    fake.handler(["app"], "/")
    app._windows = []
    fake.handler(["app"], "/")  # no window open: nothing to show, nothing raised

    assert summoned == [other]


def test_on_second_instance_replaces_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    from nuiitivet.runtime.window import Window

    fake = _FakeInstance("demo")
    monkeypatch.setattr(single_instance, "acquire", lambda name: fake)
    summoned: List[Any] = []
    monkeypatch.setattr(Window, "show", lambda self: summoned.append(self))
    got: List[Tuple[List[str], str]] = []
    app = _app()

    app.request_single_instance_lock("demo", on_second_instance=lambda argv, cwd: got.append((argv, cwd)))
    app._install_single_instance()
    assert fake.handler is not None
    fake.handler(["app", "b.txt"], "/home")

    assert got == [(["app", "b.txt"], "/home")]
    assert summoned == []


def test_a_raising_on_second_instance_never_reaches_the_listener(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeInstance("demo")
    monkeypatch.setattr(single_instance, "acquire", lambda name: fake)
    app = _app()

    def boom(argv: List[str], cwd: str) -> None:
        raise RuntimeError("boom")

    app.request_single_instance_lock("demo", on_second_instance=boom)
    app._install_single_instance()
    assert fake.handler is not None
    fake.handler([], "/")  # must not raise


def test_uninstall_releases_the_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeInstance("demo")
    monkeypatch.setattr(single_instance, "acquire", lambda name: fake)
    app = _app()
    app.request_single_instance_lock("demo")

    app._uninstall_single_instance()
    app._uninstall_single_instance()

    assert fake.closed == 1
    assert app._single_instance is None


def test_the_runner_releases_the_lock_when_the_loop_ends() -> None:
    from nuiitivet.backends.pyglet.runner import _clean_up_run

    calls: List[str] = []

    class _App:
        windows: Tuple[Any, ...] = ()

        def _uninstall_single_instance(self) -> None:
            calls.append("stop")

    _clean_up_run(_App(), object(), None)

    assert calls == ["stop"]


def test_a_request_while_running_starts_handing_on_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeInstance("demo")
    monkeypatch.setattr(single_instance, "acquire", lambda name: fake)
    app = _app()
    app._event_loop = object()

    app.request_single_instance_lock("demo")

    assert fake.handler is not None


def test_another_name_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(single_instance, "acquire", lambda name: _FakeInstance(name))
    app = _app()
    app.request_single_instance_lock("one")

    with pytest.raises(RuntimeError):
        app.request_single_instance_lock("two")


@pytest.mark.parametrize("bad, error", [(None, TypeError), ("", ValueError)])
def test_request_validates_the_name(bad: Any, error: type) -> None:
    with pytest.raises(error):
        _app().request_single_instance_lock(bad)


def test_in_a_browser_the_request_always_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    import nuiitivet.runtime.app as app_module

    monkeypatch.setattr(app_module, "is_web", lambda: True)
    monkeypatch.setattr(single_instance, "acquire", lambda name: pytest.fail("no lock in a browser"))

    assert _app().request_single_instance_lock("demo") is True


# ---- The reopen event (macOS) -----------------------------------------------


@pytest.fixture
def cocoa(monkeypatch: pytest.MonkeyPatch, load_module: Callable[[str], Any]) -> Any:
    with monkeypatch.context() as patch:
        patch.setattr(sys, "platform", "darwin")
        module = load_module("nuiitivet.platform.single_instance_cocoa")
    monkeypatch.setattr(module, "_add_method", lambda: True)
    if sys.platform != "darwin":
        # pyglet's cocoapy loads only on macOS; the mask itself is checked by a macOS-only test.
        monkeypatch.setattr(module, "_widen_event_mask", lambda: None)
    return module


def test_the_reopen_method_runs_the_handler_in_place_of_appkit(cocoa: Any) -> None:
    calls: List[str] = []

    assert cocoa._should_handle_reopen(None, None, None, False) is True
    cocoa.set_reopen_handler(lambda: calls.append("reopen"))
    assert cocoa._should_handle_reopen(None, None, None, True) is False
    assert calls == ["reopen"]
    cocoa.set_reopen_handler(None)
    assert cocoa._should_handle_reopen(None, None, None, False) is True


def test_start_hands_on_a_reopen_with_no_argv_and_this_cwd(
    cocoa: Any, monkeypatch: pytest.MonkeyPatch, clock: _QueueClock
) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    server = _FakeServer()
    instance = single_instance.SingleInstance("demo", _FakeLock(), server)
    got: List[Tuple[List[str], str]] = []

    instance.start(lambda argv, cwd: got.append((argv, cwd)))
    cocoa._should_handle_reopen(None, None, None, True)
    clock.run_next()
    instance.close()

    assert got == [([], os.getcwd())]
    assert cocoa._should_handle_reopen(None, None, None, True) is True


class _FakeLock:
    def release(self) -> None:
        pass


class _FakeServer:
    def start(self, on_message: Callable[[bytes], None]) -> None:
        pass

    def stop(self) -> None:
        pass

    def close(self) -> None:
        pass


@pytest.mark.skipif(sys.platform != "darwin", reason="The Cocoa event mask is macOS-only")
def test_a_reopen_handler_has_pyglet_ask_appkit_for_every_event(cocoa: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    # Under cocoapy's 32-bit mask AppKit dispatches no Apple Event, the reopen event included.
    from pyglet.libs.darwin import cocoapy

    monkeypatch.setattr(cocoapy, "NSAnyEventMask", 0xFFFFFFFF)

    cocoa.set_reopen_handler(lambda: None)
    cocoa.set_reopen_handler(None)

    assert cocoapy.NSAnyEventMask == 2**64 - 1


@pytest.mark.skipif(sys.platform != "darwin", reason="AppKit is macOS-only")
def test_appkit_sends_the_reopen_to_the_handler() -> None:
    script = """
    from pyglet.libs.darwin.cocoapy import ObjCClass, get_selector, send_message
    import ctypes
    import pyglet.app

    pyglet.app.platform_event_loop  # sets pyglet's application delegate
    from nuiitivet.platform.single_instance_cocoa import set_reopen_handler

    app = ObjCClass("NSApplication").sharedApplication()
    delegate = app.delegate()
    calls = []

    def ask(visible):
        return send_message(
            delegate.ptr,
            "applicationShouldHandleReopen:hasVisibleWindows:",
            app.ptr,
            visible,
            restype=ctypes.c_bool,
            argtypes=[ctypes.c_void_p, ctypes.c_bool],
        )

    set_reopen_handler(lambda: calls.append("reopen"))
    print(ask(False), calls)
    set_reopen_handler(None)
    print(ask(True), calls)
    """

    result = _run(script)

    assert result.stdout.strip().splitlines() == ["False ['reopen']", "True ['reopen']"], result.stderr
