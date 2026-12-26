"""Tests for the hot-reload controller's journal recording.

The controller's reload sequence touches many collaborators (snapshot, reloader,
app root rebuild/commit, error overlay); these tests patch those out and drive
``_do_reload`` directly to assert that each outcome -- success and both failure
paths -- is recorded into the injected :class:`ReloadJournal`.
"""

from __future__ import annotations

import contextlib
import gc
import types
import weakref
from dataclasses import dataclass
from pathlib import Path
from types import FunctionType
from typing import Any, Iterator, Optional, cast
from unittest import mock

import pytest

from nuiitivet._interaction.perception import visible_rect
from nuiitivet.dev import controller as controller_mod
from nuiitivet.dev.comments import Comments
from nuiitivet.dev.controller import HotReloadController
from nuiitivet.dev.journal import ReloadJournal
from nuiitivet.dev.layout_edit_mode import LayoutEditMode
from nuiitivet.dev.reloader import ReloadResult
from nuiitivet.dev.slow_calls import SlowCallReporter
from nuiitivet.dev.snapshot import StateSnapshot
from nuiitivet.dev.source_edit import EditLog
from nuiitivet.input.codes import MOD_CTRL, MOD_SHIFT
from nuiitivet.layout.column import Column
from nuiitivet.material.overlay import MaterialOverlay
from nuiitivet.material.window import MaterialWindow
from nuiitivet.overlay.overlay import Overlay
from nuiitivet.overlay.result import OverlayDismissReason
from nuiitivet.runtime.app import App
from nuiitivet.testing import mount
from nuiitivet.widgets.text import TextBase as Text


def _fake_factory() -> Any:
    """A stand-in root factory (typed ``Any`` to satisfy ``RootFactory``)."""
    return object()


def _content(widget: Any = None) -> Any:
    """A stand-in for what a rebuild hands to the commit: the rebuilt root widget."""
    return types.SimpleNamespace(widget=object() if widget is None else widget)


class _FakeApp:
    def __init__(self) -> None:
        self.root = object()
        self.invalidated = False
        # The App owns its navigation layers; these tests never build a tree.
        self._navigator = None
        self._overlay = None
        # Stands in for the owning App; tests append fake windows as needed.
        self.app = types.SimpleNamespace(windows=[])

    def _rebuild_content_root(self, factory: Any) -> Any:
        return _content()

    def _commit_content_root(self, content: Any) -> None:
        pass

    def invalidate(self) -> None:
        self.invalidated = True


def _make_controller(
    journal: Optional[ReloadJournal], app: Optional[_FakeApp] = None
) -> HotReloadController:
    return HotReloadController(
        app or _FakeApp(),  # type: ignore[arg-type]
        Path("."),
        _fake_factory,
        journal=journal,
    )


@contextlib.contextmanager
def _patched_reload(
    *,
    reload: Any = None,
    reload_side_effect: Any = None,
    restore: Any = 0,
    restore_side_effect: Any = None,
) -> Iterator[None]:
    """Patch the controller's reload collaborators for a single ``_do_reload``.

    ``reload`` / ``reload_side_effect`` control ``Reloader.reload``;
    ``restore`` / ``restore_side_effect`` control ``restore_states``. The
    error-overlay hooks are stubbed so the tree is never actually touched, and
    the navigation snapshot/restore glue is stubbed so it never reads the
    process-global ``Navigator`` root.
    """
    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(controller_mod, "snapshot_states", return_value=StateSnapshot()))
        stack.enter_context(mock.patch.object(controller_mod, "snapshot_navigation", return_value=[]))
        stack.enter_context(mock.patch.object(controller_mod, "restore_navigation", return_value=0))
        stack.enter_context(mock.patch.object(controller_mod, "clear_reload_error"))
        stack.enter_context(mock.patch.object(controller_mod, "show_reload_error"))
        stack.enter_context(
            mock.patch.object(
                controller_mod.Reloader,
                "reload",
                return_value=reload,
                side_effect=reload_side_effect,
            )
        )
        stack.enter_context(
            mock.patch.object(
                controller_mod,
                "restore_states",
                return_value=restore,
                side_effect=restore_side_effect,
            )
        )
        yield


