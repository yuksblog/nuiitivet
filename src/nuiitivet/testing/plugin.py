"""The nuiitivet pytest plugin: its fixtures and its ``nuiitivet`` marker.

Registered through the ``pytest11`` entry point, so it runs on install with no
``conftest.py``. Around every test it installs a
:class:`~nuiitivet.testing.HarnessClock`, resets the framework's module-level
state, and fails the test on a callback error the framework contained.
``@pytest.mark.nuiitivet(...)`` changes that for one test, ``pytestmark`` for a
file, and ``[tool.nuiitivet.testing]`` in ``pyproject.toml`` for the suite.
"""

from __future__ import annotations

import asyncio
import importlib
import inspect
import sys
import threading
import warnings
from types import ModuleType
from typing import (
    TYPE_CHECKING,
    Any,
    Callable,
    Coroutine,
    Dict,
    Iterator,
    List,
    NamedTuple,
    Optional,
    Set,
    Tuple,
)

import pytest

import tomllib

from nuiitivet.common.contained import mark_boundary
from nuiitivet.testing import _support
from nuiitivet.common.contained import ContainedError
from nuiitivet.testing._contained import (
    CALLBACK_ERROR_LEVELS,
    TestSink,
    install_sink,
    remove_sink,
    report_at_teardown,
)
from nuiitivet.testing._contained import resolve_level as resolve_callback_errors
from nuiitivet.testing._leaks import LEAK_CHECK_LEVELS, track_subscriptions
from nuiitivet.testing.clock import HarnessClock, NuiitivetClockWarning, PendingCallback
from nuiitivet.testing.errors import NuiitivetHarnessWarning, NuiitivetPendingWorkWarning

if TYPE_CHECKING:
    from nuiitivet.remote.function import RemoteFunction


_CONFIG_KEYS = ("clock", "isolate", "wait_timeout", "leak_check", "callback_errors")
_CLOCK_MODES = ("harness", "strict", "real")
_ASYNC_PLUGINS = ("asyncio", "anyio")
_DEFAULTS_KEY: pytest.StashKey[Dict[str, Any]] = pytest.StashKey()


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "nuiitivet(clock=..., isolate=..., wait_timeout=..., leak_check=..., "
        "callback_errors=...): "
        'configure the nuiitivet test harness. clock is "harness" (default), '
        '"strict" (fail on callbacks armed and never fired), or "real" (keep the '
        "installed clock); isolate=False skips the process-global resets; "
        "wait_timeout sets the default seconds for wait_for() and idle(); "
        'leak_check is "error" (default), "warn" or "off" for the '
        "subscription-leak check at harness teardown; callback_errors is the "
        "same three levels for a callback the framework caught and contained.",
    )
    config.stash[_DEFAULTS_KEY] = _load_defaults(config)
    # The async runner below executes tests whose asyncio/anyio marker is
    # orphaned (plugin not installed), so it owns those markers too — without
    # this an orphaned marker trips --strict-markers.
    for plugin_name in _ASYNC_PLUGINS:
        if not config.pluginmanager.hasplugin(plugin_name):
            config.addinivalue_line(
                "markers",
                f"{plugin_name}: run by the nuiitivet async runner "
                f"({plugin_name} plugin not installed)",
            )


def _load_defaults(config: pytest.Config) -> Dict[str, Any]:
    """Read ``[tool.nuiitivet.testing]`` from the rootdir's pyproject.toml."""
    path = config.rootpath / "pyproject.toml"
    if not path.is_file():
        return {}
    with path.open("rb") as fh:
        data = tomllib.load(fh)
    section = data.get("tool", {}).get("nuiitivet", {}).get("testing", {})
    if not isinstance(section, dict):
        raise pytest.UsageError("[tool.nuiitivet.testing] must be a table")
    _validate_config(section, source=f"[tool.nuiitivet.testing] in {path}")
    return section


