"""Which of the app's functions ran at the start and not since, for the report of an edit that does not run yet.

A function ``main()`` calls, such as one that opens a connection, takes its
new code on a save and is not called again: the app keeps what the old code
made. The runner records the app's functions that run while ``main()`` runs.
A save that rewrites one of them watches it while the tree is rebuilt, and
reports it as ran at start when it did not run.
"""

from __future__ import annotations

import sys
import threading
from contextlib import ExitStack, contextmanager
from pathlib import Path
from types import CodeType, FrameType, FunctionType
from typing import Any, Callable, Iterable, Iterator, Optional

# ``sys.monitoring``'s profiler id, then the two ids it leaves unnamed.
_TOOL_IDS = (2, 3, 4)


class StartupCalls:
    """The code objects of the app's functions that ran at the start and in no rebuild since."""

    def __init__(self, project_root: Path) -> None:
        """Bind the record to the app's directory.

        Args:
            project_root: Only functions defined in a file under it are recorded.
        """
        self._root = project_root.resolve()
        self._inside: dict[str, bool] = {}
        self._only_at_start: set[CodeType] = set()

    def _is_app_code(self, code: CodeType) -> bool:
        known = self._inside.get(code.co_filename)
        if known is None:
            try:
                known = Path(code.co_filename).resolve().is_relative_to(self._root)
            except (OSError, ValueError):
                known = False
            self._inside[code.co_filename] = known
        return known

    @contextmanager
    def at_start(self) -> Iterator[None]:
        """For the length of the block, record each app function that runs, as having run at the start."""
        ran: set[CodeType] = set()
        with _recording(ran, self._is_app_code):
            yield
        self._only_at_start |= ran

    def watch(self, rewritten: Iterable[tuple[FunctionType, CodeType]]) -> "Watch":
        """Start watching the functions a save rewrote that ran only at the start; nothing when there are none.

        Args:
            rewritten: Each function that took new code, with the code it ran before.
        """
        return Watch(
            self,
            [function for function, old in rewritten if old in self._only_at_start and not _of_a_widget(function)],
        )

    def _still_only_at_start(self, function: FunctionType) -> None:
        self._only_at_start.add(function.__code__)


def _of_a_widget(function: FunctionType) -> bool:
    """Whether ``function`` is a widget's method: the next build of that widget runs its edit."""
    from nuiitivet.widgeting.widget import Widget

    from .patcher import _owner

    owner = _owner(function)
    return owner is not None and issubclass(owner, Widget)


class Watch:
    """The functions of one save watched while the tree is rebuilt."""

    def __init__(self, owner: StartupCalls, functions: list[FunctionType]) -> None:
        """Install the recording for ``functions``' new code. Made by :meth:`StartupCalls.watch`."""
        self._owner = owner
        self._functions = functions
        self._ran: set[CodeType] = set()
        self._stack = ExitStack()
        self._found: Optional[set[str]] = None
        self._recorded = False
        if functions:
            codes = {function.__code__ for function in functions}
            self._recorded = self._stack.enter_context(_recording(self._ran, codes.__contains__, codes))

    def stop(self) -> set[str]:
        """Stop watching; return the watched functions that did not run, by qualified name.

        A second call returns the same.
        """
        if self._found is None:
            self._stack.close()
            self._found = set()
            # Unrecorded, every function would read as not run.
            functions = self._functions if self._recorded else []
            for function in functions:
                if function.__code__ in self._ran:
                    continue
                # The next save reports it again until it runs.
                self._owner._still_only_at_start(function)
                self._found.add(f"{function.__module__}.{function.__qualname__}")
        return self._found


@contextmanager
def _recording(
    ran: set[CodeType], accept: Callable[[CodeType], bool], codes: Optional[set[CodeType]] = None
) -> Iterator[bool]:
    """Add to ``ran`` each code ``accept`` takes as it starts; with ``codes``, only those are watched where possible.

    Yields whether anything is recorded.
    """
    monitoring = getattr(sys, "monitoring", None)
    if monitoring is None:
        with _profiling(ran, accept):
            yield True
    else:
        with _monitoring(monitoring, ran, accept, codes) as recorded:
            yield recorded


@contextmanager
def _monitoring(
    monitoring: Any, ran: set[CodeType], accept: Callable[[CodeType], bool], codes: Optional[set[CodeType]]
) -> Iterator[bool]:
    """``sys.monitoring``: each code reports its first start only."""
    tool = next((tool for tool in _TOOL_IDS if monitoring.get_tool(tool) is None), None)
    if tool is None:
        yield False
        return
    monitoring.use_tool_id(tool, "nuiitivet.dev")
    start = monitoring.events.PY_START
    disable = monitoring.DISABLE

    def started(code: CodeType, _offset: int) -> Any:
        if accept(code):
            ran.add(code)
        return disable

    try:
        monitoring.register_callback(tool, start, started)
        if codes is None:
            monitoring.set_events(tool, start)
        else:
            for code in codes:
                monitoring.set_local_events(tool, code, start)
        yield True
    finally:
        if codes is None:
            monitoring.set_events(tool, 0)
        else:
            for code in codes:
                monitoring.set_local_events(tool, code, 0)
        monitoring.register_callback(tool, start, None)
        monitoring.free_tool_id(tool)


@contextmanager
def _profiling(ran: set[CodeType], accept: Callable[[CodeType], bool]) -> Iterator[None]:
    """``sys.setprofile`` on this thread and on the threads started in the block."""
    seen: set[CodeType] = set()
    active = True

    def profile(frame: FrameType, event: str, _arg: Any) -> None:
        if not active:
            # A thread started in the block keeps its profiler; it removes itself once the block ends.
            sys.setprofile(None)
            return
        if event != "call":
            return
        code = frame.f_code
        if code not in seen:
            seen.add(code)
            if accept(code):
                ran.add(code)

    previous = sys.getprofile()
    previous_threads = threading.getprofile()
    sys.setprofile(profile)
    threading.setprofile(profile)
    try:
        yield
    finally:
        active = False
        sys.setprofile(previous)
        threading.setprofile(previous_threads)
