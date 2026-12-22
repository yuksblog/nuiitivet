"""Tests for the Windows single-instance lock and channel, against a fake Win32.

The fake keeps named mutexes and one named pipe instance per name the way
the kernel does: a second ``CreateMutexW`` of a name reports that it exists,
a client can connect and write before the server calls ``ConnectNamedPipe``,
and the server reads what a client wrote after the client closed its end.
They run on every platform. The smoke test at the bottom is Windows-only.
"""

from __future__ import annotations

import ctypes
import queue
import sys
import threading
import time
import uuid
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

import pytest

_TIMEOUT = 5.0
_INVALID = ctypes.c_void_p(-1).value

_ERROR_FILE_NOT_FOUND = 2
_ERROR_BROKEN_PIPE = 109
_ERROR_ALREADY_EXISTS = 183
_ERROR_PIPE_BUSY = 231
_ERROR_PIPE_CONNECTED = 535

_SERVER_PID = 4242
_SESSION = 3


class _FakeFunction:
    """A DLL export; the module sets ``restype`` and ``argtypes`` on it."""

    def __init__(self, impl: Callable[..., Any]) -> None:
        self.impl = impl

    def __call__(self, *args: Any) -> Any:
        return self.impl(*args)


class _FakeDll:
    def __init__(self, impls: Dict[str, Callable[..., Any]]) -> None:
        self._impls = impls

    def __getattr__(self, name: str) -> _FakeFunction:
        if name.startswith("_"):
            raise AttributeError(name)
        function = _FakeFunction(self._impls[name])
        setattr(self, name, function)
        return function


class _Pipe:
    def __init__(self) -> None:
        self.buffer = bytearray()
        self.client: Optional[int] = None
        self.client_closed = False
        self.waiting = False


def _out(ref: Any) -> Any:
    """The ctypes object a ``byref()`` argument points at."""
    return ref._obj


