"""Dev bridge: a localhost control channel into the running app (dev-only).

Every "live" operation an agent might perform on a running app -- read the
tree, screenshot it, later click or type -- needs the same primitive: post a
request onto the app's UI thread and return the result. Hot reload already owns
that primitive (watcher thread -> flag -> ``pyglet.clock`` drain on the UI
thread). This module generalizes it into one bridge that perception,
action, and the MCP server are all thin clients of.

Design:

* An HTTP server (:class:`http.server.ThreadingHTTPServer`) bound to
  ``127.0.0.1`` on an ephemeral port. Localhost only, never opened in
  production -- :meth:`DevBridge.start` refuses to run without an active dev
  session (:func:`nuiitivet.dev.current_dev_session`).
* Each request runs on an HTTP worker thread. Work that touches the widget tree
  is marshalled onto the UI thread via :meth:`call_on_ui_thread`: the worker
  enqueues a callable and blocks on an event; a ``pyglet.clock`` drain
  registered by :meth:`install` runs the callable on the UI thread and signals
  completion. This satisfies the main-thread-only rule for tree access.
* On start the chosen port is written to ``<project_root>/.nuiitivet/
  dev-bridge.json`` so CLI clients can discover the running app; the file is
  removed on shutdown.
"""

from __future__ import annotations

import json
import logging
import os
import queue
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Optional

from nuiitivet._interaction.action import resolve_capture_rect

from .action import (
    TargetNotFoundError,
    check_condition,
    click,
    press_key,
    scroll,
    settle,
    scroll_into_view,
    type_text,
)
from .interaction import InteractionJournal
from .journal import ReloadJournal
from .perception import describe_state, describe_tree
from . import profiling
from .comments import OUTCOMES, Comments, see_comments
from .runtime_capture import RuntimeLogCapture
from .runtime_journal import RuntimeJournal
from .session import current_dev_session

if TYPE_CHECKING:
    from nuiitivet.runtime.app import App

    from .restart import Restarter

logger = logging.getLogger(__name__)

# Relative location of the discovery file under the project root.
DISCOVERY_DIRNAME = ".nuiitivet"
DISCOVERY_FILENAME = "dev-bridge.json"

# The one address the bridge binds and the client calls: any other would let the network drive the app.
LOOPBACK_HOST = "127.0.0.1"


def dev_directory(project_root: Path) -> Path:
    """Return the dev runner's directory under ``project_root``, created with a ``.gitignore`` that ignores it all.

    The directory holds the snapshot, which carries typed text in plain text.
    """
    directory = project_root / DISCOVERY_DIRNAME
    try:
        directory.mkdir(parents=True, exist_ok=True)
        ignore = directory / ".gitignore"
        if not ignore.exists():
            ignore.write_text("*\n", encoding="utf-8")
    except OSError:
        logger.debug("dev bridge: failed to prepare %s", directory, exc_info=True)
    return directory


# How long an HTTP worker waits for the UI thread to service a request before
# giving up (the UI thread may be busy laying out or blocked in a modal op).
_UI_CALL_TIMEOUT = 5.0

# How often the server looks for a shutdown request; ``shutdown()`` waits out
# the interval in progress.
_SERVER_POLL_INTERVAL = 0.05

# Type of a unit of UI-thread work: takes the App, returns anything.
_UIJob = Callable[["App"], Any]

_WAIT_FOR_DEFAULT_TIMEOUT = 3.0

# Every poll settles, and ``settle`` calls ``app.invalidate()``, so each poll
# queues a UI-thread job and a repaint request. The floor bounds that to ~200
# per second.
_WAIT_FOR_DEFAULT_MIN_INTERVAL = 0.005

# Cap on one sleep, as a share of the time left. Uncapped, a 1.4 s poll against
# a 3 s timeout sleeps 1.4 s and leaves room for a single further attempt.
_WAIT_FOR_REMAINING_SHARE = 4.0
# How long one ``/wait_comments`` holds its worker thread before answering with a timeout.
_WAIT_COMMENTS_DEFAULT_TIMEOUT = 300.0