def _validate_config(cfg: Dict[str, Any], *, source: str) -> None:
    for key in cfg:
        if key not in _CONFIG_KEYS:
            raise pytest.UsageError(
                f"unknown nuiitivet testing option {key!r} in {source}; "
                f"known options: {', '.join(_CONFIG_KEYS)}"
            )
    clock = cfg.get("clock")
    if clock is not None and clock not in _CLOCK_MODES:
        raise pytest.UsageError(
            f"invalid clock={clock!r} in {source}; "
            f"expected one of: {', '.join(_CLOCK_MODES)}"
        )
    isolate = cfg.get("isolate")
    if isolate is not None and not isinstance(isolate, bool):
        raise pytest.UsageError(f"isolate must be a bool in {source}, got {isolate!r}")
    leak_check = cfg.get("leak_check")
    if leak_check is not None and leak_check not in LEAK_CHECK_LEVELS:
        raise pytest.UsageError(
            f"invalid leak_check={leak_check!r} in {source}; "
            f"expected one of: {', '.join(LEAK_CHECK_LEVELS)}"
        )
    callback_errors = cfg.get("callback_errors")
    if callback_errors is not None and callback_errors not in CALLBACK_ERROR_LEVELS:
        raise pytest.UsageError(
            f"invalid callback_errors={callback_errors!r} in {source}; "
            f"expected one of: {', '.join(CALLBACK_ERROR_LEVELS)}"
        )
    wait_timeout = cfg.get("wait_timeout")
    if wait_timeout is not None:
        if isinstance(wait_timeout, bool) or not isinstance(wait_timeout, (int, float)):
            raise pytest.UsageError(
                f"wait_timeout must be a number of seconds in {source}, got {wait_timeout!r}"
            )
        if wait_timeout <= 0:
            raise pytest.UsageError(
                f"wait_timeout must be greater than 0 in {source}, got {wait_timeout!r}"
            )


def _item_config(item: pytest.Item) -> Dict[str, Any]:
    """Merge suite defaults and every ``nuiitivet`` marker, nearest wins.

    ``get_closest_marker`` would silently drop all but the nearest of stacked
    markers — an ignored opt-out — so kwargs merge across the whole stack.
    """
    stored = item.config.stash.get(_DEFAULTS_KEY, None)
    cfg: Dict[str, Any] = dict(stored) if stored else {}
    for marker in reversed(list(item.iter_markers("nuiitivet"))):
        if marker.args:
            raise pytest.UsageError(
                f"@pytest.mark.nuiitivet takes keyword arguments only ({item.nodeid})"
            )
        _validate_config(dict(marker.kwargs), source=f"@pytest.mark.nuiitivet on {item.nodeid}")
        cfg.update(marker.kwargs)
    return cfg


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo) -> Any:
    """Record that the test failed, so teardown checks can stand down.

    A subscription-leak report appended to a test that already failed is noise on
    top of the thing worth reading -- and the first failure is usually why the
    tree never reached the state that would have disposed the subscription. The
    plugin is the only thing that can see the outcome; ``close()`` outside pytest
    has nothing better to consult and keeps reporting.
    """
    outcome = yield
    report = outcome.get_result()
    if report.failed:
        _support._set_test_failed(True)


def _refuse_thread_parallel() -> None:
    if threading.current_thread() is not threading.main_thread():
        pytest.fail(
            "nuiitivet tests cannot run thread-parallel: the framework keeps "
            "process-global state (runtime.clock, pending invalidations, the "
            "theme reader stack), so concurrent tests in one process would "
            "race and corrupt each other. Use pytest-xdist, which parallelises "
            "across worker processes, instead of a thread-based plugin.",
            pytrace=False,
        )


# -- process-global resets -------------------------------------------------
#
# Most inventory entries are mutable containers a test mutates *in place*, so
# saving and restoring the reference isolates nothing — they are cleared at
# both test boundaries. Only the entries a test *rebinds* are saved/restored.


def _clear_mutable_globals() -> None:
    from nuiitivet.animation import animatable
    from nuiitivet.backends.pyglet.ime import macos as macos_ime
    from nuiitivet.common import contained
    from nuiitivet.common.logging_once import _clear_log_once_keys_for_tests
    from nuiitivet.dev import action_overlay, error_overlay
    from nuiitivet.layout import layout_utils
    from nuiitivet.observable.contexts import _batch_context
    from nuiitivet.theme import dependency
    from nuiitivet.widgeting import (
        callbacks,
        idle_work,
        view_model,
        widget_binding,
        widget_builder,
        widget_size_change,
    )

    # A harness left behind by a failing test would otherwise keep receiving the
    # next test's tasks into a registry nobody reads, so idle() there would
    # return against work still in flight -- and the next test's contained
    # callback errors into a queue that is never drained, where they would either
    # vanish or be blamed on the wrong test.
    callbacks._task_observers.clear()
    contained._error_sinks.clear()
    widget_binding._pending_invalidation.clear()
    widget_builder._pending_scope_recompositions.clear()
    widget_builder._pending_rebuilds.clear()
    widget_size_change._pending_size_changes.clear()
    widget_size_change._pending_publishes.clear()
    # A stop, a layout or an idle task left here would run the previous test's widgets in this one.
    view_model._pending_stops.clear()
    layout_utils._pending.clear()
    layout_utils._placed_from_others.clear()
    idle_work._tasks.clear()
    # Its running set holds the previous test's animations, and a clock="real" test reuses it.
    animatable._current_ticker = None
    # Keyed by an id or a view pointer a later window can reuse, and holding the previous test's windows.
    error_overlay._active_banner.clear()
    macos_ime._ptr_to_window.clear()
    macos_ime._ptr_to_win.clear()
    # The markers of a window the previous test still holds.
    action_overlay._registries.clear()
    dependency._reader_stack.clear()
    _batch_context.set(None)
    _clear_log_once_keys_for_tests()