def test_successful_reload_records_modules() -> None:
    journal = ReloadJournal()
    controller = _make_controller(journal)
    result = ReloadResult(reloaded=["pkg.a", "pkg.b"], new_factory=_fake_factory)

    with _patched_reload(reload=result):
        controller._do_reload()

    events = journal.recent()
    assert len(events) == 1
    assert events[0].outcome == "success"
    assert events[0].modules == ("pkg.a", "pkg.b")


class _SlowCalls:
    """A reporter past its first frame, and a handler that takes 20 ms on its clock."""

    def __init__(self) -> None:
        self._now = 0.0
        self.reporter = SlowCallReporter(limit=0.008, timer=lambda: self._now)
        self.reporter.begin_frame_start()
        self.reporter.end_frame_start()

    def on_click(self) -> None:
        self._now += 0.020

    def click(self) -> None:
        self.reporter.call("event handler", self.on_click)


def _slow_call_reports(caplog: Any) -> int:
    return sum(1 for record in caplog.records if record.name == "nuiitivet.dev.slow_calls")


def test_a_reload_lets_a_function_still_slow_be_reported_again(caplog: Any) -> None:
    slow = _SlowCalls()
    controller = HotReloadController(
        _FakeApp(), Path("."), _fake_factory, slow_calls=slow.reporter  # type: ignore[arg-type]
    )
    slow.click()
    slow.click()
    assert _slow_call_reports(caplog) == 1

    with _patched_reload(reload=ReloadResult(reloaded=["pkg.a"], new_factory=_fake_factory)):
        controller._do_reload()
    slow.click()

    assert _slow_call_reports(caplog) == 2


def test_a_save_that_did_not_load_keeps_what_was_reported(caplog: Any) -> None:
    slow = _SlowCalls()
    controller = HotReloadController(
        _FakeApp(), Path("."), _fake_factory, slow_calls=slow.reporter  # type: ignore[arg-type]
    )
    slow.click()

    with _patched_reload(reload_side_effect=SyntaxError("bad save")):
        controller._do_reload()
    slow.click()

    assert _slow_call_reports(caplog) == 1


def test_the_rebuild_of_a_reload_is_not_timed(caplog: Any) -> None:
    slow = _SlowCalls()

    class _RebuildingApp(_FakeApp):
        def _rebuild_content_root(self, factory: Any) -> Any:
            slow.click()
            return _content()

    controller = HotReloadController(
        _RebuildingApp(), Path("."), _fake_factory, slow_calls=slow.reporter  # type: ignore[arg-type]
    )

    with _patched_reload(reload=ReloadResult(reloaded=["pkg.a"], new_factory=_fake_factory)):
        controller._do_reload()
    assert _slow_call_reports(caplog) == 0

    slow.click()
    assert _slow_call_reports(caplog) == 1


def _fake_window(win_id: int, *, inert: bool) -> Any:
    """A stand-in secondary window the reload sequence can rebuild."""
    return types.SimpleNamespace(
        id=win_id,
        _hot_reload_inert=inert,
        root=object(),
        _rebuild_content_root=lambda: _content(),
        _commit_content_root=lambda content: None,
        invalidate=lambda: None,
    )


def test_successful_reload_records_inert_windows() -> None:
    """Per-window ids, so a mixed factory/instance multi-window app stays legible."""
    journal = ReloadJournal()
    fake_app = _FakeApp()
    fake_app.app.windows = [_fake_window(1, inert=False), _fake_window(2, inert=True)]
    controller = _make_controller(journal, app=fake_app)
    result = ReloadResult(reloaded=["pkg.a"], new_factory=_fake_factory)

    with _patched_reload(reload=result):
        controller._do_reload()

    events = journal.recent()
    assert len(events) == 1
    assert events[0].inert_windows == (2,)


