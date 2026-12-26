"""The desktop's workers for the ``@worker`` functions marked ``process``: child processes, and the child's side."""

from __future__ import annotations

import importlib
import json
import multiprocessing
import os
import sys
import threading
import traceback
from multiprocessing.connection import Connection, wait
from typing import Callable

from .codec import Json
from .function import alias_module, answer
from .pool import Slot

# How long the parent waits for an ended child before killing it.
_JOIN_TIMEOUT = 5.0

# A child knows itself by it: multiprocessing names the process before it imports the entry script.
_PROCESS_NAME = "nuiitivet-worker"


def refuse_app_in_child() -> None:
    """Raise if this process is a child that runs the entry script as if it were the app.

    ``App.run()`` calls it: such a child would open the app's window again.

    Raises:
        RuntimeError: In a child process of :class:`ProcessTransport`, or in
            one ``multiprocessing`` started from a frozen app that does not
            call ``multiprocessing.freeze_support()``.
    """
    if getattr(sys, "frozen", False) and any(
        argument == "--multiprocessing-fork" or argument.startswith("from multiprocessing.")
        for argument in sys.argv[1:]
    ):
        raise RuntimeError(
            "a child process of this app started the app again. Call multiprocessing.freeze_support() "
            'as the first line under `if __name__ == "__main__":`'
        )
    if multiprocessing.current_process().name == _PROCESS_NAME:
        raise RuntimeError(
            "app.run() was called while a child process of @nv.worker(process=True) imported this script. "
            'Put the call under `if __name__ == "__main__":`'
        )


class ProcessTransport:
    """Starts child processes, one per worker, with the ``spawn`` context on every OS.

    ``fork`` is not used on any OS: a forked child inherits the UI's threads
    and its windowing state, and ``spawn`` behaves the same everywhere.
    """

    def __init__(self, modules: Callable[[], list[str]]) -> None:
        """Initialize ProcessTransport.

        Args:
            modules: The dotted names of the modules a child imports before
                it reads calls, read when a child starts.
        """
        self._modules = modules

    @property
    def machine_limit(self) -> int:
        """The machine's CPU count."""
        return os.cpu_count() or 1

    def start(self, slot: Slot) -> _ProcessWorker:
        """Start one child that reports to *slot*.

        Args:
            slot: Where the child's ready, its messages and its exit arrive.
        """
        return _ProcessWorker(slot, self._modules())


class _ProcessWorker:
    """One child process, and the thread that reads what it sends."""

    __slots__ = ("_connection", "_process", "_ended")

    def __init__(self, slot: Slot, modules: list[str]) -> None:
        context = multiprocessing.get_context("spawn")
        self._connection, child = context.Pipe()
        # Closed by end(): the reader, the one thread that touches the process, wakes on it.
        ended, self._ended = context.Pipe(duplex=False)
        self._process = context.Process(target=serve, args=(child, modules), name=_PROCESS_NAME, daemon=True)
        self._process.start()
        child.close()
        threading.Thread(target=self._read, args=(slot, ended), name="nuiitivet-worker-reader", daemon=True).start()

    def post(self, call_id: int, name: str, values: dict[str, Json]) -> None:
        try:
            self._connection.send_bytes(json.dumps({"id": call_id, "name": name, "values": values}).encode())
        except OSError:
            # The child is gone; its exit reaches the pool from the reader thread.
            pass

    def end(self) -> None:
        self._process.terminate()
        self._ended.close()

    def _read(self, slot: Slot, ended: Connection) -> None:
        connection, process = self._connection, self._process
        failure = None
        try:
            ready = False
            while ended not in wait([connection, ended]):
                text = connection.recv_bytes().decode()
                if ready:
                    slot.message(text)
                elif "failed" in (first := json.loads(text)):
                    failure = first["failed"]
                    break
                else:
                    ready = True
                    slot.ready()
        except (EOFError, OSError):
            pass
        finally:
            # A child that a SIGTERM missed reads the end of the pipe here and returns.
            connection.close()
            ended.close()
        # A SIGTERM can be lost: on macOS one that lands between the spawn's fork and
        # exec runs this process's Python handler, which pyglet installs, in the child.
        process.join(_JOIN_TIMEOUT)
        if process.is_alive():
            process.kill()
            process.join()
        slot.exit(failure or f"exit code {process.exitcode}")


def serve(connection: Connection, modules: list[str]) -> None:
    """The child's whole life: import *modules*, say so, then answer calls until the parent closes the pipe.

    The target of every worker process. The first message is ``{"ready":
    true}`` or ``{"failed": traceback}``; after it, each message is one of a
    call's, as :func:`~nuiitivet.remote.function.answer` writes them.

    Args:
        connection: The child's end of the pipe to the parent.
        modules: The dotted names of the modules that hold the functions.
    """

    def send(message: dict[str, Json]) -> None:
        connection.send_bytes(json.dumps(message).encode())

    try:
        for name in modules:
            importlib.import_module(name)
    except BaseException:
        send({"failed": traceback.format_exc()})
        return
    # The entry script ran here as __mp_main__; the parent names its functions by __main__.
    alias_module("__mp_main__", "__main__")
    try:
        send({"ready": True})
        while True:
            request = json.loads(connection.recv_bytes().decode())
            answer(request["id"], request["name"], request["values"], send)
    except (EOFError, OSError):
        # The parent closed its end: it ended this worker, or it exited.
        return


__all__ = ["ProcessTransport", "refuse_app_in_child", "serve"]
