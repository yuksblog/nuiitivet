"""Hot-reload controller: drives the reload sequence on the main thread.

Owns the wiring between the background :class:`FileWatcher` and the main-thread
reload. The watcher only *signals* (sets a flag); a pyglet clock callback that
runs on the UI thread drains the flag and performs the actual reload, satisfying
the main-thread-only rule for tree mutation.

The reload sequence:

1. snapshot ``State`` values and the declarative navigation stack from the
   live tree;
2. apply the saved modules and re-fetch the factory;
3. rebuild the content root;
4. take the overlay's intent-shown entries, then commit the new root, writing
   each widget's values as its mount begins, and show the entries and push the
   routes again;
5. restore the values the mount missed, and forward each old ``State`` to the
   new one;
6. rebuild the other windows, repaint and report.

On any error during 2–3 the previous tree is kept and the error is surfaced;
the app and debug session stay alive.
"""

from __future__ import annotations

import logging
import sys
import threading
import traceback
import weakref
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Iterable, Optional, Sequence, Union, cast

from nuiitivet.widgeting.widget import Widget

from nuiitivet.remote.worker import renew_pool

from .error_overlay import clear_reload_error, show_reload_error
from .journal import ReloadJournal
from .navigation_snapshot import restore_navigation, snapshot_navigation
from .overlay_snapshot import end_overlay_carry, restore_overlay, snapshot_overlay
from .comments import Comments
from .patcher import DeferredEdits, LivingObjects, count_instances
from .reloader import Reloader, ReloadResult
from .restart import HandlerWrites
from .slow_calls import SlowCallReporter
from .startup_calls import StartupCalls, Watch
from .snapshot import forward_old_states, restore_states, restoring_at_mount, snapshot_states
from .source_edit import EditLog
from .watcher import FileWatcher

if TYPE_CHECKING:
    from nuiitivet.runtime.window import RootFactory, Window

logger = logging.getLogger(__name__)