class _UIThreadMarshaller:
    """Runs callables on the UI thread and returns their results synchronously.

    Mirrors the hot-reload controller's watcher-thread -> clock-drain pattern,
    but is request/response: the caller blocks until the UI thread produces a
    result (or raises), rather than fire-and-forget.
    """

    def __init__(self, app: "App", *, drain_interval: float = 0.03) -> None:
        self._app = app
        self._drain_interval = drain_interval
        self._queue: "queue.Queue[tuple[_UIJob, dict[str, Any], threading.Event]]" = queue.Queue()
        self._installed = False
        # Guards each job's "started" / "cancelled" mark, so a job either runs or times out, never both.
        self._claim_lock = threading.Lock()

    def call_on_ui_thread(self, job: _UIJob) -> Any:
        """Run ``job(app)`` on the UI thread and return its result.

        A job the UI thread has not started when the timeout passes never runs.
        A job it has started is waited for to the end.

        Raises:
            TimeoutError: If the UI thread does not start the job in time.
            Exception: Whatever ``job`` raised, re-raised on the caller's thread.
        """
        holder: dict[str, Any] = {}
        done = threading.Event()
        self._queue.put((job, holder, done))
        if not done.wait(_UI_CALL_TIMEOUT):
            with self._claim_lock:
                started = holder.get("started", False)
                if not started:
                    holder["cancelled"] = True
            if not started:
                raise TimeoutError("UI thread did not service the request in time")
            done.wait()
        if "error" in holder:
            raise holder["error"]
        return holder.get("result")

    def _drain(self, dt: float) -> None:
        """UI-thread tick: run every queued job, signalling each completion."""
        while True:
            try:
                job, holder, done = self._queue.get_nowait()
            except queue.Empty:
                return
            with self._claim_lock:
                if holder.get("cancelled", False):
                    continue
                holder["started"] = True
            try:
                holder["result"] = job(self._app)
            except Exception as exc:  # surfaced on the waiting worker thread
                holder["error"] = exc
            finally:
                done.set()

    def install(self) -> None:
        """Register the UI-thread drain on the pyglet clock."""
        if self._installed:
            return
        self._installed = True
        import pyglet

        pyglet.clock.schedule_interval(self._drain, self._drain_interval)

    def shutdown(self) -> None:
        """Unschedule the drain and fail any jobs still waiting."""
        if not self._installed:
            return
        self._installed = False
        try:
            import pyglet

            pyglet.clock.unschedule(self._drain)
        except Exception:
            logger.debug("dev bridge: failed to unschedule drain", exc_info=True)
        while True:
            try:
                _job, holder, done = self._queue.get_nowait()
            except queue.Empty:
                break
            holder["error"] = RuntimeError("dev bridge is shutting down")
            done.set()


def _parse_limit(query: str) -> Optional[int]:
    """Extract an integer ``limit`` from a URL query string, if present.

    Returns ``None`` when absent or unparseable, meaning "no cap -- return all".
    """
    from urllib.parse import parse_qs

    values = parse_qs(query).get("limit")
    if not values:
        return None
    try:
        return int(values[0])
    except (TypeError, ValueError):
        return None


def _parse_flag(query: str, name: str) -> bool:
    """Extract a boolean ``name`` flag from a URL query string.

    Accepts the usual truthy spellings (``1`` / ``true`` / ``yes`` / ``on``,
    case-insensitively) and a bare ``?name`` with no value. Anything else --
    including an absent parameter -- reads as ``False``, so a malformed flag
    degrades to the default rather than failing the request.
    """
    from urllib.parse import parse_qs

    values = parse_qs(query, keep_blank_values=True).get(name)
    if not values:
        return False
    return values[0].strip().lower() in ("", "1", "true", "yes", "on")


def _parse_capture_scope(query: str) -> dict[str, Any]:
    """Extract a ``/screenshot`` scope (``key`` / ``label`` / ``rect`` / ``padding``).

    Empty when the query names no target, meaning the whole frame. ``rect`` is
    ``x,y,w,h``; a malformed one raises ``ValueError`` so the request fails 400
    rather than quietly falling back to the full frame.
    """
    from urllib.parse import parse_qs

    params = parse_qs(query)
    scope: dict[str, Any] = {}
    for name in ("key", "label"):
        values = params.get(name)
        if values:
            scope[name] = values[0]
    rect_values = params.get("rect")
    if rect_values:
        parts = rect_values[0].split(",")
        if len(parts) != 4:
            raise ValueError("rect must be 'x,y,w,h'")
        scope["rect"] = [float(part) for part in parts]
    padding_values = params.get("padding")
    if padding_values:
        scope["padding"] = float(padding_values[0])
    return scope