# The hooks and switches a test can set, as (module, attribute).
_REBINDABLE = (
    ("nuiitivet.common.logging_once", "_LOG_ONCE_ENABLED"),
    ("nuiitivet.dev.session", "_current_session"),
    ("nuiitivet.dev.profiling", "_active"),
    ("nuiitivet.common.call_probe", "_probe"),
    ("nuiitivet.widgeting.callbacks", "_handler_task_listener"),
    ("nuiitivet.observable.value", "_write_listener"),
    ("nuiitivet.widgeting.widget_lifecycle", "_mount_listener"),
    ("nuiitivet.widgeting.binding_probe", "_binding_probe"),
    ("nuiitivet.widgeting.widget_builder", "_recomposition_probe"),
    ("nuiitivet.runtime.threading", "_ui_thread_ident"),
    ("nuiitivet.runtime.app", "_current_app_ref"),
    ("nuiitivet.widgeting.frame_clock", "_interval"),
    ("nuiitivet.widgeting.frame_clock", "_started_at"),
    ("nuiitivet.layout.layout_engine", "_CACHE_PROFILE_ENABLED"),
    ("nuiitivet.layout.layout_utils", "_REPLAY"),
    ("nuiitivet.rendering.sizing", "_SIZING_CACHE_PROFILE_ENABLED"),
    # A pair: the fallback list is built from the default family.
    ("nuiitivet.rendering.skia.font", "_USER_DEFAULT_FONT_FAMILY"),
    ("nuiitivet.rendering.skia.font", "_DEFAULT_FALLBACKS_CACHE"),
    ("nuiitivet.dev.editor", "_template"),
)


def _save_rebindable_globals() -> Tuple[Any, ...]:
    return tuple(getattr(importlib.import_module(module), name) for module, name in _REBINDABLE)


def _restore_rebindable_globals(saved: Tuple[Any, ...]) -> None:
    from nuiitivet.dev import profiling

    # Putting the session slot back alone would leave every widget class's paint wrapped.
    if profiling._active is not None and saved[_REBINDABLE.index(("nuiitivet.dev.profiling", "_active"))] is None:
        profiling.stop()
    for (module, name), value in zip(_REBINDABLE, saved):
        setattr(importlib.import_module(module), name, value)


# The registries an app fills at import or startup: neither cleared, which would
# erase what the app registered, nor rebound, so each is saved and put back in place.


class _SavedRegistries(NamedTuple):
    fonts: Dict[str, str]
    cache_clearers: List[Tuple[str, Callable[[], None]]]
    remote_functions: Dict[str, RemoteFunction[Any, Any]]
    server_only: Set[str]
    modules: Dict[str, ModuleType]


def _save_registries() -> _SavedRegistries:
    from nuiitivet.remote import function, scope
    from nuiitivet.rendering.skia import font

    return _SavedRegistries(
        fonts=font._save_font_registry_for_tests(),
        cache_clearers=list(font._EXTRA_CACHE_CLEARERS),
        remote_functions=dict(function._functions),
        server_only=set(scope._server_only),
        modules=dict(sys.modules),
    )


def _imported_during_test(module: str, saved: _SavedRegistries) -> bool:
    """Whether *module* was imported during the test, a first time or afresh, and is still imported.

    Such a module registered its entries at import and does not run again, so
    they stay. An entry from a module imported before the test was added by the
    test's own code.
    """
    loaded = sys.modules.get(module)
    return loaded is not None and loaded is not saved.modules.get(module)