class _FakeKernel:
    """Windows' side: named mutexes, pipe instances, and the calls that let a process take the foreground."""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._local = threading.local()
        self._next = 100
        self.mutexes: Dict[str, int] = {}
        self.handles: Dict[int, Tuple[str, str]] = {}
        self.pipes: Dict[str, _Pipe] = {}
        self.events: List[Tuple[str, Any]] = []
        # Cleared: WriteFile blocks, as it does while the holder reads nothing and the pipe's buffer is full.
        self.write_gate = threading.Event()
        self.write_gate.set()
        impls: Dict[str, Callable[..., Any]] = {
            "CreateMutexW": self._create_mutex,
            "CloseHandle": self._close_handle,
            "GetCurrentProcessId": lambda: 1,
            "ProcessIdToSessionId": self._session_id,
            "CreateNamedPipeW": self._create_pipe,
            "ConnectNamedPipe": self._connect_pipe,
            "DisconnectNamedPipe": self._disconnect_pipe,
            "ReadFile": self._read_file,
            "WriteFile": self._write_file,
            "CreateFileW": self._create_file,
            "WaitNamedPipeW": lambda name, timeout: 1,
            "GetNamedPipeServerProcessId": self._server_pid,
            "AllowSetForegroundWindow": self._allow_foreground,
        }
        self.dlls: Dict[str, _FakeDll] = {}
        self._impls = impls

    def dll(self, name: str, use_last_error: bool = False) -> _FakeDll:
        return self.dlls.setdefault(name, _FakeDll(self._impls))

    def last_error(self) -> int:
        return getattr(self._local, "error", 0)

    def _fail(self, error: int, result: Any = 0) -> Any:
        self._local.error = error
        return result

    def _handle(self, kind: str, name: str) -> int:
        self._next += 1
        self.handles[self._next] = (kind, name)
        return self._next

    def _create_mutex(self, attributes: Any, owned: bool, name: str) -> int:
        with self._cond:
            handle = self._handle("mutex", name)
            exists = self.mutexes.get(name, 0) > 0
            self.mutexes[name] = self.mutexes.get(name, 0) + 1
            self._local.error = _ERROR_ALREADY_EXISTS if exists else 0
            return handle

    def _close_handle(self, handle: int) -> int:
        with self._cond:
            kind, name = self.handles.pop(handle)
            if kind == "mutex":
                self.mutexes[name] -= 1
            elif kind == "client":
                pipe = self.pipes.get(name)
                if pipe is not None and pipe.client == handle:
                    pipe.client_closed = True
                    self._cond.notify_all()
            elif kind == "server":
                self.pipes.pop(name, None)
                self._cond.notify_all()
            return 1

    def _session_id(self, pid: int, session: Any) -> int:
        _out(session).value = _SESSION
        return 1

    def _create_pipe(self, name: str, *args: Any) -> Any:
        with self._cond:
            if name in self.pipes:
                return self._fail(5, _INVALID)
            self.pipes[name] = _Pipe()
            self._local.error = 0
            return self._handle("server", name)

    def _connect_pipe(self, handle: int, overlapped: Any) -> int:
        with self._cond:
            name = self.handles[handle][1]
            pipe = self.pipes[name]
            if pipe.client is not None:
                return self._fail(_ERROR_PIPE_CONNECTED)
            pipe.waiting = True
            self._cond.notify_all()
            assert self._cond.wait_for(lambda: pipe.client is not None, timeout=_TIMEOUT)
            pipe.waiting = False
            return 1

    def _disconnect_pipe(self, handle: int) -> int:
        with self._cond:
            pipe = self.pipes[self.handles[handle][1]]
            pipe.buffer.clear()
            pipe.client = None
            pipe.client_closed = False
            return 1

    def _read_file(self, handle: int, buffer: Any, size: int, read: Any, overlapped: Any) -> int:
        with self._cond:
            pipe = self.pipes[self.handles[handle][1]]
            assert self._cond.wait_for(lambda: pipe.buffer or pipe.client_closed, timeout=_TIMEOUT)
            if not pipe.buffer:
                _out(read).value = 0
                return self._fail(_ERROR_BROKEN_PIPE)
            chunk = bytes(pipe.buffer[:size])
            del pipe.buffer[: len(chunk)]
            ctypes.memmove(buffer, chunk, len(chunk))
            _out(read).value = len(chunk)
            return 1

    def _write_file(self, handle: int, data: bytes, size: int, written: Any, overlapped: Any) -> int:
        assert self.write_gate.wait(timeout=_TIMEOUT)
        with self._cond:
            pipe = self.pipes[self.handles[handle][1]]
            pipe.buffer.extend(data[:size])
            _out(written).value = size
            self.events.append(("write", bytes(data[:size])))
            self._cond.notify_all()
            return 1

    def _create_file(self, name: str, *args: Any) -> Any:
        with self._cond:
            pipe = self.pipes.get(name)
            if pipe is None:
                return self._fail(_ERROR_FILE_NOT_FOUND, _INVALID)
            if pipe.client is not None:
                return self._fail(_ERROR_PIPE_BUSY, _INVALID)
            handle = self._handle("client", name)
            pipe.client = handle
            self._cond.notify_all()
            return handle

    def _server_pid(self, handle: int, pid: Any) -> int:
        _out(pid).value = _SERVER_PID
        return 1

    def _allow_foreground(self, pid: int) -> int:
        self.events.append(("allow", pid))
        return 1

    def wait_until_listening(self, name: str) -> None:
        with self._cond:
            assert self._cond.wait_for(lambda: self.pipes[name].waiting, timeout=_TIMEOUT)


@pytest.fixture
def win32(monkeypatch: pytest.MonkeyPatch, load_module: Callable[[str], Any]) -> Iterator[Tuple[_FakeKernel, Any]]:
    kernel = _FakeKernel()
    with monkeypatch.context() as patch:
        patch.setattr(sys, "platform", "win32")
        patch.setattr(ctypes, "WinDLL", kernel.dll, raising=False)
        module = load_module("nuiitivet.platform.single_instance_win32")
    monkeypatch.setattr(ctypes, "get_last_error", kernel.last_error, raising=False)
    errors: List[BaseException] = []
    monkeypatch.setattr(threading, "excepthook", lambda args: errors.append(args.exc_value))
    yield kernel, module
    kernel.write_gate.set()
    # A reading thread that outlived close() would call Win32 on a closed handle.
    for thread in threading.enumerate():
        if thread.name in ("nuiitivet-single-instance", "nuiitivet-single-instance-send"):
            thread.join(timeout=_TIMEOUT)
    assert errors == []


@pytest.fixture
def key() -> str:
    return f"test-{uuid.uuid4().hex[:8]}"


def test_the_mutex_and_the_pipe_are_named_for_the_session(win32: Tuple[_FakeKernel, Any]) -> None:
    _, module = win32

    assert module.mutex_name("app-1") == "Local\\nuiitivet-app-1"
    assert module.pipe_name("app-1") == f"\\\\.\\pipe\\nuiitivet-app-1-{_SESSION}"


def test_a_second_take_of_the_mutex_gets_none_and_closes_its_handle(
    win32: Tuple[_FakeKernel, Any], key: str
) -> None:
    kernel, module = win32

    first = module.take_lock(key)
    second = module.take_lock(key)

    assert first is not None
    assert second is None
    assert kernel.mutexes[module.mutex_name(key)] == 1


