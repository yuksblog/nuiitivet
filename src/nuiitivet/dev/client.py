"""Client side of the dev bridge: discover a running app and call it.

The CLI subcommands (``python -m nuiitivet.dev screenshot`` /
``describe-tree``) run in a *separate* process from the app. They locate the
running bridge by reading the discovery file the app wrote
(``<project_root>/.nuiitivet/dev-bridge.json``), then issue plain HTTP requests.
Kept dependency-free (``urllib``) so the CLI has no runtime requirements beyond
the standard library. The client speaks plain HTTP to the loopback address only,
so it opens requests through its own handler set and never builds a TLS context.

A crashed app exits without running :meth:`DevBridge.shutdown`, leaving a stale
discovery file behind. Clients defend against this two ways: the file records
the app's ``pid`` and is ignored (and removed) when that process is gone, and a
connection refused at request time is likewise treated as a dead bridge and
cleans the file up.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Optional, Sequence
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import (
    HTTPDefaultErrorHandler,
    HTTPErrorProcessor,
    HTTPHandler,
    HTTPRedirectHandler,
    OpenerDirector,
    Request,
    UnknownHandler,
)

from .bridge import (
    DISCOVERY_DIRNAME,
    DISCOVERY_FILENAME,
    LOOPBACK_HOST,
    _WAIT_COMMENTS_DEFAULT_TIMEOUT,
    _WAIT_FOR_DEFAULT_TIMEOUT,
)


# How long a restart waits for the new process: it imports the app and runs main() again.
_RESTART_TIMEOUT = 60.0


class BridgeNotFoundError(RuntimeError):
    """No running dev bridge could be discovered (or it is no longer alive)."""


_NOT_RUNNING_HINT = (
    "No running nuiitivet dev app found. Start one with "
    "'python -m nuiitivet.dev run <app.py>' first."
)


def _pid_alive_windows(pid: int) -> bool:
    """Windows process-existence probe.

    ``os.kill(pid, 0)`` must never be used here: on Windows CPython maps
    ``os.kill`` to ``TerminateProcess``, so signal 0 would *kill* a live process
    rather than probe it. Instead open the process for ``SYNCHRONIZE`` and ask
    whether its handle is signaled -- a running process is not signaled
    (``WAIT_TIMEOUT``); an exited one is.
    """
    if sys.platform != "win32":  # pragma: no cover - narrows platform for mypy
        return True
    import ctypes
    from ctypes import wintypes

    PROCESS_SYNCHRONIZE = 0x00100000
    ERROR_ACCESS_DENIED = 5
    WAIT_TIMEOUT = 0x00000102

    kernel32 = ctypes.windll.kernel32
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]

    handle = kernel32.OpenProcess(PROCESS_SYNCHRONIZE, False, pid)
    if not handle:
        # No handle: the pid is gone, unless we were merely denied access (the
        # process exists but is owned by another user) -- treat that as alive.
        return kernel32.GetLastError() == ERROR_ACCESS_DENIED
    try:
        return kernel32.WaitForSingleObject(handle, 0) == WAIT_TIMEOUT
    finally:
        kernel32.CloseHandle(handle)


def _pid_alive(pid: int) -> bool:
    """Return whether a process with ``pid`` currently exists (cross-platform).

    POSIX (macOS/Linux) uses ``os.kill(pid, 0)``, which sends no signal and only
    probes existence; a ``PermissionError`` means the process exists but is owned
    by someone else, which still counts as alive. Windows uses a non-destructive
    handle probe (see :func:`_pid_alive_windows`).
    """
    if pid <= 0:
        return False
    if sys.platform == "win32":
        try:
            return _pid_alive_windows(pid)
        except OSError:
            # If the probe itself fails, assume alive so a valid discovery file
            # is never deleted out from under a running app.
            return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def find_discovery_file(start: Optional[Path] = None) -> Optional[Path]:
    """Search ``start`` and its parents for the bridge discovery file.

    Args:
        start: Directory to begin the upward search from (defaults to cwd).

    Returns:
        The path to the discovery file, or ``None`` if none was found.
    """
    directory = (start or Path.cwd()).resolve()
    for candidate in (directory, *directory.parents):
        path = candidate / DISCOVERY_DIRNAME / DISCOVERY_FILENAME
        if path.is_file():
            return path
    return None


def _unlink_quietly(path: Optional[Path]) -> None:
    if path is None:
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _build_opener() -> OpenerDirector:
    """Return an opener that speaks plain HTTP and nothing else.

    ``urlopen`` and ``build_opener`` both add an ``HTTPSHandler``, whose
    constructor builds a default SSL context. That context honours
    ``SSLKEYLOGFILE``, so an unwritable value there would break every bridge
    call before it reached the socket. ``ProxyHandler`` is left out too: an
    environment proxy must never sit between the CLI and a loopback bridge.
    """
    opener = OpenerDirector()
    for handler in (
        HTTPHandler(),
        HTTPDefaultErrorHandler(),
        HTTPRedirectHandler(),
        HTTPErrorProcessor(),
        UnknownHandler(),
    ):
        opener.add_handler(handler)
    return opener


_OPENER = _build_opener()


def _extract_error(exc: URLError) -> str:
    """Pull the server's ``{"error": ...}`` message out of a failed response.

    HTTP error responses still carry a body; the bridge puts a human-readable
    reason there. Fall back to the raw exception text if it cannot be decoded.
    """
    body = getattr(exc, "read", None)
    if callable(body):
        try:
            payload = json.loads(exc.read().decode("utf-8"))  # type: ignore[attr-defined]
            if isinstance(payload, dict) and payload.get("error"):
                return str(payload["error"])
        except Exception:
            pass
    return str(exc)


class BridgeClient:
    """A thin HTTP client for one discovered dev bridge.

    It calls the loopback address only.
    """

    def __init__(
        self,
        port: int,
        *,
        timeout: float = 10.0,
        discovery_path: Optional[Path] = None,
        run: Optional[str] = None,
        pid: int = 0,
    ) -> None:
        self._base = f"http://{LOOPBACK_HOST}:{port}"
        self._timeout = timeout
        # Set when discovered from a file, so a dead bridge can be cleaned up.
        self._discovery_path = discovery_path
        # The run the discovery file named, and its process; a restart waits for another run.
        self._run = run
        self._pid = pid

    @classmethod
    def discover(cls, start: Optional[Path] = None, *, timeout: float = 10.0) -> "BridgeClient":
        """Locate the running bridge via its discovery file.

        A file whose recorded ``pid`` no longer exists is treated as stale: it is
        removed and discovery fails as if no app were running. The file names a
        port only; the client always calls the loopback address.

        Raises:
            BridgeNotFoundError: If no live discovery file could be found.
        """
        path = find_discovery_file(start)
        if path is None:
            raise BridgeNotFoundError(_NOT_RUNNING_HINT)
        try:
            info = json.loads(path.read_text(encoding="utf-8"))
            port = int(info["port"])
            pid = int(info.get("pid", 0))
            run = info.get("run")
        except (OSError, ValueError, KeyError) as exc:
            raise BridgeNotFoundError(f"Bridge discovery file is invalid: {path} ({exc})") from exc

        if pid and not _pid_alive(pid):
            _unlink_quietly(path)
            raise BridgeNotFoundError(
                f"The dev app (pid {pid}) that wrote {path} is no longer running. "
                "Start one with 'python -m nuiitivet.dev run <app.py>'."
            )

        return cls(port, timeout=timeout, discovery_path=path, run=run if isinstance(run, str) else None, pid=pid)

    def _get(self, endpoint: str) -> tuple[bytes, str]:
        """GET ``endpoint``; return ``(body, content_type)``.

        A connection refused means the bridge is gone (crashed without cleanup);
        the stale discovery file is removed and :class:`BridgeNotFoundError` is
        raised. An error status carries the server's ``{"error": ...}`` message
        through as a :class:`RuntimeError`, as :meth:`_post` does -- an addressing
        mistake such as an unknown ``window`` id has to name itself rather than
        surface as a bare "HTTP Error 404".
        """
        try:
            with _OPENER.open(f"{self._base}{endpoint}", timeout=self._timeout) as response:
                content_type = response.headers.get("Content-Type", "")
                return response.read(), content_type
        except URLError as exc:
            if isinstance(exc.reason, ConnectionError):
                _unlink_quietly(self._discovery_path)
                raise BridgeNotFoundError(_NOT_RUNNING_HINT) from exc
            message = _extract_error(exc)
            raise RuntimeError(message) from exc

    def _post(
        self, endpoint: str, payload: dict[str, Any], *, timeout: Optional[float] = None
    ) -> dict[str, Any]:
        """POST ``payload`` as JSON to ``endpoint``; return the decoded response.

        A connection refused is treated as a dead bridge (see :meth:`_get`). An
        error status carries the server's ``{"error": ...}`` message through as a
        :class:`RuntimeError` so the CLI can print something actionable.

        ``timeout`` overrides the socket read timeout for endpoints that block
        server-side (``/wait_for`` polls up to its own deadline); ``None`` uses
        the client default.
        """
        data = json.dumps(payload).encode("utf-8")
        request = Request(
            f"{self._base}{endpoint}",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with _OPENER.open(request, timeout=timeout or self._timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except URLError as exc:
            if isinstance(exc.reason, ConnectionError):
                _unlink_quietly(self._discovery_path)
                raise BridgeNotFoundError(_NOT_RUNNING_HINT) from exc
            message = _extract_error(exc)
            raise RuntimeError(message) from exc

    def status(self) -> dict[str, Any]:
        """Fetch a cheap liveness/health snapshot of the running app.

        Aggregates ``{running, title, last_reload, error_count, blank}`` without
        the widget tree or a screenshot: ``running`` is always ``True`` when this
        returns (a stopped app surfaces as :class:`BridgeNotFoundError` from
        :meth:`discover`); ``title`` is the resolved window title; ``last_reload``
        is the newest reload's ``{"seq", "outcome"}`` (or ``None``);
        ``error_count`` is the number of retained ERROR/CRITICAL runtime events;
        ``blank`` flags a single-uniform-color frame (a "white screen"). The
        positively-named answer to "is the app up and healthy?" -- prefer it over
        ``screenshot`` for startup/liveness checks.
        """
        body, _ = self._get("/status")
        return json.loads(body.decode("utf-8"))

    def describe_tree(self, *, window: Optional[int] = None) -> dict[str, Any]:
        """Fetch the structural tree description of what the running app has on screen.

        ``window`` selects an open window by id (see ``status``'s ``windows``
        listing); ``None`` addresses the main window.
        """
        endpoint = "/describe_tree" if window is None else f"/describe_tree?window={int(window)}"
        body, _ = self._get(endpoint)
        payload = json.loads(body.decode("utf-8"))
        return payload.get("tree", {})

    def see_comments(self) -> dict[str, Any]:
        """Fetch what the human marked in comment mode.

        The human -> agent direction of the loop: where ``describe_tree`` and
        ``describe_state`` report what the app *is*, this reports what the human
        *meant* -- the widgets they deliberately pointed at, each with its
        identity, rect, and a tree/state dump scoped to it.
        """
        body, _ = self._get("/see_comments")
        payload: dict[str, Any] = json.loads(body.decode("utf-8"))
        return payload

    def answer_comments(self, answers: list[dict[str, Any]]) -> dict[str, Any]:
        """Write an answer on each comment named: ``{index, outcome, text}`` per entry.

        ``outcome`` is ``"done"``, ``"refused"`` or ``"question"``. An unknown
        number or outcome is refused as a whole, with nothing written.
        """
        return self._post("/answer_comments", {"answers": answers})

    def wait_comments(
        self, *, since: Optional[int] = None, timeout: Optional[float] = None
    ) -> dict[str, Any]:
        """Block until the human sends the comments, or ``timeout`` seconds pass.

        ``since`` is the ``sent`` last seen, from ``see_comments`` or ``status``;
        a send after it returns at once. Omitted, the wait is for the next send.
        Returns the bridge's ``satisfied`` / ``timed_out`` / ``sent`` / ``waited``
        result, and never raises on a plain timeout.
        """
        payload: dict[str, Any] = {}
        if since is not None:
            payload["since"] = since
        if timeout is not None:
            payload["timeout"] = timeout
        server_deadline = timeout if timeout is not None else _WAIT_COMMENTS_DEFAULT_TIMEOUT
        return self._post("/wait_comments", payload, timeout=self._timeout + max(0.0, server_deadline))

    def describe_state(
        self, include_animations: bool = False, *, window: Optional[int] = None
    ) -> dict[str, Any]:
        """Fetch the ``State`` values of the running app.

        Complements :meth:`describe_tree`: it returns the live State values
        behind the tree, in the same nested shape (``{"type", optional identity,
        optional "state", optional "children"}``) pruned to state-bearing nodes,
        so the two views join structurally. A ``state`` entry is a name -> value
        map; a derived value is ``{"value", "kind": "computed"}``.

        Animation (``Animatable``) state is omitted by default, since a widget's
        per-frame animation channels otherwise dominate the payload; pass
        ``include_animations=True`` when the animation itself is the subject.
        """
        endpoint = "/describe_state"
        params = []
        if include_animations:
            params.append("include_animations=1")
        if window is not None:
            params.append(f"window={int(window)}")
        if params:
            endpoint += "?" + "&".join(params)
        body, _ = self._get(endpoint)
        payload = json.loads(body.decode("utf-8"))
        return payload.get("state", {})

    def reload_log(self, limit: Optional[int] = None) -> list[dict[str, Any]]:
        """Fetch recent hot-reload events from the running app.

        Each event is ``{"seq", "timestamp", "outcome", optional "modules",
        "changed", optional "error"}``, oldest-first. ``changed`` lists the
        modules whose source actually changed (empty for a no-op save). ``limit``
        caps the result to the newest ``limit`` events; ``None`` returns all
        retained events.
        """
        endpoint = "/reload_log" if limit is None else f"/reload_log?limit={int(limit)}"
        body, _ = self._get(endpoint)
        payload = json.loads(body.decode("utf-8"))
        return payload.get("events", [])

    def interaction_log(self, limit: Optional[int] = None) -> list[dict[str, Any]]:
        """Fetch the human's recent coarse UI actions from the running app.

        Each event is ``{"seq", "timestamp", "kind", ...}``, oldest-first: a
        ``click`` carries the resolved widget ``target`` (never a coordinate), a
        ``key`` carries the key and modifiers, a ``text`` marker records only that
        the human typed (never the content), and a ``scroll`` carries the region's
        ``target``, its ``direction`` / ``dx`` / ``dy`` in wheel notches and the
        resulting ``offset`` / ``at_end`` -- one entry per gesture, not per wheel
        event. ``limit`` caps the result to the newest ``limit`` events; ``None``
        returns all retained events.
        """
        endpoint = (
            "/interaction_log" if limit is None else f"/interaction_log?limit={int(limit)}"
        )
        body, _ = self._get(endpoint)
        payload = json.loads(body.decode("utf-8"))
        return payload.get("events", [])

    def runtime_log(self, limit: Optional[int] = None) -> list[dict[str, Any]]:
        """Fetch the running app's recent log output and uncaught exceptions.

        Each event is ``{"seq", "timestamp", "level", "source", "thread",
        "message", optional "logger"/"exc_type"/"traceback"}``, oldest-first.
        ``source`` is ``"logging"`` (a captured log record), ``"thread"`` (a
        background thread's uncaught exception), or ``"excepthook"`` (the main
        thread's). ``seq`` is monotonic -- compare it to the last one you saw to
        tell whether new output happened. ``limit`` caps the result to the newest
        ``limit`` events; ``None`` returns all retained events.
        """
        endpoint = "/runtime_log" if limit is None else f"/runtime_log?limit={int(limit)}"
        body, _ = self._get(endpoint)
        payload = json.loads(body.decode("utf-8"))
        return payload.get("events", [])

    def set_runtime_log_verbose(self, enabled: bool) -> bool:
        """Turn verbose runtime-log capture on/off; return the resulting state.

        Verbose disables once-per-process de-duplication in the running app, so
        every repeated failure is recorded rather than only its first occurrence
        -- use it when a flood-collapsed error is hiding the one you need.
        """
        result = self._post("/runtime_log/verbose", {"enabled": bool(enabled)})
        return bool(result.get("verbose", False))

    def runtime_log_verbose(self) -> bool:
        """Return whether verbose runtime-log capture is currently active."""
        body, _ = self._get("/runtime_log/verbose")
        payload = json.loads(body.decode("utf-8"))
        return bool(payload.get("verbose", False))

    def profile_start(self) -> dict[str, Any]:
        """Start a performance profiling session in the running app.

        Returns ``{"active": True, "was_active": bool}`` -- ``was_active``
        means a session was already running and kept its counters.
        """
        return self._post("/profile/start", {})

    def profile_stop(self) -> dict[str, Any]:
        """Stop the profiling session; return ``{"active", "report"}``.

        ``report`` is ``None`` when no session was running, otherwise the
        session summary (frame timings, paint counts by widget type, rebuild
        and binding-invalidation counts per widget).
        """
        return self._post("/profile/stop", {})

    def profile_active(self) -> bool:
        """Return whether a profiling session is currently running."""
        body, _ = self._get("/profile")
        payload = json.loads(body.decode("utf-8"))
        return bool(payload.get("active", False))

    def screenshot(
        self,
        *,
        key: Optional[str] = None,
        label: Optional[str] = None,
        rect: Optional[Sequence[float]] = None,
        padding: Optional[float] = None,
        window: Optional[int] = None,
    ) -> bytes:
        """Fetch a PNG of the running app's widget tree, re-rendered offscreen.

        ``key`` / ``label`` scope the image to that widget's painted rect plus
        ``padding`` logical pixels on each side (the bridge's default when
        ``None``); ``rect`` is a raw ``[x, y, w, h]`` region in root
        coordinates, never padded. With none of them the whole frame is
        returned. It can come back clean while the screen is visibly broken
        (GPU path, swap chain). ``window`` selects an open window by id;
        ``None`` is the main window.
        """
        params: dict[str, str] = {}
        if key is not None:
            params["key"] = key
        if label is not None:
            params["label"] = label
        if rect is not None:
            params["rect"] = ",".join(str(float(v)) for v in rect)
        if padding is not None:
            params["padding"] = str(float(padding))
        if window is not None:
            params["window"] = str(int(window))
        endpoint = "/screenshot" + ("?" + urlencode(params) if params else "")
        body, content_type = self._get(endpoint)
        if "image/png" not in content_type:
            raise RuntimeError(f"expected image/png, got {content_type!r}: {body[:200]!r}")
        return body

    def click(
        self,
        *,
        key: Optional[str] = None,
        label: Optional[str] = None,
        x: Optional[float] = None,
        y: Optional[float] = None,
        button: Optional[int] = None,
        window: Optional[int] = None,
    ) -> dict[str, Any]:
        """Click a widget by ``key`` / ``label`` (or raw ``x`` / ``y``).

        ``window`` selects an open window by id; ``None`` is the main window.
        """
        payload: dict[str, Any] = {}
        if window is not None:
            payload["window"] = int(window)
        if key is not None:
            payload["key"] = key
        if label is not None:
            payload["label"] = label
        if x is not None:
            payload["x"] = x
        if y is not None:
            payload["y"] = y
        if button is not None:
            payload["button"] = button
        return self._post("/click", payload)

    def scroll(
        self,
        *,
        key: Optional[str] = None,
        label: Optional[str] = None,
        x: Optional[float] = None,
        y: Optional[float] = None,
        dx: float = 0.0,
        dy: float = 0.0,
        modifiers: Optional[list[str]] = None,
        window: Optional[int] = None,
    ) -> dict[str, Any]:
        """Scroll a region by wheel notches, named by ``key`` / ``label`` or ``x`` / ``y``.

        The identifier must name the **scroll region itself** -- naming a row
        inside it is refused, because the wheel would carry that row out of
        reach and break the next call. Use ``x`` / ``y`` for a region that
        carries no identity.

        ``dx`` / ``dy`` are wheel notches, 20 px each by default; positive is
        toward the content's end (down / right). ``modifiers`` names the keys
        held with the wheel (e.g. ``["ctrl"]``). The result reports ``handled``
        and the region's resulting ``offset`` / ``max_extent`` / ``at_end``, so
        "it moved" is distinguishable from "it was already at the end".
        """
        payload: dict[str, Any] = {"dx": dx, "dy": dy}
        for name, value in (("key", key), ("label", label), ("x", x), ("y", y), ("window", window)):
            if value is not None:
                payload[name] = value
        if modifiers:
            payload["modifiers"] = modifiers
        return self._post("/scroll", payload)

    def scroll_into_view(
        self,
        *,
        key: Optional[str] = None,
        label: Optional[str] = None,
        align: str = "nearest",
        window: Optional[int] = None,
    ) -> dict[str, Any]:
        """Scroll a widget's region(s) until the widget is on screen and clickable."""
        payload: dict[str, Any] = {"align": align}
        for name, value in (("key", key), ("label", label), ("window", window)):
            if value is not None:
                payload[name] = value
        return self._post("/scroll_into_view", payload)

    def type_text(self, text: str, *, window: Optional[int] = None) -> dict[str, Any]:
        """Type ``text`` into the addressed window's focused widget."""
        payload: dict[str, Any] = {"text": text}
        if window is not None:
            payload["window"] = int(window)
        return self._post("/type", payload)

    def key(
        self,
        name: str,
        modifiers: Optional[list[str]] = None,
        *,
        window: Optional[int] = None,
    ) -> dict[str, Any]:
        """Press a key ``name`` with optional modifier names (e.g. ``["accel"]``).

        Editing keys (``backspace`` / ``delete`` / ``left`` / ``right`` /
        ``home`` / ``end``) edit the focused text field; ``["shift"]`` with one
        extends its selection.
        """
        payload: dict[str, Any] = {"key": name}
        if modifiers:
            payload["modifiers"] = modifiers
        if window is not None:
            payload["window"] = int(window)
        return self._post("/key", payload)

    def wait_for(
        self,
        *,
        key: Optional[str] = None,
        label: Optional[str] = None,
        text: Optional[str] = None,
        present: bool = True,
        timeout: Optional[float] = None,
        min_interval: Optional[float] = None,
        window: Optional[int] = None,
    ) -> dict[str, Any]:
        """Wait until a tree condition holds (or absent, with ``present=False``).

        Bridges the gap between an action that kicks off async work (network,
        timers, animation) and the ``describe_tree`` that should observe its
        result: the bridge polls the condition, re-settling each time, until it
        holds or ``timeout`` (seconds) elapses. Returns the bridge's structured
        result -- ``satisfied`` / ``timed_out`` / ``waited`` / ``polls`` -- and
        never raises on a plain timeout (only on transport failure).

        Args:
            min_interval: Floor on the gap between polls. The bridge sleeps for
                the cost of the previous poll, so the real gap grows when the
                tree is slow and shrinks when it is not.
        """
        payload: dict[str, Any] = {"present": present}
        for name, value in (("key", key), ("label", label), ("text", text), ("window", window)):
            if value is not None:
                payload[name] = value
        if timeout is not None:
            payload["timeout"] = timeout
        if min_interval is not None:
            payload["min_interval"] = min_interval
        # Give the socket headroom beyond the server-side poll deadline so the
        # HTTP read never fires before the bridge returns its own timeout result.
        server_deadline = timeout if timeout is not None else _WAIT_FOR_DEFAULT_TIMEOUT
        socket_timeout = self._timeout + max(0.0, server_deadline)
        return self._post("/wait_for", payload, timeout=socket_timeout)

    def snapshot(self) -> dict[str, Any]:
        """Write the running app's snapshot for :meth:`restart`; return what it holds and what it left out."""
        return self._post("/snapshot", {})

    def restart(self, *, fresh: bool = False, timeout: float = _RESTART_TIMEOUT) -> dict[str, Any]:
        """Restart the app in a new process, restoring the last snapshot unless ``fresh``.

        Returns once the new process answers, with its restore report under
        ``report``, which is ``None`` for a clean start.

        Raises:
            BridgeNotFoundError: The new process ended, or did not answer within
                ``timeout`` seconds. Its console holds the reason.
        """
        result = self._post("/restart", {"fresh": fresh})
        path = self._discovery_path or find_discovery_file()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            time.sleep(0.1)
            if path is None or not path.is_file():
                # Outside Windows the new runner keeps the pid, so a pid gone is a new process that ended.
                if sys.platform != "win32" and self._pid and not _pid_alive(self._pid):
                    raise BridgeNotFoundError(
                        "The restarted app ended before it answered; its console holds the error. "
                        "Fix it, start the app, and call restart again: the snapshot is kept."
                    )
                continue
            try:
                client = BridgeClient.discover(path.parent.parent, timeout=self._timeout)
                if client._run == self._run:
                    continue
                body, _ = client._get("/restore_report")
            except (BridgeNotFoundError, RuntimeError, OSError):
                continue
            return {**result, **json.loads(body.decode("utf-8"))}
        raise BridgeNotFoundError(f"The restarted app did not answer within {timeout:g} s.")
