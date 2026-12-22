"""The single-instance lock and channel on macOS and Linux: ``flock`` and a Unix domain socket.

Both files live in a directory only the user can read: ``$XDG_RUNTIME_DIR``
on Linux, the user's temporary directory on macOS, and a ``0700`` directory
under the system's temporary directory where neither exists. The OS drops
the ``flock`` when the process dies, so a crashed holder blocks no later
launch. The lock file is never deleted: a process that deleted it could let
a third process lock a new file while a second still holds the old one.
"""

from __future__ import annotations

import errno
import logging
import os
import select
import socket
import stat
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable, Optional

if sys.platform == "win32":  # pragma: no cover - guards POSIX-only fcntl use
    raise ImportError("single_instance_posix is not available on Windows")

import fcntl

from nuiitivet.common.logging_once import exception_once

logger = logging.getLogger(__name__)

#: The longest message the channel reads; a larger one is dropped.
MAX_MESSAGE_BYTES = 1 << 20
#: Seconds one connection may take to deliver its message.
_READ_TIMEOUT = 2.0
#: ``confstr`` name of the macOS per-user temporary directory.
_CS_DARWIN_USER_TEMP_DIR = 65537


def runtime_dir() -> Path:
    """Return the directory the lock and the socket live in, private to the user."""
    if sys.platform.startswith("linux"):
        xdg = os.environ.get("XDG_RUNTIME_DIR")
        if xdg and os.path.isdir(xdg):
            return Path(xdg)
    if sys.platform == "darwin":
        try:
            base = os.confstr(_CS_DARWIN_USER_TEMP_DIR)
        except (OSError, ValueError):
            base = None
        if base:
            return Path(base)
    return _private_temp_dir()


def lock_path(key: str) -> Path:
    """The lock file for ``key``; never delete it, not even at exit."""
    return runtime_dir() / f"nuiitivet-{key}.lock"


def socket_path(key: str) -> Path:
    """The socket file for ``key``."""
    return runtime_dir() / f"nuiitivet-{key}.sock"


def take_lock(key: str) -> Optional["FileLock"]:
    """Lock the file for ``key``; ``None`` when another process holds it."""
    return FileLock.take(lock_path(key))


def open_server(key: str) -> "SocketServer":
    """Bind the socket for ``key``; call only while holding its lock."""
    return SocketServer(socket_path(key))


def _private_temp_dir() -> Path:
    path = Path(tempfile.gettempdir()) / f"nuiitivet-{os.getuid()}"
    try:
        path.mkdir(mode=0o700)
    except FileExistsError:
        pass
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError(f"{path} is not a directory private to this user")
    return path


class FileLock:
    """An exclusive ``flock`` on a file, held until :meth:`release` or the process ends."""

    def __init__(self, fd: int) -> None:
        self._fd: Optional[int] = fd

    @classmethod
    def take(cls, path: Path) -> Optional["FileLock"]:
        """Lock ``path``, creating it; ``None`` when another process holds the lock."""
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            return None
        except BaseException:
            os.close(fd)
            raise
        return cls(fd)

    def release(self) -> None:
        """Drop the lock; the file stays."""
        fd, self._fd = self._fd, None
        if fd is not None:
            os.close(fd)


class SocketServer:
    """The holder's end of the channel: a listening Unix domain socket and the thread that reads it."""

    def __init__(self, path: Path) -> None:
        """Bind ``path``, replacing a socket file a dead holder left behind.

        Call only while holding the lock: any socket file at ``path`` is then stale.
        """
        self._path = path
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            listener.bind(str(path))
            os.chmod(path, 0o600)
            listener.listen(16)
            # A launch that gave up between select() and accept() must not block the thread.
            listener.setblocking(False)
        except BaseException:
            listener.close()
            raise
        self._listener: Optional[socket.socket] = listener
        # The write end of the reading thread's wake-up pair, while the thread runs.
        self._wake: Optional[socket.socket] = None

    def start(self, on_message: Callable[[bytes], None]) -> None:
        """Read each message on a daemon thread and hand it to ``on_message`` there.

        A launch that connected before this call is read now: the socket held it.
        """
        listener = self._listener
        if listener is None or self._wake is not None:
            return
        wake_read, wake_write = socket.socketpair()
        self._wake = wake_write
        threading.Thread(
            target=self._serve,
            args=(listener, wake_read, on_message),
            name="nuiitivet-single-instance",
            daemon=True,
        ).start()

    def stop(self) -> None:
        """Tell the reading thread to end, without waiting for it.

        The socket stays bound: a later launch still reaches it, and its
        message waits there unread.
        """
        wake, self._wake = self._wake, None
        if wake is None:
            return
        try:
            wake.send(b"x")
        except OSError:
            pass
        wake.close()

    def close(self) -> None:
        """End the thread, close the socket and remove its file."""
        self.stop()
        listener, self._listener = self._listener, None
        if listener is None:
            return
        listener.close()
        try:
            self._path.unlink()
        except FileNotFoundError:
            pass

    @staticmethod
    def _serve(listener: socket.socket, wake: socket.socket, on_message: Callable[[bytes], None]) -> None:
        with wake:
            while True:
                try:
                    ready, _, _ = select.select([listener, wake], [], [])
                except (OSError, ValueError):
                    return
                if wake in ready:
                    return
                try:
                    conn, _ = listener.accept()
                except OSError:
                    continue
                with conn:
                    data = _read_all(conn)
                if data is None:
                    continue
                try:
                    on_message(data)
                except Exception:
                    exception_once(logger, "single_instance_posix_deliver_exc", "Delivering a second launch failed")


def _read_all(conn: socket.socket) -> Optional[bytes]:
    """Read until the sender closes; ``None`` for a message too large or too slow."""
    conn.settimeout(_READ_TIMEOUT)
    chunks: list[bytes] = []
    size = 0
    try:
        while True:
            chunk = conn.recv(65536)
            if not chunk:
                return b"".join(chunks)
            size += len(chunk)
            if size > MAX_MESSAGE_BYTES:
                return None
            chunks.append(chunk)
    except OSError:
        return None


def send(key: str, message: bytes, timeout: float) -> bool:
    """Send ``message`` to the holder of ``key``'s lock; False when it could not be reached in ``timeout``.

    The holder may not have bound its socket yet: a missing or refusing socket
    is tried again until ``timeout``.
    """
    path = socket_path(key)
    deadline = time.monotonic() + timeout
    while True:
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            client.settimeout(max(0.05, deadline - time.monotonic()))
            client.connect(str(path))
            client.sendall(message)
            client.shutdown(socket.SHUT_WR)
            return True
        except OSError as exc:
            retry = exc.errno in (errno.ENOENT, errno.ECONNREFUSED, errno.EAGAIN)
            if not retry or time.monotonic() >= deadline:
                logger.warning("Could not reach the running instance at %s: %s", path, exc)
                return False
        finally:
            client.close()
        time.sleep(0.05)
