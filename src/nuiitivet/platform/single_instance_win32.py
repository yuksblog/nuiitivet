"""The single-instance lock and channel on Windows: a named mutex and a named pipe.

The mutex lives in the session's ``Local\\`` namespace; the pipe's name
carries the session id, since pipe names are machine-wide. The mutex goes
away with the last handle to it, so a crashed holder blocks no later launch.
"""

from __future__ import annotations

import ctypes
import logging
import sys
import threading
import time
from typing import Any, Callable, Optional

if sys.platform != "win32":  # pragma: no cover - guards Windows-only ctypes use
    raise ImportError("single_instance_win32 is only available on Windows")

from ctypes import wintypes

from nuiitivet.common.logging_once import exception_once

logger = logging.getLogger(__name__)

#: The longest message the channel reads; a larger one is dropped.
MAX_MESSAGE_BYTES = 1 << 20

_ERROR_FILE_NOT_FOUND = 2
_ERROR_ALREADY_EXISTS = 183
_ERROR_PIPE_BUSY = 231
_ERROR_NO_DATA = 232
_ERROR_MORE_DATA = 234
_ERROR_PIPE_CONNECTED = 535

_PIPE_ACCESS_INBOUND = 0x00000001
_FILE_FLAG_FIRST_PIPE_INSTANCE = 0x00080000
_PIPE_TYPE_BYTE = 0x00000000
_PIPE_READMODE_BYTE = 0x00000000
_PIPE_WAIT = 0x00000000
_PIPE_REJECT_REMOTE_CLIENTS = 0x00000008
_GENERIC_WRITE = 0x40000000
_OPEN_EXISTING = 3
_PIPE_BUFFER = 65536
#: Seconds close() waits for the reading thread to end.
_CLOSE_WAIT = 1.0
#: Seconds a launch waits for its write even when connecting used up its timeout.
_MIN_WRITE_WAIT = 0.5

_kernel32: Any = ctypes.WinDLL("kernel32", use_last_error=True)
_user32: Any = ctypes.WinDLL("user32", use_last_error=True)

_kernel32.CreateMutexW.restype = wintypes.HANDLE
_kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.CloseHandle.restype = wintypes.BOOL
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.GetCurrentProcessId.restype = wintypes.DWORD
_kernel32.GetCurrentProcessId.argtypes = []
_kernel32.ProcessIdToSessionId.restype = wintypes.BOOL
_kernel32.ProcessIdToSessionId.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
_kernel32.CreateNamedPipeW.restype = wintypes.HANDLE
_kernel32.CreateNamedPipeW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_void_p,
]
_kernel32.ConnectNamedPipe.restype = wintypes.BOOL
_kernel32.ConnectNamedPipe.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
_kernel32.DisconnectNamedPipe.restype = wintypes.BOOL
_kernel32.DisconnectNamedPipe.argtypes = [wintypes.HANDLE]
_kernel32.ReadFile.restype = wintypes.BOOL
_kernel32.ReadFile.argtypes = [
    wintypes.HANDLE,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.c_void_p,
]
_kernel32.WriteFile.restype = wintypes.BOOL
_kernel32.WriteFile.argtypes = [
    wintypes.HANDLE,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.c_void_p,
]
_kernel32.CreateFileW.restype = wintypes.HANDLE
_kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.HANDLE,
]
_kernel32.WaitNamedPipeW.restype = wintypes.BOOL
_kernel32.WaitNamedPipeW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD]
_kernel32.GetNamedPipeServerProcessId.restype = wintypes.BOOL
_kernel32.GetNamedPipeServerProcessId.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.ULONG)]
_user32.AllowSetForegroundWindow.restype = wintypes.BOOL
_user32.AllowSetForegroundWindow.argtypes = [wintypes.DWORD]

_INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


def _valid(handle: Optional[int]) -> bool:
    return bool(handle) and handle != _INVALID_HANDLE_VALUE


def mutex_name(key: str) -> str:
    """The name of the mutex for ``key``, in the session's namespace."""
    return f"Local\\nuiitivet-{key}"