def test_successful_reload_replays_navigation_snapshot() -> None:
    """The nav stack captured before the swap is replayed after the commit."""
    controller = _make_controller(None)
    result = ReloadResult(reloaded=["pkg.a"], new_factory=_fake_factory)
    sentinel = [object(), object()]

    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(controller_mod, "snapshot_states", return_value=StateSnapshot()))
        stack.enter_context(mock.patch.object(controller_mod, "clear_reload_error"))
        stack.enter_context(mock.patch.object(controller_mod, "show_reload_error"))
        stack.enter_context(mock.patch.object(controller_mod.Reloader, "reload", return_value=result))
        stack.enter_context(mock.patch.object(controller_mod, "restore_states", return_value=0))
        stack.enter_context(mock.patch.object(controller_mod, "snapshot_navigation", return_value=sentinel))
        restore = stack.enter_context(mock.patch.object(controller_mod, "restore_navigation", return_value=2))

        controller._do_reload()

    # Replayed against the App, which by then has adopted the new navigator.
    restore.assert_called_once_with(controller._app, sentinel)


def test_successful_reload_replays_overlay_snapshot() -> None:
    """The overlay entries captured before the commit are shown again after it, then the carry ends."""
    controller = _make_controller(None)
    sentinel = [object()]

    with contextlib.ExitStack() as stack:
        stack.enter_context(_patched_reload(reload=ReloadResult(reloaded=["pkg.a"], new_factory=_fake_factory)))
        stack.enter_context(mock.patch.object(controller_mod, "snapshot_overlay", return_value=sentinel))
        restore = stack.enter_context(mock.patch.object(controller_mod, "restore_overlay", return_value=1))
        end = stack.enter_context(mock.patch.object(controller_mod, "end_overlay_carry"))

        controller._do_reload()

    restore.assert_called_once_with(controller._app, sentinel)
    end.assert_called_once_with(controller._app, sentinel)


def test_failed_rebuild_takes_no_overlay_snapshot() -> None:
    """A snapshot hands the entries over, so a rebuild that failed must not take one."""
    controller = _make_controller(None)

    with contextlib.ExitStack() as stack:
        stack.enter_context(_patched_reload(reload_side_effect=ValueError("bad import")))
        snapshot = stack.enter_context(mock.patch.object(controller_mod, "snapshot_overlay", return_value=[]))

        controller._do_reload()

    snapshot.assert_not_called()


def test_failed_reload_records_error_traceback() -> None:
    journal = ReloadJournal()
    controller = _make_controller(journal)

    with _patched_reload(reload_side_effect=ValueError("bad import")):
        controller._do_reload()

    events = journal.recent()
    assert len(events) == 1
    assert events[0].outcome == "error"
    assert events[0].modules == ()
    assert events[0].error is not None
    assert "ValueError: bad import" in events[0].error


def test_failed_commit_records_error() -> None:
    journal = ReloadJournal()
    controller = _make_controller(journal)
    result = ReloadResult(reloaded=["pkg.a"], new_factory=_fake_factory)

    with _patched_reload(reload=result, restore_side_effect=RuntimeError("restore failed")):
        controller._do_reload()

    events = journal.recent()
    assert len(events) == 1
    assert events[0].outcome == "error"
    assert "RuntimeError: restore failed" in (events[0].error or "")


def test_no_journal_is_tolerated() -> None:
    controller = _make_controller(None)
    result = ReloadResult(reloaded=["pkg.a"], new_factory=_fake_factory)

    with _patched_reload(reload=result):
        # Should not raise despite no journal attached.
        controller._do_reload()


def test_successful_reload_records_what_the_save_did() -> None:
    journal = ReloadJournal()
    controller = _make_controller(journal)
    result = ReloadResult(changed=["hot", "view"], patched=["view"], reloaded=["hot", "helper"])

    with _patched_reload(reload=result):
        controller._do_reload()

    event = journal.recent()[-1]
    assert event.changed == ("hot", "view")
    assert event.patched == ("view",)
    assert event.modules == ("hot", "helper")
    assert event.stale == ()


class _Service:
    """Stands in for an object the app made before the save."""


