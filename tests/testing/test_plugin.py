"""Plugin behaviour tests, run through pytester sub-sessions.

The plugin is registered by the ``pytest11`` entry point, so every inner
``runpytest_inprocess`` session picks it up the same way a user's suite does.
"""

import threading

import pytest

from nuiitivet.testing.plugin import _refuse_thread_parallel


def test_harness_clock_installed_by_default(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        from nuiitivet.observable.runtime import get_clock
        from nuiitivet.testing import HarnessClock

        def test_clock():
            assert isinstance(get_clock(), HarnessClock)
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=1)


def test_mutable_global_leak_is_cleared_between_tests(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        from nuiitivet.theme import dependency

        def test_leaks():
            dependency._reader_stack.append(object())

        def test_next_starts_clean():
            assert dependency._reader_stack == []
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=2)


def test_frame_queues_are_cleared_between_tests(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import weakref

        from nuiitivet.layout import layout_utils
        from nuiitivet.widgeting import idle_work, view_model, widget_size_change

        class _Alive:
            pass

        KEPT = _Alive()

        def test_leaves_work_queued():
            view_model._pending_stops.append(lambda: None)
            widget_size_change._pending_publishes[1] = (lambda: None, False)
            layout_utils._pending.append(weakref.ref(KEPT))
            layout_utils.watch_placement_inputs(KEPT)
            idle_work._tasks.append(lambda deadline: False)

        def test_next_starts_clean():
            assert view_model._pending_stops == []
            assert widget_size_change._pending_publishes == {}
            assert list(layout_utils._pending) == []
            assert list(layout_utils._placed_from_others) == []
            assert idle_work._tasks == []
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=2)


def test_frame_ticker_is_dropped_between_tests(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import pytest

        from nuiitivet.animation import animatable

        pytestmark = pytest.mark.nuiitivet(clock="real")

        def test_leaves_an_animation_running():
            animatable._ticker_for_current_clock()._running[object()] = None

        def test_next_starts_clean():
            assert animatable._ticker_for_current_clock()._running == {}
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=2)


def test_window_registries_are_cleared_between_tests(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        from nuiitivet.backends.pyglet.ime import macos
        from nuiitivet.dev import action_overlay, error_overlay

        class _Window:
            pass

        KEPT = _Window()

        def test_leaves_a_window_registered():
            error_overlay._active_banner[id(KEPT)] = (object(), object())
            action_overlay._registry(KEPT)
            macos._register_view(12345, object(), KEPT)

        def test_next_starts_clean():
            assert error_overlay._active_banner == {}
            assert action_overlay._registries == {}
            assert macos._ptr_to_window == {}
            assert macos._ptr_to_win == {}
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=2)


def test_a_profiling_run_a_test_left_on_unwraps_paint_after_it(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        from nuiitivet.dev import profiling
        from nuiitivet.widgets.text import TextBase

        def test_starts_and_never_stops():
            profiling.start()
            assert getattr(TextBase.__dict__["paint"], profiling._PAINT_WRAPPER_ATTR, False)

        def test_next_paints_unwrapped():
            assert profiling._active is None
            assert not getattr(TextBase.__dict__["paint"], profiling._PAINT_WRAPPER_ATTR, False)
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=2)


def test_rebound_slots_are_restored_after_a_test(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        from nuiitivet.common import call_probe
        from nuiitivet.dev import profiling
        from nuiitivet.layout import layout_utils
        from nuiitivet.observable import value
        from nuiitivet.widgeting import binding_probe, callbacks, widget_builder, widget_lifecycle

        def test_rebinds():
            callbacks._handler_task_listener = lambda task, kind, fn: None
            call_probe._probe = object()
            profiling._active = object()
            value._write_listener = lambda state: None
            widget_lifecycle._mount_listener = lambda widget: None
            binding_probe._binding_probe = lambda widget: None
            widget_builder._recomposition_probe = lambda widget, count: None
            layout_utils._REPLAY = False

        def test_next_sees_the_defaults():
            assert callbacks._handler_task_listener is None
            assert call_probe._probe is None
            assert profiling._active is None
            assert value._write_listener is None
            assert widget_lifecycle._mount_listener is None
            assert binding_probe._binding_probe is None
            assert widget_builder._recomposition_probe is None
            assert layout_utils._REPLAY is True
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=2)