def _render_screenshot(window: Any, scope: dict[str, Any]) -> bytes:
    """Render the whole frame, or just the region ``scope`` resolves to."""
    if not scope:
        return window._render_to_png_bytes()
    clip, _ = resolve_capture_rect(window, **scope)
    return window._render_to_png_bytes(clip=clip)


def _resolve_window(app: Any, spec: Any) -> Any:
    """Return the Window a request addresses; the main window by default.

    ``spec`` is a window id from ``status``'s ``windows`` listing (or ``None``
    / ``"main"`` for the main window — a deterministic default, since an
    agent-launched app does not reliably hold OS focus). An object without a
    ``_main_window`` (a bare host in tests) is treated as the window itself.
    """
    main = getattr(app, "_main_window", None)
    if main is None:
        if spec not in (None, "", "main"):
            raise TargetNotFoundError(f"no window addressing on this host (window={spec!r})")
        return app
    windows = getattr(app, "windows", ()) or ()
    if spec in (None, "", "main"):
        if main not in windows:
            ids = ", ".join(str(win.id) for win in windows)
            detail = f"open window ids: {ids}" if ids else "no open windows"
            raise TargetNotFoundError(f"main window is closed ({detail})")
        return main
    try:
        wid = int(spec)
    except (TypeError, ValueError):
        raise ValueError(f"invalid window id: {spec!r}") from None
    for win in windows:
        if getattr(win, "id", None) == wid:
            return win
    raise TargetNotFoundError(f"no open window with id {wid}")


def _settled_root(app: Any, spec: Any) -> Any:
    """Settle the window a request addresses and return its root, for a read on the UI thread."""
    window = _resolve_window(app, spec)
    settle(window)
    return window.root


def _read_comments(app: Any, spec: Any, comments: Optional[Comments]) -> dict[str, Any]:
    """Read the shared comment buffer even after the main window closes."""
    main = getattr(app, "_main_window", None)
    if spec is None and main is not None and main not in app.windows:
        # Marks belong to their own windows. There is no default tree for an unowned region.
        for window in app.windows:
            settle(window)
        root = None
    else:
        root = _settled_root(app, spec)
    return see_comments(root, comments, open_windows=getattr(app, "windows", None))


def _list_windows(app: Any) -> Optional[list[dict[str, Any]]]:
    """Summarize the open windows for ``status``, or ``None`` on a bare host."""
    if getattr(app, "_main_window", None) is None:
        return None
    windows: list[dict[str, Any]] = []
    for win in getattr(app, "windows", ()) or ():
        windows.append(
            {
                "id": getattr(win, "id", None),
                "title": getattr(win, "title", None),
                "main": bool(getattr(win, "is_main", False)),
                "focused": bool(getattr(win, "_os_active", False)),
            }
        )
    return windows


# Runtime-log levels that count as a real failure for ``status``'s error_count,
# so ordinary WARNING noise does not read as "the app died".
_STATUS_ERROR_LEVELS = frozenset({"ERROR", "CRITICAL"})


def _probe_app(app: "App") -> tuple[Optional[str], bool, Optional[list[dict[str, Any]]]]:
    """Read the live signals ``status`` needs off the app (UI thread).

    Returns ``(title, blank, windows)``: the main window's title, whether its
    current frame is a single uniform color (see ``Window._frame_is_blank``),
    and the open-windows listing (``None`` on a bare single-host). The blank
    probe renders, so it is defended -- a render failure reports
    ``blank=False`` (do not claim blank) rather than aborting the status call.
    """
    try:
        host = _resolve_window(app, None)
    except TargetNotFoundError:
        # Keep the open windows discoverable without rendering the closed main window.
        return None, False, _list_windows(app)
    title = host.title
    try:
        blank = bool(host._frame_is_blank())
    except Exception:
        logger.debug("dev bridge: blank-frame probe raised", exc_info=True)
        blank = False
    return title, blank, _list_windows(app)


def _latest_reload(journal: Optional[ReloadJournal]) -> Optional[dict[str, Any]]:
    """Return the newest reload as ``{"seq", "outcome"}``, or ``None`` if none.

    A compact roll-up of :class:`ReloadJournal` for ``status``: ``outcome ==
    "error"`` flags that the last save did not compile (the live UI is stale),
    and ``seq`` lets a client tell a new reload from the one it already saw.
    """
    if journal is None:
        return None
    events = journal.recent(1)
    if not events:
        return None
    event = events[-1]
    return {"seq": event.seq, "outcome": event.outcome}


