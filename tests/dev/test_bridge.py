"""Tests for the dev bridge: gating, UI-thread marshalling, HTTP + discovery."""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Iterator

import pytest

from nuiitivet.dev import bridge as bridge_mod
from nuiitivet.dev import client as client_mod
from nuiitivet.dev import session as dev_session
from nuiitivet.dev.bridge import DISCOVERY_DIRNAME, DISCOVERY_FILENAME, DevBridge
from nuiitivet.dev.client import BridgeClient, BridgeNotFoundError, find_discovery_file
from nuiitivet.dev.interaction import InteractionJournal
from nuiitivet.dev.journal import ReloadJournal
from nuiitivet.dev.runtime_journal import RuntimeJournal
from nuiitivet.input.codes import MOD_CTRL, MOD_SHIFT, TEXT_MOTION_BACKSPACE, TEXT_MOTION_LEFT


class _FakeNode:
    def __init__(self, **identity: Any) -> None:
        self.children: list[_FakeNode] = []
        self.built_child = None
        self.global_layout_rect = (0, 0, 10, 10)
        for name, value in identity.items():
            setattr(self, name, value)

    def layout(self, width: int, height: int) -> None:
        pass

    def clear_needs_layout(self) -> None:
        pass


class _FakeRegion(_FakeNode):
    """Stand-in scroll region: ``scroll_metrics`` is what marks a node scrollable."""

    def scroll_metrics(self) -> dict[str, Any]:
        return {"axis": "vertical", "offset": 240.0, "max_extent": 900.0,
                "at_start": False, "at_end": False}


def _app_with_region() -> tuple[Any, _FakeRegion]:
    """A fake app whose root contains a scrollable region keyed ``feed``."""
    app = _FakeApp()
    region = _FakeRegion(key="feed")
    app.root.children.append(region)
    return (app, region)


class _FakeApp:
    """Stand-in App: exposes ``.root`` and a cheap ``_render_to_png_bytes``."""

    _PNG = b"\x89PNG\r\n\x1a\n-fake-image-bytes"

    def __init__(self) -> None:
        self.root = _FakeNode(key="submit", label="increment")
        self.width = 100
        self.height = 100
        self.title = "Counter"
        self.blank = False
        self.presses: list[tuple] = []
        self.scrolls: list[tuple] = []
        self.scroll_modifier_keys: list[int] = []
        self.texts: list[str] = []
        self.key_presses: list[tuple] = []
        self.text_motions: list[tuple] = []
        self.clips: list[Any] = []

    def _render_to_png_bytes(self, clip: Any = None) -> bytes:
        self.clips.append(clip)
        return self._PNG

    def _frame_is_blank(self) -> bool:
        return self.blank

    def _dispatch_mouse_press(self, x: int, y: int, *, button: Any = None) -> None:
        self.presses.append((x, y, button))

    def _dispatch_mouse_release(self, x: int, y: int, *, button: Any = None) -> None:
        pass

    def _dispatch_mouse_scroll(
        self, x: int, y: int, scroll_x: float, scroll_y: float, *, modifier_keys: int = 0
    ) -> Any:
        self.scrolls.append((x, y, scroll_x, scroll_y))
        self.scroll_modifier_keys.append(modifier_keys)
        return _FakeRegion(key="feed")

    def _dispatch_text(self, text: str) -> bool:
        self.texts.append(text)
        return True

    def _dispatch_key_press(self, key: str, modifiers: int) -> bool:
        self.key_presses.append((key, modifiers))
        return True

    def _dispatch_key_release(self, key: str, modifiers: int) -> bool:
        return False

    def _dispatch_text_motion(self, motion: int, select: bool = False) -> bool:
        self.text_motions.append((motion, select))
        return True

    def invalidate(self) -> None:
        pass


def _fake_app() -> Any:
    """Return a fake app typed as ``Any`` (DevBridge is annotated for ``App``)."""
    return _FakeApp()


def _port_of(bridge: DevBridge) -> int:
    port = bridge.port
    assert port is not None
    return port


@pytest.fixture
def dev_run() -> Iterator[None]:
    """Install a dev session for the duration of a test."""
    dev_session.set_dev_session(dev_session.DevSession())
    try:
        yield
    finally:
        dev_session.set_dev_session(None)


class _Pump:
    """Drives the marshaller drain on a background thread (fakes the UI loop)."""

    def __init__(self, bridge: DevBridge) -> None:
        self._drain = bridge._marshaller._drain
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        while not self._stop.is_set():
            self._drain(0.0)
            time.sleep(0.002)

    def __enter__(self) -> "_Pump":
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()
        self._thread.join(timeout=1.0)


def test_bridge_refuses_without_session(tmp_path: Path) -> None:
    bridge = DevBridge(_fake_app(), tmp_path)
    with pytest.raises(RuntimeError, match="dev session"):
        bridge.start()


def test_bridge_health_and_discovery(tmp_path: Path, dev_run: None) -> None:
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        discovery = tmp_path / DISCOVERY_DIRNAME / DISCOVERY_FILENAME
        assert discovery.is_file()

        client = BridgeClient(_port_of(bridge))
        # /health does not touch the UI thread, so no pump is needed.
        body, _ = client._get("/health")
        assert b"ok" in body
    finally:
        bridge.shutdown()
    assert not (tmp_path / DISCOVERY_DIRNAME / DISCOVERY_FILENAME).exists()


def test_bridge_takes_no_host(tmp_path: Path) -> None:
    """The bridge drives the app, so no caller can open it to the network."""
    with pytest.raises(TypeError, match="host"):
        DevBridge(_fake_app(), tmp_path, host="0.0.0.0")  # type: ignore[call-arg]


def test_bridge_listens_on_loopback_and_publishes_only_its_port(tmp_path: Path, dev_run: None) -> None:
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        assert bridge._server is not None
        assert bridge._server.server_address[0] == "127.0.0.1"
        info = json.loads((tmp_path / DISCOVERY_DIRNAME / DISCOVERY_FILENAME).read_text(encoding="utf-8"))
        assert "host" not in info
    finally:
        bridge.shutdown()