def test_a_successful_reload_reports_the_instances_of_replaced_classes(capsys: Any) -> None:
    journal = ReloadJournal()
    controller = _make_controller(journal)
    service = _Service()
    result = ReloadResult(reloaded=["model"], edited=["model"], replaced={"model": [weakref.ref(_Service)]})

    with _patched_reload(reload=result):
        controller._do_reload()

    name = f"{_Service.__module__}.{_Service.__qualname__}"
    assert journal.recent()[-1].to_dict()["stale"] == {name: 1}
    assert f"{name} x1" in capsys.readouterr().err
    del service


class _Built:
    """Stands in for a class whose ``__init__`` a save edited."""

    def __init__(self) -> None:
        self.ready = True


def test_a_successful_reload_reports_an_init_that_ran_for_living_objects(capsys: Any) -> None:
    journal = ReloadJournal()
    controller = _make_controller(journal)
    built = _Built()

    with _patched_reload(reload_side_effect=_saved_init_edit):
        controller._do_reload()

    name = f"{_Built.__module__}.{_Built.__qualname__}.__init__"
    assert journal.recent()[-1].to_dict()["deferred"] == {name: 1}
    assert f"{name} x1" in capsys.readouterr().err
    del built


def _saved_init_edit(old_factory: Any = None, before_apply: Any = None) -> ReloadResult:
    """Stands in for a reload whose save edited ``_Built.__init__``."""
    before_apply([_Built])
    before_the_save = (lambda self: None).__code__
    return ReloadResult(patched=["model"], rewritten=[(cast(FunctionType, _Built.__init__), before_the_save)])


@pytest.mark.parametrize("failing", ["LivingObjects", "DeferredEdits"])
def test_a_failing_report_of_edits_that_do_not_run_yet_leaves_the_reload_a_success(failing: str) -> None:
    journal = ReloadJournal()
    controller = _make_controller(journal)
    built = _Built()

    with _patched_reload(reload_side_effect=_saved_init_edit):
        with mock.patch.object(controller_mod, failing, side_effect=ReferenceError("dead proxy")):
            controller._do_reload()

    event = journal.recent()[-1]
    assert event.outcome == "success"
    assert event.deferred == ()
    del built


def test_a_failed_reload_names_the_instances_of_the_edited_modules() -> None:
    """The old tree is still up, so only the edited modules' classes are named, as a hint."""
    journal = ReloadJournal()
    controller = _make_controller(journal)
    service = _Service()
    controller._reloader.last = ReloadResult(
        changed=["model"],
        reloaded=["model", "view"],
        edited=["model"],
        replaced={"model": [weakref.ref(_Service)], "view": [weakref.ref(_FakeEdits)]},
    )
    edits = _FakeEdits()

    with contextlib.ExitStack() as stack:
        stack.enter_context(_patched_reload(reload_side_effect=KeyError("old member")))
        show = stack.enter_context(mock.patch.object(controller_mod, "show_reload_error"))
        controller._do_reload()

    name = f"{_Service.__module__}.{_Service.__qualname__}"
    event = journal.recent()[-1]
    assert event.outcome == "error"
    assert event.changed == ("model",)
    assert event.to_dict()["stale"] == {name: 1}
    hint = show.call_args.kwargs["hint"]
    assert "model" in hint and f"{name} x1" in hint and "Restart the app" in hint
    del service, edits


def test_a_reload_failing_after_the_commit_counts_no_object_only_the_old_tree_held() -> None:
    journal = ReloadJournal()
    controller = _make_controller(journal)
    old_values = StateSnapshot()
    old_values[("0:Home", "service")] = _Service()
    # Handed over once: afterwards the reload's own frame is all that holds the snapshot.
    taken = [old_values]
    del old_values
    result = ReloadResult(changed=["model"], edited=["model"], replaced={"model": [weakref.ref(_Service)]})
    controller._reloader.last = result

    def failing_forward(root: Any, snapshot: Any) -> dict[Any, Any]:
        raise RuntimeError("forward failed")

    with contextlib.ExitStack() as stack:
        stack.enter_context(_patched_reload(reload=result))
        # Plain functions, not mocks: a mock would keep the snapshot in its call record.
        stack.enter_context(mock.patch.object(controller_mod, "snapshot_states", new=lambda root: taken.pop()))
        stack.enter_context(mock.patch.object(controller_mod, "restore_states", new=lambda *args: 0))
        stack.enter_context(mock.patch.object(controller_mod, "forward_old_states", new=failing_forward))
        controller._do_reload()

    event = journal.recent()[-1]
    assert event.outcome == "error"
    assert event.stale == ()