class HotReloadController:
    """Coordinates file watching and in-place reloads for one App."""

    def __init__(
        self,
        app: "Window",
        project_root: Path,
        initial_factory: "RootFactory",
        *,
        poll_interval: float = 0.4,
        drain_interval: float = 0.1,
        journal: Optional[ReloadJournal] = None,
        comments: Optional[Comments] = None,
        edits: Optional[EditLog] = None,
        slow_calls: Optional[SlowCallReporter] = None,
        entry: Optional[Callable[[], object]] = None,
        startup_calls: Optional[StartupCalls] = None,
        writes: Optional[HandlerWrites] = None,
    ) -> None:
        self._app = app
        self._project_root = project_root.resolve()
        self._factory: "RootFactory" = initial_factory
        self._drain_interval = drain_interval
        # Optional pull-able record of reload outcomes for an agent.
        # When present, every reload -- success or failure -- is recorded so the
        # agent can notice the code changed under it between turns.
        self._journal = journal
        # The human's comment-mode mark, whose members are weak and so
        # evaporate when the rebuild replaces every live object. Re-resolved
        # below like State values and the navigation stack, because a reload
        # lands in the middle of essentially every use of it.
        self._comments = comments
        # Layout edit mode's edits. Told after every reload whether its pending edit
        # landed, since a reload is how an edit takes effect at all.
        self._edits = edits
        # Forgets its reports once a save is applied: a function still slow after the edit is reported again.
        self._slow_calls = slow_calls
        # Ran once at the start; an edit to it waits for the next start.
        self._entry = entry
        # The app's functions that ran at the start, for an edit to one the rebuild does not call.
        self._startup_calls = startup_calls
        # What running handlers wrote; a reload moves it to the new tree's States.
        self._writes = HandlerWrites() if writes is None else writes
        # Watches what ran only at the start and the save in progress rewrote.
        self._watch: Optional[Watch] = None
        self._reloader = Reloader(self._project_root)
        # Coalesces bursts of saves into a single reload; set on the watcher
        # thread, consumed on the UI thread.
        self._pending = threading.Event()
        self._watcher = FileWatcher(
            self._watched_paths, self._request_reload, poll_interval=poll_interval
        )
        self._installed = False

    def _watched_paths(self) -> Iterable[Path]:
        """Current set of user-module files to watch (re-queried each poll)."""
        return self._reloader.track()

    def _request_reload(self) -> None:
        """Signal a reload (called on the watcher thread — must stay cheap)."""
        self._pending.set()

    def request_reload(self, path: Optional[str] = None) -> None:
        """Reload on the next UI tick, for a file the dev runner wrote itself.

        The watcher is told it has seen ``path`` as written, so the poll that
        follows does not reload a second time.
        """
        if path is not None:
            self._watcher.acknowledge(Path(path))
        self._pending.set()

    def _drain(self, dt: float) -> None:
        """UI-thread tick: apply a pending reload, if any."""
        if not self._pending.is_set():
            return
        self._pending.clear()
        self._do_reload()

    def _do_reload(self) -> None:
        if self._slow_calls is None:
            self._reload()
            return
        # The rebuild runs every build at once and holds no frame up.
        with self._slow_calls.paused():
            self._reload()

    def _reload(self) -> None:
        try:
            self._reload_tree()
        finally:
            watch, self._watch = self._watch, None
            if watch is not None:
                watch.stop()

    def _reload_tree(self) -> None:
        app = self._app
        self._note_comment_widgets()
        snapshot = snapshot_states(app.root)
        records = self._writes.pickle_values(snapshot, self._project_root)
        # Capture the declarative navigation stack before the rebuild replaces
        # the App's navigator with a fresh one at its initial route.
        nav_snapshot = snapshot_navigation(app)

        try:
            before: list[LivingObjects] = []
            result = self._reloader.reload(
                old_factory=self._factory, before_apply=lambda classes: before.extend(_living_objects(classes))
            )
            self._watch = _watch(self._startup_calls, result.rewritten)
            deferred = _deferred_edits(result, before, self._entry)
            if self._slow_calls is not None:
                self._slow_calls.reset()
            # The next worker call runs the reloaded source, not a child's copy of the old one.
            renew_pool()
            new_factory: "RootFactory" = (
                cast("RootFactory", result.new_factory)
                if result.new_factory is not None
                else self._factory
            )
            new_content = app._rebuild_content_root(new_factory)
        except Exception:
            self._reload_failed(app, traceback.format_exc())
            return

        # Taken only once the rebuild succeeded: from here the old overlay hands its entries over.
        overlay_snapshot = snapshot_overlay(app)
        failure: Optional[str] = None
        try:
            try:
                # The new tree, each dialog shown again and each route pushed again is built from the values
                # the old tree held.
                with restoring_at_mount(new_content.widget, snapshot) as written:
                    app._commit_content_root(new_content)
                    restored_entries = restore_overlay(app, overlay_snapshot)
                    restored_routes = restore_navigation(app, nav_snapshot)
                # For the widgets the mount could not place.
                restored = restore_states(app.root, snapshot, written)
                self._writes.carry(snapshot, records, forward_old_states(app.root, snapshot))
            finally:
                end_overlay_carry(app, overlay_snapshot)
        except Exception:
            # The new root may already be committed; report but stay alive.
            failure = traceback.format_exc()
        if failure is not None:
            # Out of the except block, whose traceback holds the frames that held the snapshots: the report counts
            # the old classes' objects, and what only the old tree held would read as left behind.
            del snapshot, nav_snapshot, overlay_snapshot
            self._reload_failed(app, failure, kept_previous=False)
            return

        closed_screens = _closed_screens(nav_snapshot, restored_routes)
        closed_message = _closed_screens_message(nav_snapshot, restored_routes) if closed_screens else None
        self._factory = new_factory
        clear_reload_error(app)
        app.invalidate()
        self._reload_secondary_windows(result.changed)
        self._restore_comments()
        # Before the count: here each layout edit mode drops its drag.
        self._edit_landed()
        self._close_jump_lists()
        # The snapshots hold what the old tree held; counted, they would read as left behind.
        del snapshot, nav_snapshot, overlay_snapshot
        stale = self._stale_instances(result, result.reloaded)
        # After the count's collection: what nothing holds is gone by then.
        not_yet = _report(deferred, self._watch.stop() if self._watch is not None else set())
        if self._journal is not None:
            self._journal.record_success(
                result.reloaded,
                patched=result.patched,
                changed=result.changed,
                stale=stale,
                deferred=not_yet,
                inert_windows=self._inert_window_ids(),
                closed_screens=closed_screens,
            )
        print(
            f"[nuiitivet.dev] patched {len(result.patched)} module(s), re-executed {len(result.reloaded)}, "
            f"restored {restored} value(s), {restored_routes} route(s), {restored_entries} overlay layer(s).",
            file=sys.stderr,
            flush=True,
        )
        if stale:
            print(
                f"[nuiitivet.dev] {_stale_message(result.reloaded, stale)} Restart the app to update them.",
                file=sys.stderr,
                flush=True,
            )
        if not_yet:
            print(f"[nuiitivet.dev] {_deferred_message(not_yet)}", file=sys.stderr, flush=True)
        if closed_screens:
            print(f"[nuiitivet.dev] {closed_message}", file=sys.stderr, flush=True)

    def _reload_failed(self, app: "Window", traceback_text: str, *, kept_previous: bool = True) -> None:
        """Report a reload that raised, with the old instances that may be its cause.

        ``kept_previous`` is ``False`` once the new tree may be committed.
        """
        # Before the count: here each layout edit mode drops its drag.
        self._edit_failed(traceback_text)
        result = self._reloader.last
        stale = self._stale_instances(result, result.edited)
        hint = (
            f"{_stale_message(result.edited, stale)} "
            "Restart the app unless the error below is in the code you just changed."
            if stale
            else None
        )
        if self._journal is not None:
            self._journal.record_error(traceback_text, changed=result.changed, stale=stale)
        show_reload_error(app, traceback_text, hint=hint, kept_previous=kept_previous)

    def _stale_instances(self, result: ReloadResult, modules: Iterable[str]) -> dict[str, int]:
        """Living non-widget instances of the old classes the re-execution of ``modules`` replaced.

        A tree owns its widgets, so an old widget is the old tree's and not what the save left behind.
        """
        classes = [
            ref for name in modules for ref in result.replaced.get(name, ()) if _is_living_non_widget_class(ref)
        ]
        result.replaced.clear()
        counts = count_instances(classes)
        return {f"{cls.__module__}.{cls.__qualname__}": count for cls, count in counts.items()}

    def _windows(self) -> list[Any]:
        """Every open window, the main one included."""
        try:
            owner = self._app.app
            return list(getattr(owner, "windows", ()) or ())
        except Exception:
            return [self._app]

    def _inert_window_ids(self) -> list[int]:
        """Ids of open windows whose instance root makes reload a no-op for them.

        Per-window, not scalar: a multi-window app can mix a factory root with
        an instance root, and only the latter is inert.
        """
        return [w.id for w in self._windows() if getattr(w, "_hot_reload_inert", False)]

    def _note_comment_widgets(self) -> None:
        """Record where each marked widget is, for its mark to stay there if the rebuild drops it."""
        if self._comments is None:
            return
        try:
            self._comments.note_widgets()
        except Exception:
            logger.debug("hot reload: noting the marked widgets failed", exc_info=True)

    def _restore_comments(self) -> None:
        """Match every comment mark back in the rebuilt tree of the window it was made in."""
        if self._comments is None:
            return
        roots = {
            window: root
            for window in [self._app, *self._windows()]
            if (root := getattr(window, "root", None)) is not None
        }
        try:
            self._comments.restore(roots)
        except Exception:
            logger.debug("hot reload: restoring the comment marks failed", exc_info=True)

    def _edit_landed(self) -> None:
        """Let a pending layout edit check itself against the rebuilt trees."""
        if self._edits is None:
            return
        try:
            self._edits.after_reload([getattr(w, "root", None) for w in self._windows()])
        except Exception:
            logger.debug("hot reload: checking the pending edit failed", exc_info=True)

    def _close_jump_lists(self) -> None:
        """Tell each window's source jump that its tree was rebuilt."""
        for window in self._windows():
            jump = getattr(window, "_source_jump", None)
            if jump is None:
                continue
            try:
                jump.on_reload(window)
            except Exception:
                logger.debug("hot reload: closing a source-jump list failed", exc_info=True)

    def _edit_failed(self, traceback_text: str) -> None:
        if self._edits is None:
            return
        try:
            self._edits.reload_failed(traceback_text)
        except Exception:
            logger.debug("hot reload: reporting the failure to the pending edit failed", exc_info=True)

    def _reload_secondary_windows(self, changed: list[str]) -> None:
        """Rebuild every other open window's tree from its own root factory.

        The main window's rebuild re-resolves its factory from the reloaded
        entry module; a secondary window keeps the factory it was constructed
        with, re-invoked here so its content picks up the reloaded modules.
        State values are snapshotted and restored per window, like the main
        one. A window whose rebuild fails shows the reload error overlay in
        that window and does not abort the others.
        """
        try:
            owner = self._app.app
        except Exception:
            return
        for window in list(getattr(owner, "windows", ()) or ()):
            if window is self._app:
                continue
            snapshot = snapshot_states(window.root)
            records = self._writes.pickle_values(snapshot, self._project_root)
            committed = False
            try:
                content = window._rebuild_content_root()
                committed = True
                with restoring_at_mount(content.widget, snapshot) as written:
                    window._commit_content_root(content)
                restore_states(window.root, snapshot, written)
                self._writes.carry(snapshot, records, forward_old_states(window.root, snapshot))
            except Exception:
                tb = traceback.format_exc()
                if self._journal is not None:
                    self._journal.record_error(tb, changed=changed)
                show_reload_error(window, tb, kept_previous=not committed)
                continue
            clear_reload_error(window)
            window.invalidate()

    def install(self) -> None:
        """Register the UI-thread drain and start the watcher thread."""
        if self._installed:
            return
        self._installed = True
        self._reloader.track()
        import pyglet

        pyglet.clock.schedule_interval(self._drain, self._drain_interval)
        self._watcher.start()

    def shutdown(self) -> None:
        """Stop watching and unschedule the drain."""
        self._watcher.stop()
        try:
            import pyglet

            pyglet.clock.unschedule(self._drain)
        except Exception:
            logger.debug("hot reload: failed to unschedule drain", exc_info=True)