def test_discover_calls_loopback_whatever_host_the_file_names(tmp_path: Path, dev_run: None) -> None:
    """A discovery file that names another host never sends a call off the machine."""
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        path = tmp_path / DISCOVERY_DIRNAME / DISCOVERY_FILENAME
        info = json.loads(path.read_text(encoding="utf-8"))
        # TEST-NET-1 (RFC 5737): reserved for documentation, routed nowhere.
        info["host"] = "192.0.2.1"
        path.write_text(json.dumps(info), encoding="utf-8")
        body, _ = BridgeClient.discover(tmp_path, timeout=2.0)._get("/health")
        assert b"ok" in body
    finally:
        bridge.shutdown()


def test_client_opener_speaks_no_https() -> None:
    """The opener has no HTTPS handler, so it never builds a TLS context."""
    from urllib.error import URLError

    with pytest.raises(URLError, match="unknown url type: https"):
        client_mod._build_opener().open("https://127.0.0.1:1/health", timeout=0.2)


def test_client_ignores_an_environment_proxy(
    tmp_path: Path, dev_run: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A proxy from the environment never sits between the CLI and a loopback bridge."""
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:1")
    monkeypatch.delenv("no_proxy", raising=False)
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        body, _ = BridgeClient(_port_of(bridge))._get("/health")
        assert b"ok" in body
    finally:
        bridge.shutdown()


def test_client_reaches_the_bridge_with_an_unwritable_sslkeylogfile(
    tmp_path: Path, dev_run: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unwritable SSLKEYLOGFILE must not stop a call that never uses TLS.

    Python 3.13+ builds an SSL context inside ``HTTPSHandler.__init__``, so the
    module-level ``urlopen`` fails before the socket. The client's own opener
    reaches the bridge, and a closed port still reports the bridge as gone.
    """
    monkeypatch.setenv("SSLKEYLOGFILE", str(tmp_path / "missing" / "keys.log"))
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        client = BridgeClient(_port_of(bridge))
        body, _ = client._get("/health")
        assert b"ok" in body
    finally:
        bridge.shutdown()

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        closed_port = probe.getsockname()[1]
    with pytest.raises(BridgeNotFoundError):
        BridgeClient(closed_port)._get("/health")


def test_bridge_describe_tree_and_screenshot(tmp_path: Path, dev_run: None) -> None:
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            tree = client.describe_tree()
            assert tree["type"] == "_FakeNode"
            assert tree["label"] == "increment"

            png = client.screenshot()
            assert png == _FakeApp._PNG
    finally:
        bridge.shutdown()


class _LayoutCountingNode(_FakeNode):
    def __init__(self, **identity: Any) -> None:
        super().__init__(**identity)
        self.layouts = 0

    def layout(self, width: int, height: int) -> None:
        self.layouts += 1


@pytest.mark.parametrize("read", ["describe_tree", "describe_state", "see_comments"])
def test_bridge_reads_settle_the_window_first(tmp_path: Path, dev_run: None, read: str) -> None:
    app: Any = _FakeApp()
    app.root = _LayoutCountingNode(key="submit")
    bridge = DevBridge(app, tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            getattr(BridgeClient(_port_of(bridge)), read)()
    finally:
        bridge.shutdown()

    assert app.root.layouts > 0


def test_bridge_screenshot_scoped_to_a_target(tmp_path: Path, dev_run: None) -> None:
    app: Any = _FakeApp()
    bridge = DevBridge(app, tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            assert client.screenshot(key="submit", padding=4) == _FakeApp._PNG
            assert client.screenshot(rect=[5, 5, 20, 20]) == _FakeApp._PNG
            assert client.screenshot() == _FakeApp._PNG
    finally:
        bridge.shutdown()
    # The root sits at (0, 0, 10, 10) in a 100x100 window: padding is clamped
    # at the origin; a raw rect passes through; no scope means the whole frame.
    assert app.clips == [(0.0, 0.0, 14.0, 14.0), (5.0, 5.0, 20.0, 20.0), None]


def test_bridge_screenshot_rejects_bad_scope(tmp_path: Path, dev_run: None) -> None:
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            with pytest.raises(RuntimeError, match="no widget matched"):
                client.screenshot(key="nope")
            with pytest.raises(RuntimeError, match="rect must be"):
                client._get("/screenshot?rect=1,2,3")
    finally:
        bridge.shutdown()


def test_bridge_describe_state(tmp_path: Path, dev_run: None) -> None:
    from nuiitivet.observable.value import State

    app: Any = _FakeApp()
    app.root._obs_count = State(7)
    bridge = DevBridge(app, tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            state = client.describe_state()
            assert state["type"] == "_FakeNode"
            assert state["state"] == {"count": 7}
    finally:
        bridge.shutdown()


def test_bridge_describe_state_include_animations(tmp_path: Path, dev_run: None) -> None:
    from nuiitivet.animation.animatable import Animatable
    from nuiitivet.observable.value import State

    app: Any = _FakeApp()
    app.root._obs_count = State(7)
    app.root._fade_anim = Animatable(0.5)
    bridge = DevBridge(app, tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            # The default filters the animation channel out...
            assert client.describe_state()["state"] == {"count": 7}
            # ...and the query argument carries the opt-in through the endpoint.
            state = client.describe_state(include_animations=True)
            assert state["state"] == {
                "count": 7,
                "fade_anim": {"value": 0.5, "kind": "computed"},
            }
    finally:
        bridge.shutdown()


def test_bridge_status_aggregates_signals(tmp_path: Path, dev_run: None) -> None:
    journal = ReloadJournal()
    journal.record_success(["pkg.a"])
    journal.record_error("Traceback...\nValueError: boom")
    runtime = RuntimeJournal()
    runtime.record(level="WARNING", source="logging", thread="t", message="noise")
    runtime.record(level="ERROR", source="thread", thread="w", message="RuntimeError: x")
    runtime.record(level="CRITICAL", source="excepthook", thread="MainThread", message="dead")

    app: Any = _FakeApp()
    app.blank = True
    bridge = DevBridge(app, tmp_path, journal=journal, runtime_journal=runtime)
    bridge.start()
    try:
        with _Pump(bridge):  # title + blank probe hop the UI thread
            client = BridgeClient(_port_of(bridge))
            status = client.status()
            assert status["running"] is True
            assert status["title"] == "Counter"
            assert status["blank"] is True
            # Newest reload only, as {seq, outcome}; the failed save is latest.
            assert status["last_reload"] == {"seq": 2, "outcome": "error"}
            # ERROR + CRITICAL count; the WARNING is excluded as noise.
            assert status["error_count"] == 2
    finally:
        bridge.shutdown()


def test_bridge_status_defaults_without_journals(tmp_path: Path, dev_run: None) -> None:
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            status = client.status()
            assert status["running"] is True
            assert status["last_reload"] is None
            assert status["error_count"] == 0
            assert status["blank"] is False
    finally:
        bridge.shutdown()


def test_bridge_reload_log_serves_journal(tmp_path: Path, dev_run: None) -> None:
    journal = ReloadJournal()
    journal.record_success(["pkg.a", "pkg.b"], changed=["pkg.a"])
    journal.record_error("Traceback...\nValueError: boom")

    bridge = DevBridge(_fake_app(), tmp_path, journal=journal)
    bridge.start()
    try:
        # /reload_log does not touch the UI thread, so no pump is needed.
        client = BridgeClient(_port_of(bridge))
        events = client.reload_log()
        assert [e["outcome"] for e in events] == ["success", "error"]
        assert events[0]["modules"] == ["pkg.a", "pkg.b"]
        assert events[0]["changed"] == ["pkg.a"]
        assert "ValueError: boom" in events[1]["error"]
        assert events[0]["seq"] < events[1]["seq"]
    finally:
        bridge.shutdown()


def test_bridge_reload_log_respects_limit(tmp_path: Path, dev_run: None) -> None:
    journal = ReloadJournal()
    for i in range(4):
        journal.record_success([f"m{i}"])

    bridge = DevBridge(_fake_app(), tmp_path, journal=journal)
    bridge.start()
    try:
        client = BridgeClient(_port_of(bridge))
        events = client.reload_log(limit=2)
        assert [e["seq"] for e in events] == [3, 4]
    finally:
        bridge.shutdown()


def test_bridge_reload_log_empty_without_journal(tmp_path: Path, dev_run: None) -> None:
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        client = BridgeClient(_port_of(bridge))
        assert client.reload_log() == []
    finally:
        bridge.shutdown()


def test_bridge_interaction_log_serves_journal(tmp_path: Path, dev_run: None) -> None:
    interaction = InteractionJournal()
    interaction.record_click({"type": "Button", "label": "increment"})
    interaction.record_key("s", ("ctrl",))
    interaction.record_text()

    bridge = DevBridge(_fake_app(), tmp_path, interaction_journal=interaction)
    bridge.start()
    try:
        # /interaction_log does not touch the UI thread, so no pump is needed.
        client = BridgeClient(_port_of(bridge))
        events = client.interaction_log()
        assert [e["kind"] for e in events] == ["click", "key", "text"]
        assert events[0]["target"] == {"type": "Button", "label": "increment"}
        assert events[1]["key"] == "s" and events[1]["modifiers"] == ["ctrl"]
        assert "target" not in events[2] and "key" not in events[2]
        assert events[0]["seq"] < events[2]["seq"]
    finally:
        bridge.shutdown()


def test_bridge_interaction_log_respects_limit(tmp_path: Path, dev_run: None) -> None:
    interaction = InteractionJournal()
    for _ in range(4):
        interaction.record_text()

    bridge = DevBridge(_fake_app(), tmp_path, interaction_journal=interaction)
    bridge.start()
    try:
        client = BridgeClient(_port_of(bridge))
        events = client.interaction_log(limit=2)
        assert [e["seq"] for e in events] == [3, 4]
    finally:
        bridge.shutdown()


def test_bridge_interaction_log_empty_without_journal(tmp_path: Path, dev_run: None) -> None:
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        client = BridgeClient(_port_of(bridge))
        assert client.interaction_log() == []
    finally:
        bridge.shutdown()


class _FakeCapture:
    """Stand-in for RuntimeLogCapture: records verbose toggles without globals."""

    def __init__(self, verbose: bool = False) -> None:
        self._verbose = verbose

    def set_verbose(self, enabled: bool) -> bool:
        self._verbose = bool(enabled)
        return self._verbose

    def is_verbose(self) -> bool:
        return self._verbose


def test_bridge_runtime_log_serves_journal(tmp_path: Path, dev_run: None) -> None:
    runtime = RuntimeJournal()
    runtime.record(level="WARNING", source="logging", thread="MainThread", message="heads up")
    runtime.record(
        level="ERROR",
        source="thread",
        thread="worker",
        message="RuntimeError: boom",
        exc_type="RuntimeError",
        traceback="Traceback...\nRuntimeError: boom",
    )

    bridge = DevBridge(_fake_app(), tmp_path, runtime_journal=runtime)
    bridge.start()
    try:
        # /runtime_log does not touch the UI thread, so no pump is needed.
        client = BridgeClient(_port_of(bridge))
        events = client.runtime_log()
        assert [e["source"] for e in events] == ["logging", "thread"]
        assert events[0]["message"] == "heads up"
        assert events[1]["exc_type"] == "RuntimeError"
        assert "RuntimeError: boom" in events[1]["traceback"]
        assert events[0]["seq"] < events[1]["seq"]
    finally:
        bridge.shutdown()


def test_bridge_runtime_log_respects_limit(tmp_path: Path, dev_run: None) -> None:
    runtime = RuntimeJournal()
    for i in range(4):
        runtime.record(level="WARNING", source="logging", thread="t", message=f"m{i}")

    bridge = DevBridge(_fake_app(), tmp_path, runtime_journal=runtime)
    bridge.start()
    try:
        client = BridgeClient(_port_of(bridge))
        events = client.runtime_log(limit=2)
        assert [e["seq"] for e in events] == [3, 4]
    finally:
        bridge.shutdown()


def test_bridge_runtime_log_empty_without_journal(tmp_path: Path, dev_run: None) -> None:
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        client = BridgeClient(_port_of(bridge))
        assert client.runtime_log() == []
    finally:
        bridge.shutdown()


def test_bridge_runtime_log_verbose_roundtrips(tmp_path: Path, dev_run: None) -> None:
    capture: Any = _FakeCapture()
    bridge = DevBridge(_fake_app(), tmp_path, runtime_capture=capture)
    bridge.start()
    try:
        client = BridgeClient(_port_of(bridge))
        assert client.runtime_log_verbose() is False
        assert client.set_runtime_log_verbose(True) is True
        assert client.runtime_log_verbose() is True
        assert client.set_runtime_log_verbose(False) is False
    finally:
        bridge.shutdown()


def test_bridge_runtime_log_verbose_without_capture_is_404(
    tmp_path: Path, dev_run: None
) -> None:
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        client = BridgeClient(_port_of(bridge))
        # No capture wired: reading state is a benign False...
        assert client.runtime_log_verbose() is False
        # ...but attempting to set it is refused rather than silently ignored.
        with pytest.raises(RuntimeError, match="not enabled"):
            client.set_runtime_log_verbose(True)
    finally:
        bridge.shutdown()


def test_bridge_profile_start_stop_roundtrip(tmp_path: Path, dev_run: None) -> None:
    from nuiitivet.dev import profiling

    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            assert client.profile_active() is False
            assert client.profile_start() == {"active": True, "was_active": False}
            assert client.profile_active() is True
            assert client.profile_start() == {"active": True, "was_active": True}
            result = client.profile_stop()
            assert result["active"] is False
            report = result["report"]
            assert set(report) == {"duration_s", "frames", "paints", "rebuilds", "bindings"}
            assert client.profile_active() is False
    finally:
        profiling.stop()
        bridge.shutdown()


def test_bridge_profile_stop_without_session_reports_none(tmp_path: Path, dev_run: None) -> None:
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            assert client.profile_stop() == {"active": False, "report": None}
    finally:
        bridge.shutdown()


def test_bridge_click_by_key(tmp_path: Path, dev_run: None) -> None:
    app: Any = _FakeApp()
    bridge = DevBridge(app, tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            result = client.click(key="submit")
            # Center of the root's (0, 0, 10, 10) rect is (5, 5).
            assert result["x"] == 5 and result["y"] == 5
            assert result["clicked"]["key"] == "submit"
            assert app.presses == [(5, 5, None)]
    finally:
        bridge.shutdown()


def test_bridge_scroll_by_key(tmp_path: Path, dev_run: None) -> None:
    app, _region = _app_with_region()
    bridge = DevBridge(app, tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            result = client.scroll(key="feed", dy=5.0)
            assert app.scrolls == [(5, 5, 0.0, 5.0)]
            assert result["handled"] is True
            # The metrics the handling widget reported ride back out.
            assert result["offset"] == 240.0
            assert result["at_end"] is False
    finally:
        bridge.shutdown()


def test_bridge_scroll_carries_the_held_modifiers(tmp_path: Path, dev_run: None) -> None:
    app, _region = _app_with_region()
    bridge = DevBridge(app, tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))

            result = client.scroll(key="feed", dy=1.0, modifiers=["ctrl", "shift"])
            assert result["modifiers"] == MOD_CTRL | MOD_SHIFT

            # A plain wheel holds nothing.
            assert client.scroll(key="feed", dy=1.0)["modifiers"] == 0
            assert app.scroll_modifier_keys == [MOD_CTRL | MOD_SHIFT, 0]
    finally:
        bridge.shutdown()


def test_bridge_scroll_with_an_unknown_modifier_is_400(tmp_path: Path, dev_run: None) -> None:
    app, _region = _app_with_region()
    bridge = DevBridge(app, tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            with pytest.raises(RuntimeError, match="unknown modifier"):
                client.scroll(key="feed", dy=1.0, modifiers=["hyper"])
            assert app.scrolls == []
    finally:
        bridge.shutdown()


def test_bridge_scroll_without_a_delta_is_400(tmp_path: Path, dev_run: None) -> None:
    app, _region = _app_with_region()
    bridge = DevBridge(app, tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            with pytest.raises(RuntimeError, match="non-zero"):
                client.scroll(key="feed")
            assert app.scrolls == []
    finally:
        bridge.shutdown()


def test_bridge_scroll_on_a_non_region_is_400(tmp_path: Path, dev_run: None) -> None:
    """A widget that cannot scroll is refused before any event is synthesized."""
    app, _region = _app_with_region()
    bridge = DevBridge(app, tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            with pytest.raises(RuntimeError, match="not a scrollable region"):
                client.scroll(key="submit", dy=5.0)
            assert app.scrolls == []
    finally:
        bridge.shutdown()


def test_bridge_scroll_into_view_without_a_region_is_400(tmp_path: Path, dev_run: None) -> None:
    """The endpoint is reachable, and reports "nothing to scroll" rather than success."""
    app: Any = _FakeApp()
    bridge = DevBridge(app, tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            with pytest.raises(RuntimeError, match="not inside a scrollable region"):
                client.scroll_into_view(key="submit")
    finally:
        bridge.shutdown()


def test_bridge_type_and_key(tmp_path: Path, dev_run: None) -> None:
    app: Any = _FakeApp()
    bridge = DevBridge(app, tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            assert client.type_text("hi")["typed"] == "hi"
            assert app.texts == ["hi"]

            result = client.key("enter", modifiers=["accel"])
            assert result["handled"] is True
            assert app.key_presses and app.key_presses[0][0] == "enter"
            assert app.key_presses[0][1] != 0  # a modifier mask was applied
    finally:
        bridge.shutdown()


def test_bridge_key_carries_the_text_motion_of_an_editing_key(tmp_path: Path, dev_run: None) -> None:
    app: Any = _FakeApp()
    bridge = DevBridge(app, tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))

            client.key("backspace")
            assert app.text_motions == [(TEXT_MOTION_BACKSPACE, False)]

            client.key("left", modifiers=["shift"])
            assert app.text_motions[-1] == (TEXT_MOTION_LEFT, True)

            client.key("enter")
            assert len(app.text_motions) == 2  # no motion for a non-editing key
    finally:
        bridge.shutdown()


def test_bridge_click_missing_target_is_404(tmp_path: Path, dev_run: None) -> None:
    app: Any = _FakeApp()
    bridge = DevBridge(app, tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            with pytest.raises(RuntimeError, match="no widget matched"):
                client.click(key="does-not-exist")
    finally:
        bridge.shutdown()


def test_bridge_wait_for_satisfied_immediately(tmp_path: Path, dev_run: None) -> None:
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            result = client.wait_for(label="increment", timeout=1.0)
            assert result["satisfied"] is True
            assert result["timed_out"] is False
            assert result["condition"] == {"present": True, "label": "increment"}
    finally:
        bridge.shutdown()


def test_bridge_wait_for_times_out(tmp_path: Path, dev_run: None) -> None:
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            result = client.wait_for(label="never", timeout=0.15, min_interval=0.02)
            assert result["satisfied"] is False
            assert result["timed_out"] is True
            assert result["polls"] >= 1
    finally:
        bridge.shutdown()


def test_bridge_wait_for_becomes_present(tmp_path: Path, dev_run: None, monkeypatch: pytest.MonkeyPatch) -> None:
    app: Any = _FakeApp()
    bridge = DevBridge(app, tmp_path)
    bridge.start()
    first_poll_done = threading.Event()
    check = bridge_mod.check_condition

    def checked(*args: Any, **kwargs: Any) -> Any:
        try:
            return check(*args, **kwargs)
        finally:
            first_poll_done.set()

    monkeypatch.setattr(bridge_mod, "check_condition", checked)

    def add_later() -> None:
        # After the first poll, however long the request took to reach it.
        assert first_poll_done.wait(5.0)
        app.root.children.append(_FakeNode(label="Loaded"))

    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            worker = threading.Thread(target=add_later)
            worker.start()
            result = client.wait_for(label="Loaded", timeout=2.0, min_interval=0.02)
            worker.join()
            assert result["satisfied"] is True
            assert result["polls"] >= 2  # it did not pass on the first poll
    finally:
        bridge.shutdown()


def test_bridge_wait_for_absent(tmp_path: Path, dev_run: None) -> None:
    app: Any = _FakeApp()
    app.root.children.append(_FakeNode(key="spinner"))
    bridge = DevBridge(app, tmp_path)
    bridge.start()

    def clear_later() -> None:
        time.sleep(0.1)
        app.root.children.clear()

    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            worker = threading.Thread(target=clear_later)
            worker.start()
            result = client.wait_for(key="spinner", present=False, timeout=2.0, min_interval=0.02)
            worker.join()
            assert result["satisfied"] is True
            assert result["condition"] == {"present": False, "key": "spinner"}
    finally:
        bridge.shutdown()


class _BridgeTime:
    """The bridge's clock, moved by the test: a sleep takes what it was asked, a poll what it costs.

    On the wall clock a busy machine stretches both, and the count of polls
    under test changes with it.
    """

    def __init__(self) -> None:
        self.now = 0.0

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def bridge_time(monkeypatch: pytest.MonkeyPatch) -> _BridgeTime:
    clock = _BridgeTime()
    monkeypatch.setattr(bridge_mod, "time", clock)
    return clock


class _CostedMarshaller:
    """Stand-in marshaller whose every poll costs a fixed amount of the bridge's time.

    ``job`` goes unrun: ``_run_wait_for`` only reads its truthiness, so what it
    would have computed does not affect the cadence under test.
    """

    def __init__(self, clock: _BridgeTime, poll_cost: float, *, satisfied_after: int = -1) -> None:
        self._clock = clock
        self._poll_cost = poll_cost
        self._satisfied_after = satisfied_after
        self.calls = 0

    def call_on_ui_thread(self, job: Any) -> bool:
        self.calls += 1
        self._clock.sleep(self._poll_cost)
        return self._satisfied_after >= 0 and self.calls >= self._satisfied_after


def test_wait_for_expensive_poll_keeps_several_attempts(bridge_time: _BridgeTime) -> None:
    # Uncapped, sleeping each 0.1 s poll's full cost fits three attempts in 0.45 s. The cap fits a fourth.
    marshaller: Any = _CostedMarshaller(bridge_time, 0.1)
    result = bridge_mod._run_wait_for(marshaller, {"key": "nope", "timeout": 0.45})

    assert result["timed_out"] is True
    assert result["polls"] == 4


def test_wait_for_expensive_poll_notices_a_late_condition(bridge_time: _BridgeTime) -> None:
    marshaller: Any = _CostedMarshaller(bridge_time, 0.1, satisfied_after=3)
    result = bridge_mod._run_wait_for(marshaller, {"key": "late", "timeout": 0.4})

    assert result["satisfied"] is True
    assert result["polls"] == 3


def test_wait_for_cheap_poll_gets_many_attempts(bridge_time: _BridgeTime) -> None:
    # A poll that took no time at all would never reach the deadline on this clock.
    marshaller: Any = _CostedMarshaller(bridge_time, 0.001)
    result = bridge_mod._run_wait_for(marshaller, {"key": "nope", "timeout": 0.1})

    assert result["timed_out"] is True
    assert result["polls"] > 5


def test_wait_for_min_interval_floors_the_gap(bridge_time: _BridgeTime) -> None:
    # ``timeout`` is generous so the cap (2.0 / 4) stays above the floor;
    # shrink it and the cap wins and the floor is never exercised.
    marshaller: Any = _CostedMarshaller(bridge_time, 0.0, satisfied_after=2)
    result = bridge_mod._run_wait_for(
        marshaller, {"key": "late", "timeout": 2.0, "min_interval": 0.2}
    )

    assert result["polls"] == 2
    assert result["waited"] >= 0.2


def test_bridge_wait_for_empty_condition_is_400(tmp_path: Path, dev_run: None) -> None:
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        client = BridgeClient(_port_of(bridge))
        # No key/label/text: the bridge rejects it before touching the UI thread.
        with pytest.raises(RuntimeError, match="one of"):
            client.wait_for()
    finally:
        bridge.shutdown()


def test_bridge_request_timeout_without_pump(
    tmp_path: Path, dev_run: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # No pump: the UI-thread job never runs, so the server answers 504.
    monkeypatch.setattr(bridge_mod, "_UI_CALL_TIMEOUT", 0.2)
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge._marshaller._drain_interval = 0.0
    bridge.start()
    try:
        # The client waits far longer than the server, so the error is the server's.
        client = BridgeClient(_port_of(bridge), timeout=3.0)
        body, _ = client._get("/health")  # sanity: server is up
        assert b"ok" in body
        with pytest.raises(RuntimeError, match="UI thread did not service the request in time") as excinfo:
            client.describe_tree()
        assert getattr(excinfo.value.__cause__, "code", None) == 504
    finally:
        bridge.shutdown()


def test_a_ui_job_that_timed_out_never_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bridge_mod, "_UI_CALL_TIMEOUT", 0.05)
    marshaller = bridge_mod._UIThreadMarshaller(_fake_app())
    ran: list[str] = []

    with pytest.raises(TimeoutError):
        marshaller.call_on_ui_thread(lambda app: ran.append("click"))
    marshaller._drain(0.0)

    assert ran == []


def test_a_ui_job_started_before_the_timeout_is_waited_for(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bridge_mod, "_UI_CALL_TIMEOUT", 0.05)
    marshaller = bridge_mod._UIThreadMarshaller(_fake_app())

    def _slow(app: Any) -> str:
        time.sleep(0.2)
        return "done"

    def _pump_once() -> None:
        while marshaller._queue.empty():
            time.sleep(0.001)
        marshaller._drain(0.0)

    pump = threading.Thread(target=_pump_once, daemon=True)
    pump.start()
    try:
        assert marshaller.call_on_ui_thread(_slow) == "done"
    finally:
        pump.join(timeout=1.0)


def test_shutdown_does_not_wait_out_a_long_poll(tmp_path: Path, dev_run: None) -> None:
    """A server polling at the library default holds every shutdown for half a second."""
    waits = []
    for _ in range(5):
        bridge = DevBridge(_fake_app(), tmp_path)
        bridge.start()
        # A shutdown returns at once when it finds the server between two waits.
        # An answered request and a pause put the server back inside one.
        BridgeClient(_port_of(bridge))._get("/health")
        time.sleep(0.05)
        started = time.perf_counter()
        bridge.shutdown()
        waits.append(time.perf_counter() - started)

    # The least of five: a busy machine stretches one wait, not all of them.
    assert min(waits) < 0.25


def test_find_discovery_file_searches_parents(tmp_path: Path) -> None:
    root = tmp_path
    (root / DISCOVERY_DIRNAME).mkdir()
    disco = root / DISCOVERY_DIRNAME / DISCOVERY_FILENAME
    disco.write_text('{"port": 1234}', encoding="utf-8")

    nested = root / "a" / "b"
    nested.mkdir(parents=True)
    assert find_discovery_file(nested) == disco


def test_discover_raises_when_missing(tmp_path: Path) -> None:
    with pytest.raises(BridgeNotFoundError):
        BridgeClient.discover(tmp_path / "empty")


def _write_discovery(directory: Path, *, port: int, pid: int) -> Path:
    disco_dir = directory / DISCOVERY_DIRNAME
    disco_dir.mkdir(parents=True, exist_ok=True)
    path = disco_dir / DISCOVERY_FILENAME
    path.write_text(json.dumps({"port": port, "pid": pid}), encoding="utf-8")
    return path


def _dead_pid() -> int:
    """Spawn a trivial process, wait for it, and return its now-dead pid."""
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    return proc.pid


def test_discover_removes_stale_file_for_dead_pid(tmp_path: Path) -> None:
    path = _write_discovery(tmp_path, port=59999, pid=_dead_pid())
    with pytest.raises(BridgeNotFoundError, match="no longer running"):
        BridgeClient.discover(tmp_path)
    # The stale file is cleaned up so the next discovery is a clean "not found".
    assert not path.exists()


def test_get_cleans_up_on_connection_refused(tmp_path: Path) -> None:
    # Port 1 is not listening: the connection is refused.
    path = _write_discovery(tmp_path, port=1, pid=0)
    client = BridgeClient(1, timeout=2.0, discovery_path=path)
    with pytest.raises(BridgeNotFoundError):
        client.describe_tree()
    assert not path.exists()


# --- comments --------------------------------------------------------


def test_bridge_serves_the_human_s_designation(tmp_path: Path, dev_run: None) -> None:
    """The human -> agent direction: what they pointed at, pulled on demand."""
    from nuiitivet.dev.comments import Comments

    app = _fake_app()
    comments = Comments()
    comments.add(app.root)
    bridge = DevBridge(app, tmp_path, comments=comments)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            payload = client.see_comments()

            assert payload["regions"] == []
            (node,) = payload["nodes"]
            assert node["index"] == 1
            assert node["key"] == "submit"
            assert node["path"] == ["_FakeNode"]
    finally:
        bridge.shutdown()


def test_bridge_without_a_selection_serves_an_empty_designation(
    tmp_path: Path, dev_run: None
) -> None:
    """A bridge built without one (as tests do) reads as nothing marked."""
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))

            assert client.see_comments()["nodes"] == []
    finally:
        bridge.shutdown()


def test_status_carries_the_selection_roll_up(tmp_path: Path, dev_run: None) -> None:
    """The discoverability hook: status is the cheapest tool and the first called."""
    from nuiitivet.dev.comments import Comments

    app = _fake_app()
    comments = Comments()
    comments.enter()
    comments.add(app.root)
    bridge = DevBridge(app, tmp_path, comments=comments)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))

            summary = client.status()["comments"]
            assert summary["sent"] == 0
            assert summary["nodes"] == 1
            assert summary["regions"] == 0
            assert summary["seq"] > 0
    finally:
        bridge.shutdown()


def test_status_selection_is_null_without_one(tmp_path: Path, dev_run: None) -> None:
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))

            assert client.status()["comments"] is None
    finally:
        bridge.shutdown()


# --- window addressing -------------------------------------------------


class _FakeWindow:
    def __init__(self, wid: int, title: str, main: bool = False) -> None:
        self.id = wid
        self.title = title
        self.is_main = main
        self._os_active = False
        self.root = _FakeNode(key=f"root-{wid}")


class _FakeMultiWindowApp:
    """Stand-in App: exposes ``_main_window`` / ``windows`` for addressing."""

    def __init__(self) -> None:
        self._main = _FakeWindow(1, "Main", main=True)
        self._palette = _FakeWindow(2, "Palette")
        self.windows = (self._main, self._palette)
        self._main_window = self._main


def test_resolve_window_defaults_to_main() -> None:
    from nuiitivet.dev.bridge import _resolve_window

    app = _FakeMultiWindowApp()
    assert _resolve_window(app, None) is app._main_window
    assert _resolve_window(app, "main") is app._main_window
    assert _resolve_window(app, "2") is app._palette
    assert _resolve_window(app, 2) is app._palette


def test_resolve_window_rejects_unknown_and_invalid_ids() -> None:
    from nuiitivet._interaction.action import TargetNotFoundError
    from nuiitivet.dev.bridge import _resolve_window

    app = _FakeMultiWindowApp()
    with pytest.raises(TargetNotFoundError):
        _resolve_window(app, 99)
    with pytest.raises(ValueError):
        _resolve_window(app, "palette")


def test_resolve_window_treats_a_bare_host_as_the_window() -> None:
    from nuiitivet.dev.bridge import _resolve_window

    host = _FakeApp()
    assert _resolve_window(host, None) is host


def test_status_skips_a_closed_main_window() -> None:
    from unittest.mock import Mock

    app: Any = _FakeMultiWindowApp()
    app.windows = (app._palette,)
    app._main._frame_is_blank = Mock(return_value=True)

    title, blank, windows = bridge_mod._probe_app(app)

    assert title is None
    assert blank is False
    app._main._frame_is_blank.assert_not_called()
    assert windows == [{"id": 2, "title": "Palette", "main": False, "focused": False}]


def test_closed_main_window_requires_an_open_window_id(tmp_path: Path, dev_run: None) -> None:
    app: Any = _FakeMultiWindowApp()
    app.windows = (app._palette,)
    bridge = DevBridge(app, tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            with pytest.raises(RuntimeError, match="main window is closed.*open window ids: 2"):
                client.describe_tree()
            with pytest.raises(RuntimeError, match="main window is closed.*open window ids: 2"):
                client.click(label="Save")
            assert client.describe_tree(window=2)["key"] == "root-2"
    finally:
        bridge.shutdown()


def test_comments_survive_the_main_window_closing(
    tmp_path: Path, dev_run: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from nuiitivet.dev.comments import Comments

    app: Any = _FakeMultiWindowApp()
    settled: list[Any] = []
    monkeypatch.setattr(bridge_mod, "settle", settled.append)
    comments = Comments()
    comments.add_region((0, 0, 5, 5), window=app._main)
    comments.add(app._main.root, window=app._main)
    comments.write(2, "keep this")
    app.windows = (app._palette,)
    comments.add_region((0, 0, 5, 5), window=app._palette)
    comments.write(3, "move this")
    comments.add_region((0, 0, 5, 5))
    comments.add(app._palette.root, window=app._palette)
    temporary = _FakeWindow(3, "Temporary")
    comments.add_region((0, 0, 5, 5), window=temporary)
    del temporary
    comments.send()
    bridge = DevBridge(app, tmp_path, comments=comments)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            payload = client.see_comments()
            summary = client.status()["comments"]
            assert payload["sent"] == summary["sent"] > 0
            assert summary["nodes"] == 1 and summary["regions"] == len(payload["regions"])
            assert [node["key"] for node in payload["nodes"]] == ["root-2"]
            closed, gone, palette, unowned, expired = payload["regions"]
            assert gone["was"]["key"] == "root-1" and "container" not in gone
            assert gone["thread"] == [{"by": "human", "text": "keep this"}]
            assert palette["thread"] == [{"by": "human", "text": "move this"}]
            assert palette["window"] == 2 and palette["container"]["key"] == "root-2"
            assert closed["window"] == 1 and "container" not in closed
            assert "container" not in unowned and "container" not in expired
            body, _ = client._get("/see_comments?window=2")
            _, _, _, unowned, expired = json.loads(body)["regions"]
            assert unowned["container"]["key"] == "root-2" and "container" not in expired
            with pytest.raises(RuntimeError, match="no open window with id 99"):
                client._get("/see_comments?window=99")
            app.windows = ()
            no_windows = client.see_comments()
            assert no_windows["sent"] == payload["sent"] and no_windows["nodes"] == []
            assert client.status()["comments"]["regions"] == len(no_windows["regions"])
            assert settled == [app._palette, app._palette]
    finally:
        bridge.shutdown()


def test_list_windows_reports_identity_and_flags() -> None:
    from nuiitivet.dev.bridge import _list_windows

    app = _FakeMultiWindowApp()
    assert _list_windows(app) == [
        {"id": 1, "title": "Main", "main": True, "focused": False},
        {"id": 2, "title": "Palette", "main": False, "focused": False},
    ]
    assert _list_windows(_FakeApp()) is None


def test_get_carries_the_bridge_reason_for_an_unknown_window(
    tmp_path: Path, dev_run: None
) -> None:
    """A GET's 404 body names the window, so the CLI can print something useful."""
    app: Any = _FakeMultiWindowApp()
    bridge = DevBridge(app, tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            with pytest.raises(RuntimeError, match="no open window with id 99"):
                client.describe_tree(window=99)
    finally:
        bridge.shutdown()


def test_bridge_serves_the_instruction_and_counts_it_on_status(tmp_path: Path, dev_run: None) -> None:
    """The human's words ride with the mark."""
    from nuiitivet.dev.comments import Comments

    app = _fake_app()
    comments = Comments()
    comments.add(app.root)
    comments.write(1, "make this wider")
    bridge = DevBridge(app, tmp_path, comments=comments)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))

            assert client.status()["comments"]["instructions"] == 1
            (node,) = client.see_comments()["nodes"]

            assert node["thread"] == [{"by": "human", "text": "make this wider"}]
    finally:
        bridge.shutdown()


def test_bridge_wait_comments_returns_on_a_send_and_times_out_otherwise(tmp_path: Path, dev_run: None) -> None:
    """The agent's wait for the human's hand-over, on the worker thread, released by the send on the UI thread."""
    from nuiitivet.dev.comments import Comments

    app = _fake_app()
    comments = Comments()
    comments.add(app.root)
    bridge = DevBridge(app, tmp_path, comments=comments)
    bridge.start()

    def send_later() -> None:
        time.sleep(0.1)
        comments.send()

    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            result = client.wait_comments(timeout=0.1)
            assert result["satisfied"] is False and result["timed_out"] is True
            assert result["sent"] == 0

            worker = threading.Thread(target=send_later)
            worker.start()
            result = client.wait_comments(since=0, timeout=2.0)
            worker.join()
            assert result["satisfied"] is True and result["sent"] > 0
            sent = result["sent"]

            assert client.wait_comments(since=0, timeout=0.0)["satisfied"] is True, "a send already in satisfies"
            assert client.wait_comments(since=sent, timeout=0.0)["satisfied"] is False
            assert client.see_comments()["sent"] == sent
            with pytest.raises(RuntimeError, match="since"):
                client.wait_comments(since=-1, timeout=0.0)
    finally:
        bridge.shutdown()


def test_bridge_shutdown_releases_a_waiting_wait_comments(tmp_path: Path, dev_run: None) -> None:
    """A worker holding the condition must not keep the app from going down."""
    from nuiitivet.dev.comments import Comments

    app = _fake_app()
    comments = Comments()
    bridge = DevBridge(app, tmp_path, comments=comments)
    bridge.start()
    outcomes: list[Any] = []

    def wait() -> None:
        client = BridgeClient(_port_of(bridge))
        try:
            outcomes.append(client.wait_comments(timeout=30.0))
        except Exception as exc:  # the connection may close under the request
            outcomes.append(exc)

    with _Pump(bridge):
        waiter = threading.Thread(target=wait)
        waiter.start()
        time.sleep(0.1)
        bridge.shutdown()
        waiter.join(timeout=5.0)

    assert not waiter.is_alive()
    assert outcomes and (isinstance(outcomes[0], Exception) or outcomes[0]["satisfied"] is False)


def test_bridge_wait_comments_without_a_buffer_is_400(tmp_path: Path, dev_run: None) -> None:
    bridge = DevBridge(_fake_app(), tmp_path)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            with pytest.raises(RuntimeError, match="not enabled"):
                client.wait_comments(timeout=0.0)
    finally:
        bridge.shutdown()


def test_bridge_writes_the_agents_answers_on_their_marks_or_none_of_them(tmp_path: Path, dev_run: None) -> None:
    """The agent -> human half of a comment: an answer lands on the mark, and a bad batch lands nowhere."""
    from nuiitivet.dev.comments import Comments

    app = _fake_app()
    comments = Comments()
    comments.add(app.root)
    comments.add_region((0.0, 0.0, 10.0, 10.0))
    comments.write(1, "make this wider")
    bridge = DevBridge(app, tmp_path, comments=comments)
    bridge.start()
    try:
        with _Pump(bridge):
            client = BridgeClient(_port_of(bridge))
            seq = client.status()["comments"]["seq"]

            result = client.answer_comments(
                [
                    {"index": 1, "outcome": "done", "text": "240 wide now"},
                    {"index": 2, "outcome": "question", "text": "which gap?"},
                ]
            )

            assert result == {"answered": [1, 2]}
            assert comments.outcome(1) == "done" and comments.outcome(2) == "question"
            assert client.status()["comments"]["seq"] == seq, "an answer is nothing new for the agent to read"

            with pytest.raises(RuntimeError, match="no comment is numbered 3"):
                client.answer_comments([{"index": 1, "outcome": "refused"}, {"index": 3, "outcome": "done"}])
            assert comments.outcome(1) == "done", "nothing of the refused batch was written"
            with pytest.raises(RuntimeError, match="outcome"):
                client.answer_comments([{"index": 1, "outcome": "maybe", "text": ""}])
    finally:
        bridge.shutdown()