def test_a_reload_failing_after_the_commit_does_not_say_the_previous_ui_is_kept() -> None:
    controller = _make_controller(None)

    def failing_forward(root: Any, snapshot: Any) -> dict[Any, Any]:
        raise RuntimeError("forward failed")

    with contextlib.ExitStack() as stack:
        stack.enter_context(_patched_reload(reload=ReloadResult()))
        stack.enter_context(mock.patch.object(controller_mod, "forward_old_states", new=failing_forward))
        show = stack.enter_context(mock.patch.object(controller_mod, "show_reload_error"))
        controller._do_reload()

    assert show.call_args.kwargs["kept_previous"] is False


def test_a_reload_failing_before_the_commit_says_the_previous_ui_is_kept() -> None:
    controller = _make_controller(None)

    with contextlib.ExitStack() as stack:
        stack.enter_context(_patched_reload(reload_side_effect=SyntaxError("bad edit")))
        show = stack.enter_context(mock.patch.object(controller_mod, "show_reload_error"))
        controller._do_reload()

    assert show.call_args.kwargs["kept_previous"] is True


def test_a_failed_reload_without_old_instances_has_no_hint() -> None:
    controller = _make_controller(None)

    with contextlib.ExitStack() as stack:
        stack.enter_context(_patched_reload(reload_side_effect=SyntaxError("bad edit")))
        show = stack.enter_context(mock.patch.object(controller_mod, "show_reload_error"))
        controller._do_reload()

    assert show.call_args.kwargs["hint"] is None


# --- layout mode's edits --------------------------------------------------------


class _FakeEdits:
    """Stands in for the edit log: records which outcome the controller reported."""

    def __init__(self) -> None:
        self.landed: list[list[Any]] = []
        self.failed: list[str] = []

    def after_reload(self, roots: Any) -> None:
        self.landed.append(list(roots))

    def reload_failed(self, traceback_text: str) -> None:
        self.failed.append(traceback_text)


def test_a_successful_reload_lets_the_pending_edit_check_every_window() -> None:
    app = _FakeApp()
    second = _fake_window(2, inert=False)
    app.app.windows = [app, second]
    edits = _FakeEdits()
    controller = HotReloadController(app, Path("."), _fake_factory, edits=edits)  # type: ignore[arg-type]

    with _patched_reload(reload=ReloadResult(reloaded=["pkg"], new_factory=_fake_factory)):
        controller._do_reload()

    assert edits.landed == [[app.root, second.root]]
    assert edits.failed == []


def test_a_failed_reload_is_reported_to_the_pending_edit() -> None:
    edits = _FakeEdits()
    controller = HotReloadController(_FakeApp(), Path("."), _fake_factory, edits=edits)  # type: ignore[arg-type]

    with _patched_reload(reload_side_effect=SyntaxError("bad edit")):
        controller._do_reload()

    assert edits.landed == []
    assert len(edits.failed) == 1 and "bad edit" in edits.failed[0]


def _held_by_a_drag(app: _FakeApp, edits: EditLog) -> LayoutEditMode:
    """A layout edit mode latched on ``app``, its corner drag in flight on a widget that holds a ``_Service``.

    The tree is unmounted on return, and nothing but the drag holds the widget.
    """
    mode = LayoutEditMode(edits)
    mode.on_key_press(app, "e", MOD_CTRL | MOD_SHIFT)
    leaf = Text("AAA", width=100, height=40)
    leaf.service = _Service()  # type: ignore[attr-defined]
    with mount(Column(children=[leaf], gap=0)) as host:
        host.layout(300, 200)
        app.root = host.root
        mode.on_mouse_motion(app, 50, 20)
        mode.on_mouse_press(app, 100, 40)
        mode.on_mouse_motion(app, 160, 40)
    app.root = object()
    assert mode.dragging
    return mode