def _stale_message(modules: Iterable[str], stale: dict[str, int]) -> str:
    listed = ", ".join(f"{name} x{count}" for name, count in sorted(stale.items()))
    return (
        f"This save re-executed {', '.join(modules)}. "
        f"Objects made before it still use the old classes: {listed}."
    )


def _closed_screens(descriptors: Sequence[object], restored: int) -> int:
    """How many pushed screens the replay did not push again."""
    return max(len(descriptors) - restored, 0)


def _closed_screens_message(descriptors: Sequence[object], restored: int) -> str:
    """Why the replay stopped where it did, and the fix when it stopped at a screen pushed as a widget."""
    closed = len(descriptors) - restored
    stop = descriptors[restored]
    if stop is None:
        return (
            f"This save closed {closed} screen(s): a screen pushed as a widget, and the screens above it. "
            "Push an intent, Navigator.push(intent), to keep a screen open across saves."
        )
    intent = getattr(stop, "type_qualname", type(stop).__name__)
    return (
        f"This save closed {closed} screen(s): {intent} could not be pushed again, and the screens above it. "
        "Its intent may no longer be registered."
    )


def _deferred_message(deferred: dict[str, Union[str, int]]) -> str:
    running = [name for name, value in sorted(deferred.items()) if value == "running"]
    started = [name for name, value in sorted(deferred.items()) if value == "ran at start"]
    made = [f"{name} x{value}" for name, value in sorted(deferred.items()) if isinstance(value, int)]
    parts = []
    if started:
        parts.append(f"Ran once at the start: {', '.join(started)}.")
    if running:
        parts.append(f"Running the old code until their next call: {', '.join(running)}.")
    if made:
        parts.append(f"Ran with the old code for objects still alive: {', '.join(made)}.")
    return " ".join(parts) + " Restart the app to run the edit there."