def _restore_registries(saved: _SavedRegistries) -> None:
    from nuiitivet.remote import function, scope
    from nuiitivet.rendering.skia import font

    # First, so a cache the test hooked in is cleared too when it registered a font.
    font._restore_font_registry_for_tests(saved.fonts)
    font._EXTRA_CACHE_CLEARERS[:] = saved.cache_clearers + [
        entry
        for entry in font._EXTRA_CACHE_CLEARERS
        if entry not in saved.cache_clearers and _imported_during_test(entry[0], saved)
    ]
    kept_functions = {
        name: registered
        for name, registered in function._functions.items()
        if _imported_during_test(registered.fn.__module__, saved)
    }
    function._functions.clear()
    function._functions.update(saved.remote_functions)
    function._functions.update(kept_functions)
    kept_server_only = {module for module in scope._server_only if _imported_during_test(module, saved)}
    scope._server_only.clear()
    scope._server_only.update(saved.server_only, kept_server_only)


# -- the per-test fixture --------------------------------------------------


def _cancel_all_on(clock: Any) -> None:
    """Best-effort sweep of a clock we did not install (e.g. _ThreadClock)."""
    cancel_all = getattr(clock, "cancel_all", None)
    if cancel_all is not None:
        cancel_all()


def _format_leftover(leftover: List[PendingCallback]) -> str:
    lines = []
    for cb in leftover:
        kind = "interval" if cb.is_interval else "one-shot"
        state = "due, never fired" if cb.due else "armed, not yet due"
        lines.append(f"  {cb.fn!r} ({kind}, delay={cb.delay}, {state}) scheduled at {cb.site}")
    return "\n".join(lines)


def _close_leaked_harnesses(item: pytest.Item) -> None:
    """Close any harness the test constructed bare and never closed.

    Defensive rather than disciplinary: an unclosed harness leaves its tree
    mounted and subscribed into the next test, and the teardown hooks that later
    checks hang off never run. Closing it silently would hide the omission, so
    it is closed *and* reported -- the same policy an overlay left open gets.
    """
    leaked = _support.open_harnesses()
    if not leaked:
        return
    names = ", ".join(sorted(type(h).__name__ for h in leaked))
    for harness in reversed(leaked):
        try:
            harness.close()
        except Exception:  # pragma: no cover - teardown must not mask the test
            pass
    _support.forget_open_harnesses()
    warnings.warn(
        f"{item.nodeid} ended with {len(leaked)} harness(es) still open ({names}); "
        "closed for you. Use the nuiitivet_app / nuiitivet_mount fixtures, or a "
        "'with' block, so teardown runs even when the test fails.",
        NuiitivetHarnessWarning,
        stacklevel=2,
    )


class _CallbackErrorCheck:
    """The test-wide check that a callback the framework contained fails the test.

    A harness reports what it sees at its actions and its close. This catches
    the rest: a subscriber, a ``Computed`` or a ``ViewModel`` that raised in a
    test with no ``mount()`` and no ``AppHarness``, or outside their lifetime.
    """

    def __init__(self, level: Optional[str]) -> None:
        self._level = resolve_callback_errors(level, source="@pytest.mark.nuiitivet(callback_errors=...)")
        self._sink: Optional[TestSink] = None
        self._unhandled: List[ContainedError] = []

    def start(self) -> None:
        """Listen from here on. After the resets, which drop every sink."""
        if self._level == "off":
            return
        self._sink = TestSink()
        install_sink(self._sink)

    def stop(self) -> None:
        """Stop listening, once every harness of the test has closed and claimed its own."""
        if self._sink is None:
            return
        remove_sink(self._sink)
        self._unhandled = self._sink.unhandled()
        self._sink = None

    def report(self) -> None:
        """Raise the first failure, or warn: after the test's state is put back."""
        report_at_teardown(self._unhandled, level=self._level, demote=_support._test_already_failed())


