"""Open a path with the operating system's default handler.

A file opens in the application the OS associates with it, a folder in
the file manager. Windows uses ``os.startfile``, macOS ``open``, Linux
``xdg-open``. The browser has no file manager, so the call does nothing there.
"""

from __future__ import annotations

import logging
import os
import shutil
import sys
import threading
from contextlib import contextmanager
from typing import Callable, Iterator, TypeVar

from nuiitivet.common.target import is_web

logger = logging.getLogger(__name__)

_T = TypeVar("_T")

_COINIT_APARTMENTTHREADED = 0x2
_COINIT_DISABLE_OLE1DDE = 0x4


def open_path(path: str | os.PathLike[str]) -> None:
    """Open ``path`` with the OS default handler, without waiting for it.

    Raises:
        FileNotFoundError: ``path`` does not exist. Nothing is launched.
        OSError: The launcher cannot start, such as Linux without ``xdg-open``.
    """
    if is_web():
        return
    # An absolute path never starts with "-", so no launcher reads it as an option.
    target = os.path.abspath(os.fspath(path))
    if not os.path.exists(target):
        raise FileNotFoundError(2, "No such file or directory", target)
    if sys.platform == "win32":
        # ShellExecute can block on shell extensions or a network drive.
        _in_background(_start_file, target)
        return
    command = "open" if sys.platform == "darwin" else "xdg-open"
    executable = shutil.which(command)
    if executable is None:
        raise OSError(f"{command} is not installed")
    pid = _spawn(executable, target)
    _in_background(_reap, pid)


def _spawn(executable: str, target: str) -> int:
    if sys.platform == "win32":
        raise NotImplementedError("Windows opens a path with os.startfile")
    # posix_spawn releases the GIL; subprocess.Popen forks while holding it and
    # stops the UI thread for tens of milliseconds in a large app.
    with open(os.devnull, "r+b") as devnull:
        fd = devnull.fileno()
        return os.posix_spawn(
            executable,
            [executable, target],
            os.environ,
            file_actions=[(os.POSIX_SPAWN_DUP2, fd, stream) for stream in (0, 1, 2)],
            # Its own process group keeps the terminal's Ctrl+C from reaching it.
            # setsid would too, but some Linux builds of Python lack it.
            setpgroup=0,
        )


def _reap(pid: int) -> None:
    try:
        os.waitpid(pid, 0)
    except ChildProcessError:
        pass


def _start_file(target: str) -> None:
    if sys.platform != "win32":
        raise NotImplementedError("os.startfile is Windows-only")
    with _com_apartment():
        os.startfile(target)


@contextmanager
def _com_apartment() -> Iterator[None]:
    # ShellExecute needs COM on its thread; some shell extensions fail without it.
    if sys.platform != "win32":
        raise NotImplementedError("COM is Windows-only")
    import ctypes

    ole32 = ctypes.windll.ole32
    initialized = ole32.CoInitializeEx(None, _COINIT_APARTMENTTHREADED | _COINIT_DISABLE_OLE1DDE)
    try:
        yield
    finally:
        if initialized >= 0:
            ole32.CoUninitialize()


def _in_background(work: Callable[[_T], None], arg: _T) -> None:
    def run() -> None:
        try:
            work(arg)
        except Exception:
            # Each failure is a separate click, so each one is logged.
            logger.exception("could not open %s", arg)

    threading.Thread(target=run, name="shell-open", daemon=True).start()


__all__ = ["open_path"]