def test_a_reload_counts_no_object_only_a_layout_edit_drag_held() -> None:
    journal, app, edits = ReloadJournal(), _FakeApp(), EditLog()
    controller = HotReloadController(
        app, Path("."), _fake_factory, journal=journal, edits=edits  # type: ignore[arg-type]
    )
    mode = _held_by_a_drag(app, edits)
    result = ReloadResult(reloaded=["model"], edited=["model"], replaced={"model": [weakref.ref(_Service)]})

    with _patched_reload(reload=result):
        controller._do_reload()

    assert journal.recent()[-1].stale == ()
    assert not mode.dragging


def test_a_failed_reload_counts_no_object_only_a_layout_edit_drag_held() -> None:
    journal, app, edits = ReloadJournal(), _FakeApp(), EditLog()
    controller = HotReloadController(
        app, Path("."), _fake_factory, journal=journal, edits=edits  # type: ignore[arg-type]
    )
    mode = _held_by_a_drag(app, edits)
    controller._reloader.last = ReloadResult(
        changed=["model"], edited=["model"], replaced={"model": [weakref.ref(_Service)]}
    )

    with _patched_reload(reload_side_effect=KeyError("old member")):
        controller._do_reload()

    event = journal.recent()[-1]
    assert event.outcome == "error"
    assert event.stale == ()
    assert not mode.dragging


class _RaisingEdits(_FakeEdits):
    def reload_failed(self, traceback_text: str) -> None:
        raise RuntimeError("edit log broke")


def test_a_failed_reload_is_reported_though_the_edit_log_raises() -> None:
    journal = ReloadJournal()
    controller = HotReloadController(
        _FakeApp(), Path("."), _fake_factory, journal=journal, edits=_RaisingEdits()  # type: ignore[arg-type]
    )

    with contextlib.ExitStack() as stack:
        stack.enter_context(_patched_reload(reload_side_effect=SyntaxError("bad edit")))
        show = stack.enter_context(mock.patch.object(controller_mod, "show_reload_error"))
        controller._do_reload()

    assert journal.recent()[-1].outcome == "error"
    show.assert_called_once()


def test_request_reload_sets_the_flag_and_acknowledges_the_file(tmp_path: Path) -> None:
    """A file the runner wrote itself must not reload twice: once on request,
    once more when the watcher notices the mtime."""
    file = tmp_path / "app.py"
    file.write_text("v = 1\n", encoding="utf-8")
    controller = _make_controller(None)

    controller.request_reload(str(file))

    assert controller._pending.is_set()
    assert controller._watcher._mtimes[file] == file.stat().st_mtime


def test_a_successful_reload_closes_every_windows_jump_list() -> None:
    """A list left open would name lines and widgets of the tree the reload replaced."""

    class _Jump:
        def __init__(self) -> None:
            self.reloaded: list[Any] = []

        def on_reload(self, window: Any) -> None:
            self.reloaded.append(window)

    app = _FakeApp()
    second = _fake_window(2, inert=False)
    app._source_jump = _Jump()  # type: ignore[attr-defined]
    second._source_jump = _Jump()
    app.app.windows = [app, second]
    controller = _make_controller(None, app)

    with _patched_reload(reload=ReloadResult(reloaded=["pkg"], new_factory=_fake_factory)):
        controller._do_reload()

    assert app._source_jump.reloaded == [app]  # type: ignore[attr-defined]
    assert second._source_jump.reloaded == [second]