def pipe_name(key: str) -> str:
    """The name of the pipe for ``key`` in this session."""
    session = wintypes.DWORD(0)
    _kernel32.ProcessIdToSessionId(_kernel32.GetCurrentProcessId(), ctypes.byref(session))
    return f"\\\\.\\pipe\\nuiitivet-{key}-{session.value}"


def take_lock(key: str) -> Optional["MutexLock"]:
    """Create the mutex for ``key``; ``None`` when another process has it."""
    return MutexLock.take(mutex_name(key))


def open_server(key: str) -> "PipeServer":
    """Create the pipe for ``key``; call only while holding its lock."""
    return PipeServer(pipe_name(key))


class MutexLock:
    """A named mutex this process created, held until :meth:`release` or the process ends."""

    def __init__(self, handle: int) -> None:
        self._handle: Optional[int] = handle

    @classmethod
    def take(cls, name: str) -> Optional["MutexLock"]:
        """Create the mutex ``name``; ``None`` when another process has it."""
        handle = _kernel32.CreateMutexW(None, False, name)
        error = ctypes.get_last_error()
        if not handle:
            raise OSError(error, f"CreateMutexW failed for {name}")
        if error == _ERROR_ALREADY_EXISTS:
            _kernel32.CloseHandle(handle)
            return None
        return cls(handle)

    def release(self) -> None:
        """Close the mutex; it goes away with the last handle to it."""
        handle, self._handle = self._handle, None
        if handle is not None:
            _kernel32.CloseHandle(handle)


class PipeServer:
    """The holder's end of the channel: one instance of a named pipe and the thread that reads it."""

    def __init__(self, name: str) -> None:
        """Create the pipe's first instance; a launch can connect to it at once."""
        handle = _kernel32.CreateNamedPipeW(
            name,
            _PIPE_ACCESS_INBOUND | _FILE_FLAG_FIRST_PIPE_INSTANCE,
            _PIPE_TYPE_BYTE | _PIPE_READMODE_BYTE | _PIPE_WAIT | _PIPE_REJECT_REMOTE_CLIENTS,
            1,
            0,
            _PIPE_BUFFER,
            0,
            None,
        )
        if not _valid(handle):
            raise OSError(ctypes.get_last_error(), f"CreateNamedPipeW failed for {name}")
        self._name = name
        self._handle: Optional[int] = handle
        # Set while the reading thread runs; set() tells it to end.
        self._stopping: Optional[threading.Event] = None
        self._thread: Optional[threading.Thread] = None

    def start(self, on_message: Callable[[bytes], None]) -> None:
        """Read each message on a daemon thread and hand it to ``on_message`` there.

        A launch that connected before this call is read now: the pipe held it.
        """
        handle = self._handle
        if handle is None or self._stopping is not None:
            return
        stopping = threading.Event()
        self._stopping = stopping
        thread = threading.Thread(
            target=self._serve,
            args=(handle, stopping, on_message),
            name="nuiitivet-single-instance",
            daemon=True,
        )
        self._thread = thread
        thread.start()

    def stop(self) -> None:
        """Tell the reading thread to end, without waiting for it."""
        stopping, self._stopping = self._stopping, None
        if stopping is None:
            return
        stopping.set()
        # Wakes a thread blocked in ConnectNamedPipe; a busy pipe means it is reading and sees the event next.
        wake = _kernel32.CreateFileW(self._name, _GENERIC_WRITE, 0, None, _OPEN_EXISTING, 0, None)
        if _valid(wake):
            _kernel32.CloseHandle(wake)

    def close(self) -> None:
        """End the thread, then close the pipe; called at exit, so it may wait for the thread a moment.

        A thread still reading a launch that never closes its end keeps the
        handle: closing it under the thread could close a handle Windows has
        given to something else by then.
        """
        self.stop()
        thread, self._thread = self._thread, None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=_CLOSE_WAIT)
            if thread.is_alive():
                return
        handle, self._handle = self._handle, None
        if handle is not None:
            _kernel32.CloseHandle(handle)

    @staticmethod
    def _serve(handle: int, stopping: threading.Event, on_message: Callable[[bytes], None]) -> None:
        while not stopping.is_set():
            if not _kernel32.ConnectNamedPipe(handle, None):
                error = ctypes.get_last_error()
                # PIPE_CONNECTED: a launch connected before this call. NO_DATA: it already closed its end.
                if error not in (_ERROR_PIPE_CONNECTED, _ERROR_NO_DATA):
                    if stopping.is_set():
                        return
                    time.sleep(0.05)
                    continue
            if stopping.is_set():
                _kernel32.DisconnectNamedPipe(handle)
                return
            data = _read_all(handle)
            _kernel32.DisconnectNamedPipe(handle)
            if data is None:
                continue
            try:
                on_message(data)
            except Exception:
                exception_once(logger, "single_instance_win32_deliver_exc", "Delivering a second launch failed")