def _error_count(runtime_journal: Optional[RuntimeJournal]) -> int:
    """Count retained runtime events at ERROR/CRITICAL for ``status``.

    Covers both uncaught exceptions (excepthook / background thread) and
    swallowed callback exceptions the framework logs at ERROR, while excluding
    WARNING noise -- a nonzero count means "something failed at runtime". The
    count is cumulative over the journal's retained tail (a presence signal);
    drill into ``runtime_log`` for the detail.
    """
    if runtime_journal is None:
        return 0
    return sum(1 for event in runtime_journal.recent() if event.level in _STATUS_ERROR_LEVELS)


def _build_status(
    marshaller: _UIThreadMarshaller,
    journal: Optional[ReloadJournal],
    runtime_journal: Optional[RuntimeJournal],
    comments: Optional[Comments] = None,
) -> dict[str, Any]:
    """Aggregate a cheap liveness/health snapshot of the running app.

    A thin roll-up over existing primitives -- the app (title + blank-frame
    probe, read on the UI thread), the reload journal (newest reload outcome),
    and the runtime journal (retained error count) -- so an agent can answer
    "is it up and healthy?" without the widget tree or a screenshot. Reaching
    this code at all means the bridge is up, so ``running`` is always ``True``;
    a *stopped* app surfaces earlier as a failed discovery on the client.
    """
    (title, blank, windows), summary = marshaller.call_on_ui_thread(
        lambda app: (
            _probe_app(app),
            comments.summary(open_windows=getattr(app, "windows", None)) if comments is not None else None,
        )
    )
    return {
        "running": True,
        "title": title,
        "blank": blank,
        "windows": windows,
        "last_reload": _latest_reload(journal),
        "error_count": _error_count(runtime_journal),
        # A pull-only surface nobody calls does not exist. ``status`` is the
        # cheapest tool and the one called first, so it is the most reliable
        # place for an agent to notice the human marked something.
        "comments": summary,
    }


def _answer_comments(app: Any, comments: Optional[Comments], answers: Any) -> dict[str, Any]:
    """Write the agent's answers on their marks, then repaint; return the numbers answered.

    All or nothing: a malformed answer, an unknown number or an unknown outcome
    is a ``ValueError`` before any mark is written.
    """
    if comments is None:
        raise ValueError("comments are not enabled on this bridge")
    if not isinstance(answers, list) or not answers:
        raise ValueError("answers must be a non-empty list of {index, outcome, text}")
    parsed: list[tuple[int, str, str]] = []
    for answer in answers:
        if not isinstance(answer, dict):
            raise ValueError("each answer must be {index, outcome, text}")
        index, outcome, text = answer.get("index"), answer.get("outcome"), answer.get("text", "")
        if not isinstance(index, int) or not comments.has(index):
            raise ValueError(f"no comment is numbered {index!r}")
        if outcome not in OUTCOMES:
            raise ValueError(f"outcome must be one of {', '.join(OUTCOMES)}, not {outcome!r}")
        if not isinstance(text, str):
            raise ValueError("text must be a string")
        parsed.append((index, outcome, text))
    for index, outcome, text in parsed:
        comments.answer(index, outcome, text)
    for window in getattr(app, "windows", None) or (app,):
        try:
            window.invalidate(content=False)
        except Exception:
            logger.debug("dev bridge: invalidate after answer_comments failed", exc_info=True)
    return {"answered": [index for index, _outcome, _text in parsed]}


def _run_wait_comments(comments: Optional[Comments], body: dict[str, Any]) -> dict[str, Any]:
    """Block on the HTTP worker thread until the human sends the comments, or the timeout passes.

    ``since`` is the ``sent`` the caller last saw, so a send that came in before
    the call still satisfies it; omitted, the wait is for the next send.
    Returns a structured result, never raising on the timeout: ``satisfied``
    is the outcome, ``sent`` the ``seq`` the human last sent, and ``waited``
    the seconds spent.

    Raises:
        ValueError: If comments are not enabled, or ``since`` / ``timeout`` are invalid.
    """
    if comments is None:
        raise ValueError("comments are not enabled on this bridge")
    since = body.get("since")
    if since is None:
        since = comments.summary()["sent"]
    if isinstance(since, bool) or not isinstance(since, int) or since < 0:
        raise ValueError(f"since must be a non-negative integer, not {since!r}")
    timeout = max(0.0, float(body.get("timeout", _WAIT_COMMENTS_DEFAULT_TIMEOUT)))
    started = time.monotonic()
    satisfied = comments.wait(since, timeout)
    return {
        "satisfied": satisfied,
        "timed_out": not satisfied,
        "sent": comments.summary()["sent"],
        "waited": round(time.monotonic() - started, 3),
    }