class _TreeWindow(_FakeApp):
    """A window whose reload commits the rebuilt tree it was handed."""

    def __init__(self, root: Any, rebuilt: Any) -> None:
        super().__init__()
        self.root = root
        self._rebuilt = rebuilt

    def _rebuild_content_root(self, factory: Any = None) -> Any:
        return _content(self._rebuilt)

    def _commit_content_root(self, content: Any) -> None:
        self.root = content.widget


def test_a_reload_matches_each_comment_mark_in_the_rebuilt_tree_of_its_own_window() -> None:
    """Both trees hold a widget at the same structural path, so a mark matched in the main tree moves windows."""
    main_old, second_old = Column(children=[Text("main")]), Column(children=[Text("second")])
    main_new, second_new = Column(children=[Text("main")]), Column(children=[Text("second")])
    with (
        mount(main_old) as main_before,
        mount(second_old) as second_before,
        mount(main_new) as main_after,
        mount(second_new) as second_after,
    ):
        main = _TreeWindow(main_before.root, main_after.root)
        second = _TreeWindow(second_before.root, second_after.root)
        main.app.windows = [main, second]
        comments = Comments()
        comments.add(second_old.children[0], root=second.root, window=second)
        comments.add(main_old.children[0], root=main.root, window=main)
        controller = HotReloadController(main, Path("."), _fake_factory, comments=comments)  # type: ignore[arg-type]

        with _patched_reload(reload=ReloadResult(reloaded=["pkg"], new_factory=_fake_factory)):
            controller._do_reload()

        assert comments.members() == [second_new.children[0], main_new.children[0]]


def test_a_window_without_a_root_leaves_the_other_windows_comment_marks_restored() -> None:
    old, new = Column(children=[Text("main")]), Column(children=[Text("main")])
    unopened = _FakeApp()
    del unopened.root
    with mount(old) as before, mount(new) as after:
        main = _TreeWindow(before.root, after.root)
        main.app.windows = [main, unopened]
        comments = Comments()
        comments.add(old.children[0], root=main.root, window=main)
        controller = HotReloadController(main, Path("."), _fake_factory, comments=comments)  # type: ignore[arg-type]
        main._commit_content_root(_content(after.root))

        controller._restore_comments()

        assert comments.members() == [new.children[0]]


@dataclass(frozen=True)
class _Ask:
    text: str


def _dialog_window() -> tuple[Any, Comments, HotReloadController]:
    """A real window whose overlay shows ``_Ask`` as a dialog, under a controller whose reload loads nothing."""

    def content() -> Column:
        return Column(children=[Text("main")])

    def overlay() -> MaterialOverlay:
        return MaterialOverlay(intents={_Ask: lambda ask: Column(children=[Text("title"), Text(ask.text, key="body")])})

    window = App(MaterialWindow(content=content, overlay=overlay, width=300, height=200))._main_window
    window.app._build_windows()
    window.root.mount(window)
    comments = Comments()
    return (window, comments, HotReloadController(window, Path("."), content, comments=comments))


def _texts(root: Any) -> list[Any]:
    found: list[Any] = []
    stack = [root]
    while stack:
        node = stack.pop()
        if isinstance(node, Text):
            found.append(node)
        stack.extend(reversed(list(getattr(node, "children", ()) or ())))
        built = getattr(node, "built_child", None)
        if built is not None and built is not node:
            stack.append(built)
    return found


def test_a_mark_in_a_dialog_shown_from_an_intent_is_found_again_after_a_reload() -> None:
    window, comments, controller = _dialog_window()
    try:
        window.overlay.dialog(_Ask("hello"))
        window.root.layout(300, 200)
        _main, title, body = _texts(window.root)
        comments.add(title, root=window.root, window=window)
        comments.add(body, root=window.root, window=window)

        with mock.patch.object(controller._reloader, "reload", return_value=ReloadResult()):
            controller._reload()

        assert comments.members() == _texts(window.root)[1:]
    finally:
        window.root.unmount()