@pytest.fixture(autouse=True)
def _nuiitivet_test_env(request: pytest.FixtureRequest) -> Iterator[Optional[HarnessClock]]:
    """Install the harness clock and reset process-global state per test."""
    cfg = _item_config(request.node)
    clock_mode = cfg.get("clock", "harness")
    isolate = cfg.get("isolate", True)
    callback_errors = _CallbackErrorCheck(cfg.get("callback_errors"))

    # First, before this test's harnesses listen: work of an earlier test reports to none of them.
    mark_boundary()
    _support._set_clock_opted_out(clock_mode == "real")
    _support._set_wait_timeout(cfg.get("wait_timeout"))
    _support._set_leak_check(cfg.get("leak_check"))
    _support._set_callback_errors(cfg.get("callback_errors"))
    _support._set_test_failed(False)

    if not isolate and clock_mode == "real":
        callback_errors.start()
        try:
            try:
                yield None  # fully opted out
            finally:
                try:
                    # Opting out keeps the globals and the clock, not a harness the test left mounted.
                    _close_leaked_harnesses(request.node)
                finally:
                    callback_errors.stop()
        finally:
            _support._set_clock_opted_out(False)
            _support._set_wait_timeout(None)
            _support._set_leak_check(None)
            _support._set_callback_errors(None)
            callback_errors.report()
        return

    _refuse_thread_parallel()

    from nuiitivet.observable.runtime import get_clock, set_clock

    previous = get_clock()
    # Timers armed before the test (import time, an earlier opted-out test)
    # must not fire into this one.
    _cancel_all_on(previous)

    harness: Optional[HarnessClock] = None
    if clock_mode != "real":
        harness = HarnessClock()
        set_clock(harness)

    saved = _save_rebindable_globals() if isolate else None
    saved_registries = _save_registries() if isolate else None
    if isolate:
        _clear_mutable_globals()
    callback_errors.start()

    strict_failure: Optional[str] = None
    try:
        # Around the *whole* test, not around each harness: a widget subscribes in
        # its constructor -- Toggleable.__init__ is the in-tree example -- which
        # has already run by the time mount(widget) sees it. Arming this from the
        # harness would be too late for the framework's most common leak site.
        #
        # Function-scoped autouse fixtures are set up before the test's own
        # fixtures, so a widget built in a fixture is covered too; one built in a
        # module- or session-scoped fixture is not, and is out of the check's
        # reach by construction.
        with track_subscriptions():
            try:
                yield harness
            finally:
                # Inside the tracking block, so a harness the test forgot to
                # close still gets its leak check rather than silently skipping
                # it against a registry that has already been torn down. The
                # fixture-owned harnesses closed before this point are inside it
                # already: their finalizers run while this generator is still
                # suspended at the yield.
                try:
                    _close_leaked_harnesses(request.node)
                finally:
                    callback_errors.stop()
    finally:
        try:
            _support._set_clock_opted_out(False)
            _support._set_wait_timeout(None)
            _support._set_leak_check(None)
            _support._set_callback_errors(None)
            if isolate and saved is not None:
                _clear_mutable_globals()
                if saved_registries is not None:
                    _restore_registries(saved_registries)
                _restore_rebindable_globals(saved)
            if harness is not None:
                set_clock(previous)
                leftover = harness.cancel_all()
                if clock_mode == "strict" and leftover:
                    strict_failure = (
                        "clock=\"strict\": callbacks were armed and never fired "
                        "(explicit unschedule exempts them):\n" + _format_leftover(leftover)
                    )
                else:
                    due = [cb for cb in leftover if cb.due]
                    if due:
                        warnings.warn(
                            "test ended with clock callbacks due and unpumped, so a "
                            "timed effect may have been asserted absent without "
                            "firing:\n" + _format_leftover(due) + "\n"
                            "Fire them before the assertion: nuiitivet_clock.pump() "
                            "once the delay has passed, settle() on a harness for a "
                            "worker thread's write, or 'await app.wait_for(...)'. "
                            'Mark the test clock="strict" to fail it instead.',
                            NuiitivetClockWarning,
                            stacklevel=2,
                        )
            else:
                _cancel_all_on(get_clock())
        finally:
            # Last, once the test's state is put back, and even when putting it back raised.
            try:
                callback_errors.report()
            finally:
                if strict_failure is not None:
                    pytest.fail(strict_failure, pytrace=False)


# -- the async test runner -------------------------------------------------
#
# The harness owns the event loop, so pytest-asyncio is not a dependency.
# Deferring must be conditional on the plugin actually being present: standing
# aside for a marker whose plugin is absent defers to nobody, and the test is
# then silently skipped — the failure class this hook exists to remove.


def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> Optional[bool]:
    """Run coroutine test functions on a fresh event loop."""
    testfunction = pyfuncitem.obj
    if not inspect.iscoroutinefunction(testfunction):
        return None
    pluginmanager = pyfuncitem.config.pluginmanager
    for plugin_name in _ASYNC_PLUGINS:
        if pyfuncitem.get_closest_marker(plugin_name) and pluginmanager.hasplugin(plugin_name):
            return None  # the marked-for plugin is installed; its test, its loop
    testargs = {name: pyfuncitem.funcargs[name] for name in pyfuncitem._fixtureinfo.argnames}
    _run_on_fresh_loop(testfunction(**testargs))
    return True