def test_switches_set_through_their_functions_are_restored_after_a_test(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import weakref

        from nuiitivet.dev import editor
        from nuiitivet.layout import layout_engine
        from nuiitivet.rendering import sizing
        from nuiitivet.rendering.skia import font
        from nuiitivet.runtime import app
        from nuiitivet.runtime import threading as nv_threading
        from nuiitivet.widgeting import frame_clock

        class _App:
            pass

        KEPT = _App()
        BEFORE = (
            nv_threading._ui_thread_ident,
            app.current_app(),
            frame_clock.frame_interval(),
            frame_clock.frame_started_at(),
            layout_engine._CACHE_PROFILE_ENABLED,
            sizing._SIZING_CACHE_PROFILE_ENABLED,
            font._USER_DEFAULT_FONT_FAMILY,
            editor._template,
        )

        def test_sets_them():
            nv_threading.set_ui_thread(-1)
            app._current_app_ref = weakref.ref(KEPT)
            frame_clock.set_frame_interval(0.5)
            frame_clock.begin_frame(1.0)
            layout_engine.enable_layout_cache_profiling(True)
            sizing.enable_sizing_cache_profiling(True)
            font.set_default_font_family("Left Behind")
            font.get_default_font_fallbacks()
            editor.configure("vscode")

        def test_next_sees_them_as_before():
            assert (
                nv_threading._ui_thread_ident,
                app.current_app(),
                frame_clock.frame_interval(),
                frame_clock.frame_started_at(),
                layout_engine._CACHE_PROFILE_ENABLED,
                sizing._SIZING_CACHE_PROFILE_ENABLED,
                font._USER_DEFAULT_FONT_FAMILY,
                editor._template,
            ) == BEFORE
            assert "Left Behind" not in font.get_default_font_fallbacks()
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=2)


def test_fonts_registered_in_a_test_are_dropped_after_it(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        from pathlib import Path

        from nuiitivet.material import icon
        from nuiitivet.rendering.fonts import Fonts
        from nuiitivet.rendering.skia import font

        SYMBOLS = Path(icon.__file__).parent / "symbols"
        AT_IMPORT = str(SYMBOLS / "MaterialIcons-Regular.ttf")
        Fonts.register(AT_IMPORT, "Registered At Import")

        LOADED = []

        def test_registers_fonts():
            Fonts.register(str(SYMBOLS / "MaterialIcons-Regular.ttf"), "Brand")
            Fonts.register(str(SYMBOLS / "MaterialIconsRound-Regular.otf"), "Registered At Import")
            typeface = font.get_typeface(family_candidates=("Brand",), fallback_to_default=False)
            assert typeface is not None
            LOADED.append(typeface)
            icon._RESOURCE_TYPEFACE_CACHE["left by the test"] = None

        def test_next_sees_the_fonts_registered_at_import_only():
            assert font._FONT_REGISTRY.get("Registered At Import") == AT_IMPORT
            assert "Brand" not in font._FONT_REGISTRY
            assert font.get_typeface(family_candidates=("Brand",), fallback_to_default=False) is not LOADED[0]
            assert "left by the test" not in icon._RESOURCE_TYPEFACE_CACHE
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=2)