def _is_living_non_widget_class(ref: "weakref.ref[type]") -> bool:
    # Apart from the caller: a local there would hold the class, and the objects it holds, through the count.
    cls = ref()
    return cls is not None and not issubclass(cls, Widget)


def _living_objects(classes: list[type]) -> list[LivingObjects]:
    # Only a diagnostic: a failure here must not fail a save that applies.
    try:
        return [LivingObjects(classes, ignore=lambda cls: issubclass(cls, Widget))]
    except Exception:
        logger.debug("hot reload: could not take the living objects", exc_info=True)
        return []


def _deferred_edits(
    result: ReloadResult, before: list[LivingObjects], entry: Optional[Callable[[], object]]
) -> Optional[DeferredEdits]:
    try:
        return DeferredEdits(
            result.rewritten,
            before=before[0] if before else None,
            started=() if entry is None else (entry,),
        )
    except Exception:
        logger.debug("hot reload: could not take the edits that do not run yet", exc_info=True)
        return None
    finally:
        result.rewritten.clear()


def _watch(startup_calls: Optional[StartupCalls], rewritten: list[tuple[Any, Any]]) -> Optional[Watch]:
    # Only a diagnostic: a failure here must not fail a save that applies.
    if startup_calls is None:
        return None
    try:
        return startup_calls.watch(rewritten)
    except Exception:
        logger.debug("hot reload: could not watch the functions that ran at the start", exc_info=True)
        return None


def _report(deferred: Optional[DeferredEdits], started: set[str]) -> dict[str, Union[str, int]]:
    if deferred is None:
        return {}
    try:
        return deferred.report(started)
    except Exception:
        logger.debug("hot reload: could not report the edits that do not run yet", exc_info=True)
        return {}
