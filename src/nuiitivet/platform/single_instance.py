"""One running instance of an app per user: the lock, the channel to the holder, and the reopen event.

The process that takes the lock for a name keeps it until it closes it, at
the latest when it exits; the OS drops it when the process dies. A later
launch that finds the lock held sends its ``argv`` and working directory
over the channel and exits. The holder reads each one at once and hands it
to the app on the UI thread, through the installed clock. On macOS the
holder also hands on the reopen event, with an empty ``argv`` and its own
working directory.

Each platform has one module for both: ``single_instance_posix`` (``flock``
and a Unix domain socket) on macOS and Linux, ``single_instance_win32`` (a
named mutex and a named pipe) on Windows, and ``single_instance_cocoa`` for
the reopen event on macOS.
"""

from __future__ import annotations

import atexit
import hashlib
import json
import logging
import os
import re
import sys
import threading
from typing import Callable, Optional, Protocol

from nuiitivet.common.logging_once import warning_once
from nuiitivet.observable import runtime

logger = logging.getLogger(__name__)

SecondInstanceHandler = Callable[[list[str], str], None]
"""Receives a later launch's ``argv`` and working directory, on the UI thread."""

#: Seconds a later launch tries to reach the holder before it gives up.
SEND_TIMEOUT = 2.0


class _Lock(Protocol):
    def release(self) -> None: ...


class _Server(Protocol):
    def start(self, on_message: Callable[[bytes], None]) -> None:
        """Hand each message a later launch sends to ``on_message``, on the channel's thread."""

    def close(self) -> None:
        """End the channel's thread and close the channel."""


def instance_key(name: str) -> str:
    """The part of the lock's and the channel's names that stands for ``name``.

    Keeps the first characters of ``name`` that every platform allows in a
    file or object name, and a hash of the whole name so that two names never
    share a key. It stays short: macOS refuses a socket path past 103 bytes.
    """
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)[:16]
    digest = hashlib.sha256(name.encode("utf-8")).hexdigest()[:12]
    return f"{safe}-{digest}"


def encode_message(argv: list[str], cwd: str) -> bytes:
    """The bytes a later launch sends."""
    return json.dumps({"argv": argv, "cwd": cwd}).encode("utf-8")


def decode_message(data: bytes) -> Optional[tuple[list[str], str]]:
    """The ``argv`` and working directory in ``data``; ``None`` for anything else."""
    try:
        message = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(message, dict):
        return None
    argv = message.get("argv")
    cwd = message.get("cwd")
    if not isinstance(argv, list) or not all(isinstance(arg, str) for arg in argv) or not isinstance(cwd, str):
        return None
    return argv, cwd


def current_cwd() -> str:
    """This process's working directory, or ``""`` when it no longer exists."""
    try:
        return os.getcwd()
    except OSError:
        return ""


class SingleInstance:
    """The lock this process holds for one name, and its end of the channel."""

    def __init__(self, name: str, lock: _Lock, server: _Server) -> None:
        """Hold ``lock`` and read each later launch off ``server`` from now on."""
        self.name = name
        self._guard = threading.Lock()
        self._lock: Optional[_Lock] = lock
        self._server: Optional[_Server] = server
        self._handler: Optional[SecondInstanceHandler] = None
        # Launches read before start(): the clock that would run them is not the loop's yet.
        self._pending: list[tuple[list[str], str]] = []
        server.start(self._receive)

    def start(self, handler: SecondInstanceHandler) -> None:
        """Hand each later launch, and on macOS each reopen event, to ``handler`` on the UI thread.

        Call once the loop's clock is installed: a launch scheduled before
        that would run ``handler`` on the fallback clock's thread. The
        launches read since the lock was taken are handed on now, in order.
        """
        with self._guard:
            if self._server is None:
                return
            self._handler = handler
            pending, self._pending = self._pending, []
            for argv, cwd in pending:
                self._schedule(argv, cwd)
        if sys.platform == "darwin":
            from .single_instance_cocoa import set_reopen_handler

            set_reopen_handler(lambda: self._deliver([], current_cwd()))

    def close(self) -> None:
        """Hand on nothing more, close the channel and release the lock."""
        with self._guard:
            self._handler = None
            self._pending.clear()
            server, self._server = self._server, None
            lock, self._lock = self._lock, None
        if server is None:
            return
        if sys.platform == "darwin":
            from .single_instance_cocoa import set_reopen_handler

            set_reopen_handler(None)
        if _held.get(self.name) is self:
            del _held[self.name]
        server.close()
        if lock is not None:
            lock.release()

    def _receive(self, data: bytes) -> None:
        """Take one message off the channel; runs on the channel's thread."""
        message = decode_message(data)
        if message is None:
            warning_once(logger, "single_instance_bad_message", "Dropped a message that is no launch's argv and cwd")
            return
        self._deliver(*message)

    def _deliver(self, argv: list[str], cwd: str) -> None:
        with self._guard:
            if self._server is None:
                return
            if self._handler is None:
                self._pending.append((argv, cwd))
                return
            self._schedule(argv, cwd)

    def _schedule(self, argv: list[str], cwd: str) -> None:
        def run(_dt: float) -> None:
            handler = self._handler
            if handler is not None:
                handler(argv, cwd)

        runtime.get_clock().schedule_once(run, 0.0)


# The locks this process holds, by name: a second request for a held name gets the same one.
_held: dict[str, SingleInstance] = {}


def acquire(name: str) -> Optional[SingleInstance]:
    """Take the lock for ``name``; ``None`` when another process holds it.

    The channel reads later launches from now on. The lock and the channel
    are released by :meth:`SingleInstance.close`, or when the process exits.
    """
    held = _held.get(name)
    if held is not None:
        return held
    key = instance_key(name)
    lock: Optional[_Lock]
    open_server: Callable[[str], _Server]
    if sys.platform == "win32":
        from . import single_instance_win32 as win32

        lock, open_server = win32.take_lock(key), win32.open_server
    else:
        from . import single_instance_posix as posix

        lock, open_server = posix.take_lock(key), posix.open_server
    if lock is None:
        return None
    try:
        server = open_server(key)
    except BaseException:
        lock.release()
        raise
    instance = SingleInstance(name, lock, server)
    _held[name] = instance
    atexit.register(instance.close)
    return instance


def send(name: str, argv: list[str], cwd: str) -> bool:
    """Send ``argv`` and ``cwd`` to the process that holds the lock for ``name``.

    Returns False when the holder could not be reached within :data:`SEND_TIMEOUT`.
    """
    key = instance_key(name)
    message = encode_message(argv, cwd)
    if sys.platform == "win32":
        from . import single_instance_win32 as win32

        return win32.send(key, message, SEND_TIMEOUT)
    from . import single_instance_posix as posix

    return posix.send(key, message, SEND_TIMEOUT)