def test_remote_functions_and_cache_clearers_a_test_registers_are_dropped_after_it(pytester: pytest.Pytester):
    registers_at_import = """
        from nuiitivet.remote.function import server
        from nuiitivet.remote.worker import worker
        from nuiitivet.rendering.skia.font import register_typeface_cache_clearer

        @server
        def on_server(text: str) -> str:
            return text

        @worker
        def on_worker(text: str) -> str:
            return text

        CACHE = {}

        register_typeface_cache_clearer(CACHE.clear)
        """
    backend = """
        from nuiitivet.remote.scope import server_only

        server_only()
        """
    pytester.makepyfile(
        early=registers_at_import,
        early_backend=backend,
        late=registers_at_import,
        late_backend=backend,
        gone=registers_at_import,
        again=registers_at_import,
        test_registries="""
        import importlib
        import sys
        from pathlib import Path

        import again
        import early
        import early_backend
        from nuiitivet.material import icon
        from nuiitivet.remote.function import lookup, server
        from nuiitivet.remote.scope import is_server_only, server_only
        from nuiitivet.rendering.fonts import Fonts
        from nuiitivet.rendering.skia import font

        CLEARED = []
        GONE = []

        def shout(text: str) -> str:
            return text

        def clear_in_test():
            CLEARED.append("cleared")

        def clearers():
            return [clearer for _module, clearer in font._EXTRA_CACHE_CLEARERS]

        def test_registers_them():
            # Imported here and kept imported: their registrations stay.
            importlib.import_module("late")
            importlib.import_module("late_backend")
            del sys.modules["again"]
            importlib.import_module("again")
            # Imported here and unloaded: its registrations go.
            GONE.append(importlib.import_module("gone"))
            del sys.modules["gone"]
            # Made by the test's own code: they go.
            server(shout)
            server_only()
            font.register_typeface_cache_clearer(clear_in_test)
            Fonts.register(str(Path(icon.__file__).parent / "symbols" / "MaterialIcons-Regular.ttf"), "Brand")
            assert lookup("gone.on_server") is not None
            assert lookup("test_registries.shout") is not None
            assert is_server_only("test_registries")

        def test_next_keeps_only_what_a_loaded_module_registered_at_import():
            for name in ("early", "late", "again"):
                module = sys.modules[name]
                assert lookup(name + ".on_server").fn is module.on_server.__wrapped__
                assert lookup(name + ".on_worker").fn is module.on_worker.__wrapped__
                assert module.CACHE.clear in clearers()
            assert is_server_only("early_backend")
            assert is_server_only("late_backend")
            assert lookup("gone.on_server") is None
            assert lookup("gone.on_worker") is None
            assert GONE[0].CACHE.clear not in clearers()
            assert lookup("test_registries.shout") is None
            assert not is_server_only("test_registries")
            assert clear_in_test not in clearers()
            # The test's font went, and the cache the test hooked in went with it.
            assert CLEARED == ["cleared"]
        """,
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=2)


def test_armed_timer_is_swept_between_tests(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        from nuiitivet.observable.runtime import get_clock

        def test_arms_and_forgets():
            get_clock().schedule_once(lambda dt: None, 60.0)

        def test_next_starts_clean(nuiitivet_clock):
            assert nuiitivet_clock.pending() == []
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=2)


def test_harness_clock_fixture_pumps(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        from nuiitivet.observable.runtime import get_clock

        def test_pump(nuiitivet_clock):
            fired = []
            get_clock().schedule_once(fired.append, 0)
            assert nuiitivet_clock.pump_immediate() == 1
            assert fired == [0.0]
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=1)


# These outer tests opt out of the harness clock: the inner session's
# clock="real" keeps whatever is installed when it runs, which would otherwise
# be the *outer* test's HarnessClock.
@pytest.mark.nuiitivet(clock="real")
def test_clock_real_opt_out(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import pytest
        from nuiitivet.observable.runtime import get_clock
        from nuiitivet.testing import HarnessClock

        @pytest.mark.nuiitivet(clock="real")
        def test_real_clock():
            assert not isinstance(get_clock(), HarnessClock)
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=1)