def _run_wait_for(marshaller: _UIThreadMarshaller, body: dict[str, Any]) -> dict[str, Any]:
    """Poll a tree condition until it holds or the timeout elapses.

    The loop stays on the HTTP worker thread: each poll marshals a
    :func:`~nuiitivet.dev.action.check_condition` (settle + evaluate) onto the
    UI thread, then the worker sleeps. Running the loop inside one UI-thread job
    would freeze the async work the caller is waiting on.

    Each gap between polls is the previous poll's duration, floored by
    ``min_interval`` and capped at a share of the time left: a poll costs
    O(tree), so a fixed gap would spin on a big tree and idle on a small one.

    Returns a structured result (never raises on timeout): ``satisfied`` is the
    outcome, ``timed_out`` distinguishes a miss from a hit, and ``waited`` /
    ``polls`` report the effort so the agent can decide its next step.

    Raises:
        ValueError: If the condition is empty or the numeric params are invalid.
    """
    key = body.get("key")
    label = body.get("label")
    text = body.get("text")
    window_spec = body.get("window")
    present = bool(body.get("present", True))
    if key is None and label is None and text is None:
        raise ValueError("wait_for needs one of: key, label, text")
    timeout = max(0.0, float(body.get("timeout", _WAIT_FOR_DEFAULT_TIMEOUT)))
    min_interval = max(0.0, float(body.get("min_interval", _WAIT_FOR_DEFAULT_MIN_INTERVAL)))

    condition = {"present": present}
    for name, value in (("key", key), ("label", label), ("text", text)):
        if value is not None:
            condition[name] = value

    started = time.monotonic()
    deadline = started + timeout
    polls = 0
    while True:
        polls += 1
        poll_started = time.monotonic()
        satisfied = bool(
            marshaller.call_on_ui_thread(
                lambda app: check_condition(
                    _resolve_window(app, window_spec),
                    key=key,
                    label=label,
                    text=text,
                    present=present,
                )
            )
        )
        now = time.monotonic()
        if satisfied:
            return {
                "satisfied": True,
                "timed_out": False,
                "waited": round(now - started, 3),
                "polls": polls,
                "condition": condition,
            }
        remaining = deadline - now
        if remaining <= 0:
            return {
                "satisfied": False,
                "timed_out": True,
                "waited": round(now - started, 3),
                "polls": polls,
                "condition": condition,
            }
        # ``min`` outside ``max``, not a clamp: near the deadline the cap drops
        # below the floor, and a clamp with ``hi < lo`` is undefined.
        elapsed = now - poll_started
        time.sleep(
            max(
                0.0,
                min(
                    max(elapsed, min_interval),
                    remaining / _WAIT_FOR_REMAINING_SHARE,
                ),
            )
        )


def _profile_start() -> dict[str, Any]:
    """Start a profiling session; report whether one was already running."""
    was_active = profiling.active_session() is not None
    profiling.start()
    return {"active": True, "was_active": was_active}


def _profile_stop() -> dict[str, Any]:
    """Stop the profiling session and return its report (``None`` if idle)."""
    session = profiling.stop()
    return {"active": False, "report": session.report() if session is not None else None}