def _read_all(handle: int) -> Optional[bytes]:
    """Read until the sender closes its end; ``None`` for a message too large."""
    buffer = ctypes.create_string_buffer(_PIPE_BUFFER)
    read = wintypes.DWORD(0)
    chunks: list[bytes] = []
    size = 0
    while True:
        ok = _kernel32.ReadFile(handle, buffer, _PIPE_BUFFER, ctypes.byref(read), None)
        if not ok and ctypes.get_last_error() != _ERROR_MORE_DATA:
            # BROKEN_PIPE: the sender closed its end after its last write.
            return b"".join(chunks)
        if not read.value and ok:
            return b"".join(chunks)
        size += read.value
        if size > MAX_MESSAGE_BYTES:
            return None
        chunks.append(buffer.raw[: read.value])


def send(key: str, message: bytes, timeout: float) -> bool:
    """Send ``message`` to the holder of ``key``'s lock; False when it could not be reached in ``timeout``.

    Lets the holder's process take the foreground before it writes, so the
    window it raises comes to the front.
    """
    name = pipe_name(key)
    deadline = time.monotonic() + timeout
    while True:
        handle = _kernel32.CreateFileW(name, _GENERIC_WRITE, 0, None, _OPEN_EXISTING, 0, None)
        if _valid(handle):
            break
        error = ctypes.get_last_error()
        remaining = deadline - time.monotonic()
        if error not in (_ERROR_PIPE_BUSY, _ERROR_FILE_NOT_FOUND) or remaining <= 0:
            logger.warning("Could not reach the running instance at %s: error %s", name, error)
            return False
        if error == _ERROR_PIPE_BUSY:
            _kernel32.WaitNamedPipeW(name, max(1, int(remaining * 1000)))
        else:
            time.sleep(0.05)
    server_pid = wintypes.ULONG(0)
    if _kernel32.GetNamedPipeServerProcessId(handle, ctypes.byref(server_pid)):
        _user32.AllowSetForegroundWindow(server_pid.value)
    # WriteFile blocks while the holder reads nothing; a thread lets this launch give up at the deadline.
    # The thread owns the handle: closing it under a blocked WriteFile could close a reused handle.
    written: list[bool] = []

    def write() -> None:
        try:
            written.append(_write_all(handle, message))
        finally:
            _kernel32.CloseHandle(handle)

    thread = threading.Thread(target=write, name="nuiitivet-single-instance-send", daemon=True)
    thread.start()
    thread.join(timeout=max(_MIN_WRITE_WAIT, deadline - time.monotonic()))
    if thread.is_alive():
        logger.warning("The running instance at %s read nothing within %s s", name, timeout)
        return False
    return written == [True]


def _write_all(handle: int, message: bytes) -> bool:
    written = wintypes.DWORD(0)
    offset = 0
    while offset < len(message):
        chunk = message[offset:]
        if not _kernel32.WriteFile(handle, chunk, len(chunk), ctypes.byref(written), None):
            logger.warning("Writing to the running instance failed: error %s", ctypes.get_last_error())
            return False
        offset += written.value
    return True
