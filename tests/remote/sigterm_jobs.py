"""Functions that make the worker process running them ignore SIGTERM, as a child that missed its SIGTERM.

A test starts that child through ``ProcessTransport`` with this module alone.
No function here is marked ``process``: a pool's child imports the modules of
those, and would then ignore SIGTERM too.
"""

from __future__ import annotations

import signal
import time

from nuiitivet.remote import WriteOnlyState, worker


@worker
def ignore_sigterm() -> None:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)


@worker
def ignore_sigterm_and_run(started: WriteOnlyState[bool]) -> None:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    started.value = True
    while True:
        time.sleep(0.05)