def _make_handler(
    marshaller: _UIThreadMarshaller,
    journal: Optional[ReloadJournal],
    interaction_journal: Optional[InteractionJournal],
    runtime_journal: Optional[RuntimeJournal],
    runtime_capture: Optional[RuntimeLogCapture],
    comments: Optional[Comments] = None,
    restarter: Optional["Restarter"] = None,
) -> type[BaseHTTPRequestHandler]:
    """Build the request handler class bound to ``marshaller`` and the journals."""

    class _Handler(BaseHTTPRequestHandler):
        # Silence the default stderr access log; the runner owns dev output.
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            logger.debug("dev bridge: " + format, *args)

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_png(self, data: bytes) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _fail(self, status: int, message: str) -> None:
            self._send_json(status, {"error": message})

        def _read_json_body(self) -> dict[str, Any]:
            """Parse the request body as a JSON object (``{}`` when empty)."""
            try:
                length = int(self.headers.get("Content-Length", 0))
            except (TypeError, ValueError):
                length = 0
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            if not raw:
                return {}
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("request body must be a JSON object")
            return payload

        def do_POST(self) -> None:  # noqa: N802 (http.server API)
            path = self.path.split("?", 1)[0].rstrip("/")
            try:
                body = self._read_json_body()
            except ValueError as exc:
                self._fail(400, f"invalid JSON body: {exc}")
                return
            try:
                if path == "/click":
                    result = marshaller.call_on_ui_thread(
                        lambda app: click(
                            _resolve_window(app, body.get("window")),
                            key=body.get("key"),
                            label=body.get("label"),
                            x=body.get("x"),
                            y=body.get("y"),
                            button=body.get("button"),
                        )
                    )
                elif path == "/scroll":
                    result = marshaller.call_on_ui_thread(
                        lambda app: scroll(
                            _resolve_window(app, body.get("window")),
                            key=body.get("key"),
                            label=body.get("label"),
                            x=body.get("x"),
                            y=body.get("y"),
                            dx=body.get("dx", 0.0),
                            dy=body.get("dy", 0.0),
                            modifiers=body.get("modifiers", 0),
                        )
                    )
                elif path == "/scroll_into_view":
                    result = marshaller.call_on_ui_thread(
                        lambda app: scroll_into_view(
                            _resolve_window(app, body.get("window")),
                            key=body.get("key"),
                            label=body.get("label"),
                            align=body.get("align", "nearest"),
                        )
                    )
                elif path == "/type":
                    result = marshaller.call_on_ui_thread(
                        lambda app: type_text(
                            _resolve_window(app, body.get("window")), body.get("text", "")
                        )
                    )
                elif path == "/key":
                    result = marshaller.call_on_ui_thread(
                        lambda app: press_key(
                            _resolve_window(app, body.get("window")),
                            body.get("key", ""),
                            body.get("modifiers", 0),
                        )
                    )
                elif path == "/answer_comments":
                    # The agent -> human half of a comment: written on the UI
                    # thread, where the mode reads the buffer.
                    result = marshaller.call_on_ui_thread(
                        lambda app: _answer_comments(app, comments, body.get("answers"))
                    )
                elif path == "/wait_for":
                    # Its own worker-thread poll loop; it marshals each poll onto
                    # the UI thread rather than running as one UI-thread job.
                    result = _run_wait_for(marshaller, body)
                elif path == "/wait_comments":
                    # Blocks this worker thread on the buffer's condition; the
                    # send that releases it comes from the UI thread.
                    result = _run_wait_comments(comments, body)
                elif path == "/runtime_log/verbose":
                    # A process-wide de-dup toggle -- no UI-thread hop, no app
                    # state touched. Absent when the bridge runs without capture
                    # (e.g. tests), reported as unsupported rather than silently
                    # ignored so a client is not misled about the mode.
                    if runtime_capture is None:
                        self._fail(404, "runtime log capture is not enabled")
                        return
                    enabled = bool(body.get("enabled", False))
                    result = {"verbose": runtime_capture.set_verbose(enabled)}
                elif path == "/profile/start":
                    # On the UI thread: start() swaps class-level paint methods,
                    # which must not happen while a frame is mid-paint.
                    result = marshaller.call_on_ui_thread(lambda app: _profile_start())
                elif path == "/profile/stop":
                    result = marshaller.call_on_ui_thread(lambda app: _profile_stop())
                elif path == "/snapshot":
                    if restarter is None:
                        self._fail(404, "snapshots are not enabled on this bridge")
                        return
                    result = marshaller.call_on_ui_thread(restarter.snapshot)
                elif path == "/restart":
                    if restarter is None:
                        self._fail(404, "restart is not enabled on this bridge")
                        return
                    fresh = bool(body.get("fresh", False))
                    self._send_json(200, marshaller.call_on_ui_thread(lambda app: restarter.request(fresh)))
                    # After the answer is sent: closing the app shuts this server down.
                    try:
                        marshaller.call_on_ui_thread(lambda app: app.exit())
                    except Exception:
                        # An app that did not close must not restart at its next close.
                        restarter.mode = None
                        logger.warning("dev bridge: closing the app for a restart failed", exc_info=True)
                    return
                else:
                    self._fail(404, f"unknown endpoint: {path}")
                    return
            except TimeoutError as exc:
                self._fail(504, str(exc))
            except TargetNotFoundError as exc:
                self._fail(404, str(exc))
            except (ValueError, KeyError) as exc:
                self._fail(400, f"{type(exc).__name__}: {exc}")
            except Exception as exc:
                logger.debug("dev bridge: action failed", exc_info=True)
                self._fail(500, f"{type(exc).__name__}: {exc}")
            else:
                self._send_json(200, result)

        def do_GET(self) -> None:  # noqa: N802 (http.server API)
            from urllib.parse import parse_qs

            raw_path, _, query = self.path.partition("?")
            path = raw_path.rstrip("/")
            window_values = parse_qs(query).get("window")
            window_spec = window_values[0] if window_values else None
            try:
                if path in ("", "/health"):
                    self._send_json(200, {"status": "ok"})
                elif path == "/status":
                    # A cheap liveness/health roll-up: title + blank-frame probe
                    # (one UI-thread hop) plus the reload/runtime journals. The
                    # positively-named alternative to a screenshot for "is it up
                    # and healthy?".
                    self._send_json(
                        200, _build_status(marshaller, journal, runtime_journal, comments)
                    )
                elif path == "/restore_report":
                    # On the UI thread, after a layout: a restart's caller acts on the screen next.
                    def _report(app: Any) -> dict[str, Any]:
                        for window in app.windows:
                            settle(window)
                        return {"report": restarter.restore_report if restarter is not None else None}

                    self._send_json(200, marshaller.call_on_ui_thread(_report))
                elif path == "/describe_tree":
                    tree = marshaller.call_on_ui_thread(lambda app: describe_tree(_settled_root(app, window_spec)))
                    self._send_json(200, {"tree": tree})
                elif path == "/describe_state":
                    # ``include_animations`` opts the per-frame ``Animatable``
                    # channels back in; they are filtered out by default because
                    # they dominated the payload.
                    include_animations = _parse_flag(query, "include_animations")
                    state = marshaller.call_on_ui_thread(
                        lambda app: describe_state(
                            _settled_root(app, window_spec),
                            include_animations=include_animations,
                        )
                    )
                    self._send_json(200, {"state": state})
                elif path == "/see_comments":
                    # What the *human* pointed at and wrote, the mirror of
                    # describe_tree / describe_state. Read on the UI thread: the
                    # payload carries each member's live rect plus a scoped
                    # tree/state dump.
                    self._send_json(
                        200,
                        marshaller.call_on_ui_thread(lambda app: _read_comments(app, window_spec, comments)),
                    )
                elif path == "/screenshot":
                    scope = _parse_capture_scope(query)
                    png = marshaller.call_on_ui_thread(
                        lambda app: _render_screenshot(_resolve_window(app, window_spec), scope)
                    )
                    self._send_png(png)
                elif path == "/reload_log":
                    # A plain buffer read -- no UI-thread hop needed; the journal
                    # is its own lock. Absent when the bridge runs without a
                    # controller (e.g. tests), which reads as an empty log.
                    events = (
                        journal.recent(_parse_limit(query)) if journal is not None else []
                    )
                    self._send_json(200, {"events": [event.to_dict() for event in events]})
                elif path == "/interaction_log":
                    # Like ``/reload_log``: a plain buffer read, no UI-thread hop.
                    # Absent when the bridge runs without a recorder (e.g. tests),
                    # which reads as an empty log.
                    actions = (
                        interaction_journal.recent(_parse_limit(query))
                        if interaction_journal is not None
                        else []
                    )
                    self._send_json(200, {"events": [action.to_dict() for action in actions]})
                elif path == "/runtime_log":
                    # Like ``/reload_log``: a plain buffer read, no UI-thread hop.
                    # Absent when the bridge runs without capture (e.g. tests),
                    # which reads as an empty log.
                    runtime_events = (
                        runtime_journal.recent(_parse_limit(query))
                        if runtime_journal is not None
                        else []
                    )
                    self._send_json(
                        200, {"events": [event.to_dict() for event in runtime_events]}
                    )
                elif path == "/runtime_log/verbose":
                    verbose = runtime_capture.is_verbose() if runtime_capture is not None else False
                    self._send_json(200, {"verbose": verbose})
                elif path == "/profile":
                    # Status only -- the report comes from ``/profile/stop``.
                    self._send_json(200, {"active": profiling.active_session() is not None})
                else:
                    self._fail(404, f"unknown endpoint: {path}")
            except TimeoutError as exc:
                self._fail(504, str(exc))
            except TargetNotFoundError as exc:
                self._fail(404, str(exc))
            except ValueError as exc:
                self._fail(400, f"{type(exc).__name__}: {exc}")
            except Exception as exc:
                logger.debug("dev bridge: request failed", exc_info=True)
                self._fail(500, f"{type(exc).__name__}: {exc}")

    return _Handler