@pytest.mark.nuiitivet(clock="real")
def test_stacked_markers_merge_kwargs(pytester: pytest.Pytester):
    # Both markers must take effect: clock="real" from one, isolate=False from
    # the other. If isolate=False were dropped, the fixture would restore
    # _LOG_ONCE_ENABLED at teardown and the second test would see True.
    pytester.makepyfile(
        """
        import pytest
        from nuiitivet.common import logging_once
        from nuiitivet.observable.runtime import get_clock
        from nuiitivet.testing import HarnessClock

        @pytest.mark.nuiitivet(isolate=False)
        @pytest.mark.nuiitivet(clock="real")
        def test_fully_opted_out():
            assert not isinstance(get_clock(), HarnessClock)
            logging_once._LOG_ONCE_ENABLED = False

        def test_sees_the_leak():
            assert logging_once._LOG_ONCE_ENABLED is False
            logging_once._LOG_ONCE_ENABLED = True
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=2)


def test_unknown_marker_key_errors(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import pytest

        @pytest.mark.nuiitivet(bogus=True)
        def test_x():
            pass
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(errors=1)
    result.stdout.fnmatch_lines(["*unknown nuiitivet testing option*bogus*"])


def test_strict_fails_on_armed_never_fired(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import pytest
        from nuiitivet.observable.runtime import get_clock

        @pytest.mark.nuiitivet(clock="strict")
        def test_arms_and_forgets():
            get_clock().schedule_once(lambda dt: None, 0.3)
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=1, errors=1)
    result.stdout.fnmatch_lines(['*clock="strict"*armed and never fired*'])


def test_strict_exempts_explicit_unschedule(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import pytest
        from nuiitivet.observable.runtime import get_clock

        @pytest.mark.nuiitivet(clock="strict")
        def test_debounce_style_rearm():
            def cb(dt):
                pass
            get_clock().schedule_once(cb, 0.3)
            get_clock().unschedule(cb)
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=1, errors=0)


def test_strict_passes_when_pumped(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import time
        import pytest

        @pytest.mark.nuiitivet(clock="strict")
        def test_fires(nuiitivet_clock):
            fired = []
            nuiitivet_clock.schedule_once(fired.append, 0.01)
            time.sleep(0.02)
            nuiitivet_clock.pump()
            assert fired
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=1, errors=0)


def test_teardown_warns_about_due_unpumped_callbacks(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import time
        from nuiitivet.observable.runtime import get_clock

        def test_slow_enough_for_the_delay_to_elapse():
            get_clock().schedule_once(lambda dt: None, 0.01)
            time.sleep(0.02)
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=1, warnings=1)
    result.stdout.fnmatch_lines(["*NuiitivetClockWarning*", "*Fire them before the assertion*"])


def test_harness_clock_fixture_refuses_real_clock(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import pytest

        @pytest.mark.nuiitivet(clock="real")
        def test_x(nuiitivet_clock):
            pass
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(errors=1)
    result.stdout.fnmatch_lines(["*nuiitivet_clock requires the harness clock*Drop the marker*"])


@pytest.mark.nuiitivet(clock="real")
def test_pyproject_defaults_apply_and_marker_overrides(pytester: pytest.Pytester):
    pytester.makepyprojecttoml(
        """
        [tool.pytest.ini_options]

        [tool.nuiitivet.testing]
        clock = "real"
        """
    )
    pytester.makepyfile(
        """
        import pytest
        from nuiitivet.observable.runtime import get_clock
        from nuiitivet.testing import HarnessClock

        def test_suite_default_is_real():
            assert not isinstance(get_clock(), HarnessClock)

        @pytest.mark.nuiitivet(clock="harness")
        def test_marker_overrides_default():
            assert isinstance(get_clock(), HarnessClock)
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=2)