def _run_on_fresh_loop(coro: Coroutine[Any, Any, object]) -> None:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        try:
            loop.run_until_complete(coro)
            # Here, and not in AppHarness.close(): fixture finalizers run in the
            # teardown phase, which is after this loop is closed, so that is too
            # late to see -- let alone wait on -- a task.
            _warn_unobserved_tasks()
        finally:
            _cancel_leftover_tasks(loop)
            loop.run_until_complete(loop.shutdown_asyncgens())
    finally:
        asyncio.set_event_loop(None)
        loop.close()


def _warn_unobserved_tasks() -> None:
    """Report async work the test started and never awaited.

    Only what the test never *watched*: a handler parked on a dialog the test
    then asserted was open is an app at rest, and reporting it would punish the
    normal case. What is left was started by an action and abandoned -- where a
    positive assertion would have failed loudly, but
    ``assert app.query(key="error") is None`` passes for the wrong reason.
    """
    outstanding = _support.unobserved_in_flight()
    if not outstanding:
        return
    listed = "\n".join(f"  {description}" for description in outstanding)
    warnings.warn(
        f"test ended with {len(outstanding)} async task(s) started and never "
        "awaited, so anything they would have changed was asserted absent:\n"
        f"{listed}\n"
        "Add 'await app.idle()' after the action, or 'await app.wait_for(...)' "
        "if a delay is involved.",
        NuiitivetPendingWorkWarning,
        stacklevel=2,
    )


def _cancel_leftover_tasks(loop: asyncio.AbstractEventLoop) -> None:
    """A task still pending when the loop closes warns outside any test."""
    leftover = asyncio.all_tasks(loop)
    for task in leftover:
        task.cancel()
    if leftover:
        loop.run_until_complete(asyncio.gather(*leftover, return_exceptions=True))


@pytest.fixture
def nuiitivet_clock(_nuiitivet_test_env: Optional[HarnessClock]) -> HarnessClock:
    """The :class:`~nuiitivet.testing.HarnessClock` the plugin installed for this test.

    Fails the test under ``@pytest.mark.nuiitivet(clock="real")``, which installs none.
    """
    if _nuiitivet_test_env is None:
        pytest.fail(
            'nuiitivet_clock requires the harness clock, but this test opted '
            'out with @pytest.mark.nuiitivet(clock="real"). Drop the marker to '
            "pump the harness clock, or read the installed clock with "
            "nv.Clocks.get().",
            pytrace=False,
        )
    return _nuiitivet_test_env


# -- the harness fixtures --------------------------------------------------
#
# Factories, not plain fixtures: a harness needs the widget under test, and a
# fixture cannot know it. What they buy over a bare `with` block is that the
# close happens on the failure path too, and at a point the test cannot skip --
# which is what every later check hanging off teardown depends on.


@pytest.fixture
def nuiitivet_app() -> Iterator[Any]:
    """Build :class:`~nuiitivet.testing.AppHarness` instances that close when the test ends, failed or not.

    The factory takes what ``AppHarness`` takes. ``size`` is required::

        def test_counter(nuiitivet_app):
            screen = CounterScreen()
            app = nuiitivet_app(screen, size=(800, 600))
            app.click(key="increment")
            assert screen.count.value == 1
    """
    from nuiitivet.testing.harness import AppHarness

    built: List[Any] = []

    def factory(content: Any, **kwargs: Any) -> Any:
        harness = AppHarness(content, **kwargs)
        built.append(harness)
        return harness

    try:
        yield factory
    finally:
        for harness in reversed(built):
            harness.close()


@pytest.fixture
def nuiitivet_mount() -> Iterator[Any]:
    """Build :func:`~nuiitivet.testing.mount` hosts that close when the test ends, failed or not.

    The factory takes what ``mount()`` takes::

        def test_card(nuiitivet_mount):
            card = Card(title="hello")
            host = nuiitivet_mount(card)
            host.layout(400, 200)
    """
    from nuiitivet.testing.mount import mount as _mount

    built: List[Any] = []

    def factory(widget: Any, **kwargs: Any) -> Any:
        host = _mount(widget, **kwargs)
        built.append(host)
        return host

    try:
        yield factory
    finally:
        for host in reversed(built):
            host.close()