class DevBridge:
    """The localhost control channel for one running dev app.

    It listens on the loopback address only.

    Lifecycle mirrors :class:`~nuiitivet.dev.controller.HotReloadController`:
    :meth:`install` (register the UI-thread drain) then :meth:`start` before the
    event loop runs, and :meth:`shutdown` after it exits.
    """

    def __init__(
        self,
        app: "App",
        project_root: Path,
        *,
        journal: Optional[ReloadJournal] = None,
        interaction_journal: Optional[InteractionJournal] = None,
        runtime_journal: Optional[RuntimeJournal] = None,
        runtime_capture: Optional[RuntimeLogCapture] = None,
        comments: Optional[Comments] = None,
        restarter: Optional["Restarter"] = None,
    ) -> None:
        self._app = app
        self._project_root = project_root.resolve()
        # Serves ``/snapshot`` and ``/restart``; a restart's new process tells itself apart by ``run``.
        self._restarter = restarter
        self._run = uuid.uuid4().hex
        # Shared with the hot-reload controller, which records reload outcomes
        # into it; the bridge serves them at ``/reload_log``.
        self._journal = journal
        # Shared with the app's ``InteractionRecorder``, which records the human's
        # coarse UI actions into it; the bridge serves them at
        # ``/interaction_log``.
        self._interaction_journal = interaction_journal
        # Written by the runtime-log capture taps (log records + uncaught
        # exceptions); the bridge serves them at ``/runtime_log`` and toggles
        # verbose capture via the capture handle at ``/runtime_log/verbose``.
        self._runtime_journal = runtime_journal
        self._runtime_capture = runtime_capture
        # Written by the app's comment mode when the human marks a widget;
        # the bridge serves it at ``/see_comments``.
        self._comments = comments
        self._marshaller = _UIThreadMarshaller(app)
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self._discovery_path: Optional[Path] = None

    @property
    def port(self) -> Optional[int]:
        """The bound port, or ``None`` before :meth:`start`."""
        if self._server is None:
            return None
        return int(self._server.server_address[1])

    def install(self) -> None:
        """Register the UI-thread drain (call before the event loop runs)."""
        self._marshaller.install()

    def start(self) -> None:
        """Bind the HTTP server and start serving on a background thread.

        Refuses to start outside a dev session -- the bridge is never opened in
        production.
        """
        if current_dev_session() is None:
            raise RuntimeError("DevBridge may only start under an active dev session")
        if self._server is not None:
            return

        handler = _make_handler(
            self._marshaller,
            self._journal,
            self._interaction_journal,
            self._runtime_journal,
            self._runtime_capture,
            self._comments,
            self._restarter,
        )
        self._server = ThreadingHTTPServer((LOOPBACK_HOST, 0), handler)
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            kwargs={"poll_interval": _SERVER_POLL_INTERVAL},
            name="nuiitivet-dev-bridge",
            daemon=True,
        )
        self._thread.start()
        self._write_discovery()

    def _write_discovery(self) -> None:
        """Publish the bound port so CLI clients can find this app."""
        port = self.port
        if port is None:
            return
        directory = dev_directory(self._project_root)
        try:
            path = directory / DISCOVERY_FILENAME
            # ``pid`` lets clients detect a stale file left by a crashed app
            # (abnormal exit skips :meth:`shutdown`, so the file survives).
            payload = {"port": port, "pid": os.getpid(), "run": self._run}
            path.write_text(json.dumps(payload), encoding="utf-8")
            self._discovery_path = path
        except OSError:
            logger.debug("dev bridge: failed to write discovery file", exc_info=True)

    def shutdown(self) -> None:
        """Stop serving, remove the discovery file, and release the drain and every waiting worker."""
        if self._comments is not None:
            self._comments.close()
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                logger.debug("dev bridge: server shutdown raised", exc_info=True)
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        if self._discovery_path is not None:
            try:
                self._discovery_path.unlink(missing_ok=True)
            except OSError:
                logger.debug("dev bridge: failed to remove discovery file", exc_info=True)
            self._discovery_path = None
        self._marshaller.shutdown()