def test_a_mark_in_a_dialog_the_reload_closes_stays_answerable_where_it_was() -> None:
    """A dialog shown from a widget closes on a reload; the comment on it must still reach the human."""
    window, comments, controller = _dialog_window()
    try:
        window.overlay.dialog(Column(children=[Text("shown from a widget")]))
        window.root.layout(300, 200)
        _main, inside = _texts(window.root)
        comments.add(inside, root=window.root, window=window)
        rect = visible_rect(inside)
        del inside

        with mock.patch.object(controller._reloader, "reload", return_value=ReloadResult()):
            controller._reload()
        gc.collect()

        assert rect is not None
        assert comments.marks() == [(1, "region", rect)]
        assert comments.answer(1, "done", "fixed") is True
    finally:
        window.root.unmount()


def _app_with_a_carried_dialog() -> tuple[_FakeApp, Any, Any]:
    """A fake App whose overlay is a real one, holding one dialog shown from an intent."""
    app = _FakeApp()
    overlay = Overlay()
    handle = overlay.show(Column([]))
    overlay._record_for_restore(handle, "intent", lambda target, intent: target.show(Column([])))
    app._overlay = overlay  # type: ignore[assignment]
    return app, overlay, handle


def test_a_reload_failing_before_the_commit_leaves_the_dialog_to_its_own_disposal() -> None:
    app, overlay, handle = _app_with_a_carried_dialog()
    controller = _make_controller(None, app)

    with contextlib.ExitStack() as stack:
        stack.enter_context(_patched_reload(reload=ReloadResult(reloaded=["pkg.a"], new_factory=_fake_factory)))
        stack.enter_context(mock.patch.object(app, "_commit_content_root", side_effect=RuntimeError("commit")))
        controller._do_reload()

    assert overlay.open_entries and not handle.done()
    overlay.unmount()
    result = handle.result()
    assert result is not None and result.reason is OverlayDismissReason.DISPOSED


def test_a_reload_failing_after_the_old_overlay_left_completes_the_carried_handle() -> None:
    app, overlay, handle = _app_with_a_carried_dialog()
    controller = _make_controller(None, app)

    def commit(_content: Any) -> None:
        overlay.unmount()
        raise RuntimeError("commit")

    with contextlib.ExitStack() as stack:
        stack.enter_context(_patched_reload(reload=ReloadResult(reloaded=["pkg.a"], new_factory=_fake_factory)))
        stack.enter_context(mock.patch.object(app, "_commit_content_root", side_effect=commit))
        controller._do_reload()

    result = handle.result()
    assert result is not None and result.reason is OverlayDismissReason.DISPOSED


def test_a_reload_failing_after_the_old_overlay_was_replaced_completes_the_carried_handle() -> None:
    """The old overlay still lists the entry when its tree's unmount raised, yet it is off screen."""
    app, _overlay, handle = _app_with_a_carried_dialog()
    controller = _make_controller(None, app)

    def commit(_content: Any) -> None:
        app._overlay = Overlay()  # type: ignore[assignment]
        raise RuntimeError("commit")

    with contextlib.ExitStack() as stack:
        stack.enter_context(_patched_reload(reload=ReloadResult(reloaded=["pkg.a"], new_factory=_fake_factory)))
        stack.enter_context(mock.patch.object(app, "_commit_content_root", side_effect=commit))
        controller._do_reload()

    result = handle.result()
    assert result is not None and result.reason is OverlayDismissReason.DISPOSED


def test_a_failed_reload_is_reported_after_the_carried_handle_completed() -> None:
    app, overlay, handle = _app_with_a_carried_dialog()
    controller = _make_controller(None, app)
    done_when_reported: list[bool] = []

    def commit(_content: Any) -> None:
        overlay.unmount()
        raise RuntimeError("commit")

    with contextlib.ExitStack() as stack:
        stack.enter_context(_patched_reload(reload=ReloadResult(reloaded=["pkg.a"], new_factory=_fake_factory)))
        stack.enter_context(mock.patch.object(app, "_commit_content_root", side_effect=commit))
        stack.enter_context(
            mock.patch.object(
                controller, "_reload_failed", side_effect=lambda *_, **__: done_when_reported.append(handle.done())
            )
        )
        controller._do_reload()

    assert done_when_reported == [True]