def test_pyproject_unknown_key_is_a_usage_error(pytester: pytest.Pytester):
    pytester.makepyprojecttoml(
        """
        [tool.pytest.ini_options]

        [tool.nuiitivet.testing]
        bogus = 1
        """
    )
    pytester.makepyfile(
        """
        def test_x():
            pass
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines(["*unknown nuiitivet testing option*bogus*"])


# -- the async test runner -------------------------------------------------
#
# Three configurations matter: pytest-asyncio absent (the runner runs the
# test), strict mode, and auto mode (pytest-asyncio runs it). The absent
# configuration is simulated with ``-p no:asyncio`` / ``-p no:anyio``; the
# installed ones run in a subprocess so the inner pytest-asyncio session
# cannot share state with the outer one.


def test_bare_async_test_runs_without_asyncio_plugins(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import asyncio

        async def test_bare():
            await asyncio.sleep(0)
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio", "-p", "no:anyio")
    result.assert_outcomes(passed=1)


def test_async_failure_is_reported_not_skipped(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        async def test_fails():
            assert False
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio", "-p", "no:anyio")
    result.assert_outcomes(failed=1)


def test_async_test_receives_fixtures(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        from nuiitivet.testing import HarnessClock

        async def test_with_fixture(nuiitivet_clock):
            assert isinstance(nuiitivet_clock, HarnessClock)
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio", "-p", "no:anyio")
    result.assert_outcomes(passed=1)


def test_orphaned_asyncio_marker_still_runs(pytester: pytest.Pytester):
    # --strict-markers also proves the plugin registers the orphaned marker.
    pytester.makepyfile(
        """
        import asyncio
        import pytest

        @pytest.mark.asyncio
        async def test_orphaned():
            await asyncio.sleep(0)
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio", "-p", "no:anyio", "--strict-markers")
    result.assert_outcomes(passed=1)


def test_orphaned_anyio_marker_still_runs(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import asyncio
        import pytest

        @pytest.mark.anyio
        async def test_orphaned():
            await asyncio.sleep(0)
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio", "-p", "no:anyio", "--strict-markers")
    result.assert_outcomes(passed=1)


def test_leftover_tasks_are_cancelled_before_loop_close(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import asyncio

        async def test_leaves_a_task_behind():
            async def linger():
                await asyncio.sleep(60)
            asyncio.get_running_loop().create_task(linger())
        """
    )
    result = pytester.runpytest_subprocess("-p", "no:asyncio", "-p", "no:anyio")
    result.assert_outcomes(passed=1)
    result.stdout.no_fnmatch_line("*Task was destroyed but it is pending*")
    result.stderr.no_fnmatch_line("*Task was destroyed but it is pending*")


def test_defers_to_pytest_asyncio_strict_mode(pytester: pytest.Pytester):
    pytest.importorskip("pytest_asyncio")
    pytester.makepyfile(
        """
        import asyncio
        import pytest

        @pytest.mark.asyncio
        async def test_marked():
            await asyncio.sleep(0)
        """
    )
    result = pytester.runpytest_subprocess("-o", "asyncio_mode=strict")
    result.assert_outcomes(passed=1)


def test_defers_to_pytest_asyncio_auto_mode(pytester: pytest.Pytester):
    pytest.importorskip("pytest_asyncio")
    pytester.makepyfile(
        """
        import asyncio

        async def test_unmarked():
            await asyncio.sleep(0)
        """
    )
    result = pytester.runpytest_subprocess("-o", "asyncio_mode=auto")
    result.assert_outcomes(passed=1)


def test_runner_takes_unmarked_async_in_strict_mode(pytester: pytest.Pytester):
    # In strict mode pytest-asyncio only runs *marked* tests; before this
    # runner an unmarked async test was collected and silently skipped.
    pytest.importorskip("pytest_asyncio")
    pytester.makepyfile(
        """
        import asyncio

        async def test_unmarked():
            await asyncio.sleep(0)
        """
    )
    result = pytester.runpytest_subprocess("-o", "asyncio_mode=strict")
    result.assert_outcomes(passed=1)


def test_defers_to_anyio(pytester: pytest.Pytester):
    pytest.importorskip("anyio")
    pytester.makepyfile(
        """
        import asyncio
        import pytest

        @pytest.mark.anyio
        async def test_marked():
            await asyncio.sleep(0)
        """
    )
    result = pytester.runpytest_subprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=1)


def test_refuses_non_main_thread():
    outcome = {}

    def run():
        try:
            _refuse_thread_parallel()
            outcome["raised"] = False
        except BaseException as exc:  # pytest.fail raises a BaseException subclass
            outcome["raised"] = True
            outcome["message"] = str(exc)

    thread = threading.Thread(target=run)
    thread.start()
    thread.join()

    assert outcome["raised"] is True
    assert "thread-parallel" in outcome["message"]


def test_accepts_the_main_thread():
    _refuse_thread_parallel()  # must not raise


# -- the harness fixtures --------------------------------------------------


def test_nuiitivet_app_fixture_closes_what_it_handed_out(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import nuiitivet.material as nv

        held = {}

        def test_builds(nuiitivet_app):
            screen = nv.Text("hello", key="greeting")
            app = nuiitivet_app(screen, size=(200, 100))
            assert app.get(key="greeting").text == "hello"
            held["screen"] = screen

        def test_the_previous_screen_was_unmounted():
            assert held["screen"]._unmounted is True
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=2)


def test_nuiitivet_mount_fixture_closes_what_it_handed_out(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import nuiitivet.material as nv

        held = {}

        def test_builds(nuiitivet_mount):
            widget = nv.Text("hello", key="greeting")
            host = nuiitivet_mount(widget)
            host.layout(200, 100)
            assert host.get(key="greeting").text == "hello"
            held["widget"] = widget

        def test_the_previous_widget_was_unmounted():
            assert held["widget"]._unmounted is True
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=2)


def test_a_harness_left_open_is_closed_and_reported(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import nuiitivet.material as nv
        from nuiitivet.testing import AppHarness

        held = {}

        def test_forgets_to_close():
            screen = nv.Text("hello", key="greeting")
            held["screen"] = screen
            AppHarness(screen, size=(200, 100))   # never closed

        def test_it_was_closed_anyway():
            assert held["screen"]._unmounted is True
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio", "-W", "default")
    result.assert_outcomes(passed=2, warnings=1)
    result.stdout.fnmatch_lines(["*ended with 1 harness(es) still open*"])


def test_a_host_left_open_by_a_fully_opted_out_test_is_closed_and_reported(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import pytest
        from nuiitivet.layout.column import Column
        from nuiitivet.testing import mount

        held = {}

        @pytest.mark.nuiitivet(isolate=False, clock="real")
        def test_forgets_to_close():
            widget = Column([])
            held["widget"] = widget
            mount(widget)   # never closed

        def test_it_was_closed_anyway():
            assert held["widget"]._unmounted is True
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio", "-W", "default")
    result.assert_outcomes(passed=2, warnings=1)
    result.stdout.fnmatch_lines(["*ended with 1 harness(es) still open*"])


def test_a_harness_the_test_closed_itself_is_not_reported(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import nuiitivet.material as nv
        from nuiitivet.testing import AppHarness

        def test_closes_properly():
            screen = nv.Text("hello", key="greeting")
            with AppHarness(screen, size=(200, 100)) as app:
                assert app.get(key="greeting").text == "hello"
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio", "-W", "default")
    result.assert_outcomes(passed=1, warnings=0)


# -- leak_check ------------------------------------------------------------


_LEAKY_MODULE = """
    from nuiitivet.observable.value import _StateValue
    from nuiitivet.testing import mount
    from nuiitivet.widgeting.widget import Widget

    class Leaky(Widget):
        def __init__(self, source):
            super().__init__()
            self._source = source

        def on_mount(self):
            super().on_mount()
            self._source.subscribe(lambda value: self._noop(value))

        def _noop(self, value):
            pass

    def test_leaks():
        with mount(Leaky(_StateValue(0))) as host:
            host.layout(100, 100)
"""


def test_leak_check_defaults_to_error(pytester: pytest.Pytester):
    """A `with` block closes inside the test body, so the report is a failure."""
    pytester.makepyfile(_LEAKY_MODULE)
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*never disposed*"])


def test_a_fixture_managed_leak_is_reported_at_teardown(pytester: pytest.Pytester):
    """The fixture closes after the call phase, so the report is a teardown error."""
    pytester.makepyfile(
        _LEAKY_MODULE.replace(
            """    def test_leaks():
        with mount(Leaky(_StateValue(0))) as host:
            host.layout(100, 100)""",
            """    def test_leaks(nuiitivet_mount):
        host = nuiitivet_mount(Leaky(_StateValue(0)))
        host.layout(100, 100)""",
        )
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=1, errors=1)
    result.stdout.fnmatch_lines(["*never disposed*"])


def test_leak_check_suite_default_is_read_from_pyproject(pytester: pytest.Pytester):
    pytester.makepyfile(_LEAKY_MODULE)
    pytester.makepyprojecttoml(
        """
        [tool.nuiitivet.testing]
        leak_check = "off"
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=1, errors=0)


def test_invalid_leak_check_errors(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import pytest

        @pytest.mark.nuiitivet(leak_check="loud")
        def test_x():
            pass
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(errors=1)
    result.stdout.fnmatch_lines(["*invalid leak_check*loud*"])


def test_a_test_that_already_failed_gets_no_leak_report(pytester: pytest.Pytester):
    """The first failure is usually why the tree never reached teardown intact.

    Appending a leak report to it buries the thing worth reading, so the check
    stands down -- and the test still fails, once, for its own reason.
    """
    pytester.makepyfile(
        _LEAKY_MODULE.replace(
            "            host.layout(100, 100)",
            "            host.layout(100, 100)\n            assert False, 'the real failure'",
        )
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(failed=1, errors=0)
    result.stdout.fnmatch_lines(["*the real failure*"])
    assert "never disposed" not in result.stdout.str()


def test_a_failed_test_gets_no_leak_report_from_its_fixture(pytester: pytest.Pytester):
    """The same suppression on the other path, where only the plugin can see it.

    A fixture-managed harness closes in the teardown phase, after the outcome
    exists -- so this is what `pytest_runtest_makereport` is for, and it is a
    different code path from the `with` block's own unwinding check.
    """
    pytester.makepyfile(
        _LEAKY_MODULE.replace(
            """    def test_leaks():
        with mount(Leaky(_StateValue(0))) as host:
            host.layout(100, 100)""",
            """    def test_leaks(nuiitivet_mount):
        host = nuiitivet_mount(Leaky(_StateValue(0)))
        host.layout(100, 100)
        assert False, "the real failure\"""",
        )
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(failed=1, errors=0)
    result.stdout.fnmatch_lines(["*the real failure*"])
    assert "never disposed" not in result.stdout.str()


# -- a callback error in a test with no harness --------------------------------

_RAISING_SUBSCRIBER = """
    import pytest
    import nuiitivet.material as nv

    def _show(count: int) -> None:
        raise ValueError("the subscriber broke")

    {marker}
    def test_subscriber():
        count = nv.State(0)
        count.subscribe(_show)
        count.value = 1
        {after}
"""


def _raising_subscriber(marker: str = "", after: str = "pass") -> str:
    return _RAISING_SUBSCRIBER.format(marker=marker, after=after)


def test_a_subscriber_that_raised_with_no_harness_fails_at_teardown(pytester: pytest.Pytester):
    pytester.makepyfile(_raising_subscriber())
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=1, errors=1)
    result.stdout.fnmatch_lines(["*ValueError: the subscriber broke*", '*callback_errors="off"*'])


def test_warn_turns_the_teardown_failure_into_a_warning(pytester: pytest.Pytester):
    pytester.makepyfile(_raising_subscriber('@pytest.mark.nuiitivet(callback_errors="warn")'))
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=1, errors=0, warnings=1)
    result.stdout.fnmatch_lines(["*ContainedCallbackWarning*", "*the subscriber broke*"])


def test_off_lets_a_raising_subscriber_pass_quietly(pytester: pytest.Pytester):
    pytester.makepyfile(_raising_subscriber('@pytest.mark.nuiitivet(callback_errors="off")'))
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=1, errors=0, warnings=0)


def test_the_suite_default_applies_to_the_test_wide_check(pytester: pytest.Pytester):
    pytester.makepyprojecttoml(
        """
        [tool.nuiitivet.testing]
        callback_errors = "off"
        """
    )
    pytester.makepyfile(_raising_subscriber())
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=1, errors=0)


def test_a_test_that_already_failed_gets_the_subscriber_error_as_a_warning(pytester: pytest.Pytester):
    pytester.makepyfile(_raising_subscriber(after="assert False, 'the real failure'"))
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(failed=1, errors=0, warnings=1)
    result.stdout.fnmatch_lines(["*the real failure*", "*ContainedCallbackWarning*", "*the subscriber broke*"])


def test_an_error_a_harness_raised_at_its_action_is_not_reported_again(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import pytest
        import nuiitivet.material as nv

        def _boom() -> None:
            raise ValueError("the handler broke")

        def test_click(nuiitivet_app):
            app = nuiitivet_app(nv.Button("Go", on_click=_boom, key="go"), size=(200, 100))
            with pytest.raises(ValueError, match="the handler broke"):
                app.click(key="go")
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=1, errors=0, warnings=0)


def test_a_strict_clock_failure_still_comes_with_the_callback_error(pytester: pytest.Pytester):
    pytester.makepyfile(
        _raising_subscriber(
            '@pytest.mark.nuiitivet(clock="strict")',
            "nv.State(0).debounce(5.0).subscribe(lambda _value: None)\n"
            "        nv.Clocks.get().schedule_once(lambda _dt: None, 5.0)",
        )
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=1, errors=1)
    result.stdout.fnmatch_lines(["*the subscriber broke*", "*clock=\"strict\"*"])


def test_a_harness_warning_raised_as_an_error_still_lets_the_subscriber_error_through(pytester: pytest.Pytester):
    pytester.makepyprojecttoml(
        """
        [tool.pytest.ini_options]
        filterwarnings = ["error::nuiitivet.testing.NuiitivetHarnessWarning"]
        """
    )
    pytester.makepyfile(
        _raising_subscriber(
            "",
            "from nuiitivet.testing import mount\n        mount(nv.Text('x')).layout(100, 100)",
        )
        + """

    def test_next():
        from nuiitivet.common import contained
        from nuiitivet.testing._contained import TestSink

        assert sum(isinstance(sink, TestSink) for sink in contained._error_sinks) == 1
"""
    )
    result = pytester.runpytest_subprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=2, errors=1)
    result.stdout.fnmatch_lines(["*nuiitivet: raised inside a callback owned by _show*"])