def test_a_released_mutex_can_be_taken_again(win32: Tuple[_FakeKernel, Any], key: str) -> None:
    _, module = win32
    first = module.take_lock(key)

    first.release()

    assert module.take_lock(key) is not None


def test_send_lets_the_holder_take_the_foreground_before_it_writes(
    win32: Tuple[_FakeKernel, Any], key: str
) -> None:
    kernel, module = win32
    module.open_server(key)

    assert module.send(key, b"hello", 1.0)

    assert kernel.events == [("allow", _SERVER_PID), ("write", b"hello")]


def test_a_message_sent_before_start_is_read_at_start(win32: Tuple[_FakeKernel, Any], key: str) -> None:
    _, module = win32
    server = module.open_server(key)
    assert module.send(key, b"early", 1.0)
    got: "queue.Queue[bytes]" = queue.Queue()

    server.start(got.put)

    assert got.get(timeout=_TIMEOUT) == b"early"
    server.close()


def test_the_server_reads_each_launch_in_turn(win32: Tuple[_FakeKernel, Any], key: str) -> None:
    kernel, module = win32
    server = module.open_server(key)
    got: "queue.Queue[bytes]" = queue.Queue()
    server.start(got.put)

    for message in (b"one", b"two"):
        kernel.wait_until_listening(module.pipe_name(key))
        assert module.send(key, message, 1.0)
        assert got.get(timeout=_TIMEOUT) == message
    server.close()


def test_stop_wakes_the_thread_waiting_for_a_launch(win32: Tuple[_FakeKernel, Any], key: str) -> None:
    kernel, module = win32
    server = module.open_server(key)
    server.start(lambda data: None)
    kernel.wait_until_listening(module.pipe_name(key))

    server.stop()

    for thread in threading.enumerate():
        if thread.name == "nuiitivet-single-instance":
            thread.join(timeout=_TIMEOUT)
            assert not thread.is_alive()


def test_close_right_after_a_launch_waits_for_the_thread(win32: Tuple[_FakeKernel, Any], key: str) -> None:
    _, module = win32
    server = module.open_server(key)
    assert module.send(key, b"early", 1.0)
    got: "queue.Queue[bytes]" = queue.Queue()
    server.start(got.put)

    server.close()

    assert got.get(timeout=_TIMEOUT) == b"early"


def test_send_gives_up_when_the_holder_reads_nothing(win32: Tuple[_FakeKernel, Any], key: str) -> None:
    kernel, module = win32
    module.open_server(key)
    kernel.write_gate.clear()

    started = time.monotonic()
    assert module.send(key, b"x" * 100_000, 0.2) is False
    assert time.monotonic() - started < 2.0


def test_every_launch_before_start_reaches_the_holder(
    win32: Tuple[_FakeKernel, Any], key: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from nuiitivet.observable import runtime
    from nuiitivet.platform.single_instance import SingleInstance, encode_message

    scheduled: "queue.Queue[Callable[[float], None]]" = queue.Queue()
    monkeypatch.setattr(runtime, "clock", _Clock(scheduled))
    _, module = win32
    instance = SingleInstance("demo", _Lock(), module.open_server(key))

    # The pipe has one instance: a second launch connects only once the holder has read the first.
    for n in range(3):
        assert module.send(key, encode_message([str(n)], "C:\\"), 1.0)

    got: List[Tuple[List[str], str]] = []
    instance.start(lambda argv, cwd: got.append((argv, cwd)))
    for _ in range(3):
        scheduled.get(timeout=_TIMEOUT)(0.0)
    instance.close()
    assert got == [(["0"], "C:\\"), (["1"], "C:\\"), (["2"], "C:\\")]


class _Clock:
    def __init__(self, scheduled: "queue.Queue[Callable[[float], None]]") -> None:
        self._scheduled = scheduled

    def schedule_once(self, fn: Callable[[float], None], delay: float) -> None:
        self._scheduled.put(fn)


class _Lock:
    def release(self) -> None:
        pass


def test_send_gives_up_when_no_pipe_appears(win32: Tuple[_FakeKernel, Any], key: str) -> None:
    _, module = win32

    assert module.send(key, b"x", 0.1) is False


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 is Windows-only")
def test_smoke_the_real_mutex_and_pipe(key: str) -> None:
    from nuiitivet.platform import single_instance_win32 as module

    lock = module.take_lock(key)
    assert lock is not None
    assert module.take_lock(key) is None
    server = module.open_server(key)
    got: "queue.Queue[bytes]" = queue.Queue()
    server.start(got.put)
    assert module.send(key, b"real", 2.0)
    assert got.get(timeout=_TIMEOUT) == b"real"
    server.close()
    lock.release()