def test_an_opted_out_test_whose_teardown_raises_leaves_no_sink_behind(pytester: pytest.Pytester):
    pytester.makepyprojecttoml(
        """
        [tool.pytest.ini_options]
        filterwarnings = ["error::nuiitivet.testing.NuiitivetHarnessWarning"]
        """
    )
    pytester.makepyfile(
        """
        import pytest
        import nuiitivet.material as nv
        from nuiitivet.testing import mount

        @pytest.mark.nuiitivet(isolate=False, clock="real")
        def test_left_open():
            mount(nv.Text("x"))

        @pytest.mark.nuiitivet(isolate=False, clock="real", callback_errors="off")
        def test_next():
            from nuiitivet.common import contained

            assert not contained._error_sinks
        """
    )
    result = pytester.runpytest_subprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=2, errors=1)


def test_a_clock_warning_raised_as_an_error_still_lets_the_subscriber_error_through(pytester: pytest.Pytester):
    pytester.makepyprojecttoml(
        """
        [tool.pytest.ini_options]
        filterwarnings = ["error::nuiitivet.testing.NuiitivetClockWarning"]
        """
    )
    pytester.makepyfile(
        _raising_subscriber(
            "",
            "import time\n        nv.Clocks.get().schedule_once(lambda _dt: None, 0)\n        time.sleep(0.01)",
        )
    )
    result = pytester.runpytest_subprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=1, errors=1)
    result.stdout.fnmatch_lines(["*nuiitivet: raised inside a callback owned by _show*"])
