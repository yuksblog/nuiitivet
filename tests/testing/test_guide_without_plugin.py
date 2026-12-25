"""The tests the guide's "Testing without the pytest plugin" page shows.

The page's tests are unittest cases that run with the nuiitivet plugin off, so
each runs here in a child process, ``python -m unittest`` or pytest with
autoload turned off, with the repository on its path for the plugin page's
sample. The second part checks what the page's sentences claim.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]

# The page's test case, as the page shows it: step 1 in setUp, step 2 as a test.
_PAGE_TESTS = """
import threading
import unittest

import nuiitivet.material as nv
from nuiitivet.testing import HarnessClock, track_subscriptions

from samples.testing.plugin import download


class DownloadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = HarnessClock()
        self.addCleanup(nv.Clocks.set, nv.Clocks.get())
        nv.Clocks.set(self.clock)
        self.enterContext(track_subscriptions())

    def test_the_download_writes_its_status(self) -> None:
        status = nv.State("Nothing downloaded")
        worker = threading.Thread(target=download, args=("report.pdf", status))
        worker.start()
        worker.join()

        self.clock.pump_immediate()  # applies the write, on the test thread
        self.assertEqual(status.value, "report.pdf finished")
"""


def _unittest(pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch, source: str) -> pytest.RunResult:
    monkeypatch.setenv("PYTHONPATH", str(_ROOT))
    pytester.makepyfile(test_suite=source)
    return pytester.run(sys.executable, "-m", "unittest", "-v", "test_suite")


# --- The page's tests ----------------------------------------------------------


def test_the_page_s_suite_passes_under_unittest(pytester, monkeypatch):
    result = _unittest(pytester, monkeypatch, _PAGE_TESTS)
    assert result.ret == 0, result.stderr.str()
    result.stderr.fnmatch_lines(["*test_the_download_writes_its_status*ok*"])


def test_the_page_s_suite_passes_under_pytest_without_the_plugin(pytester, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", str(_ROOT))
    pytester.makepyfile(test_suite=_PAGE_TESTS)
    result = pytester.runpytest_subprocess("-p", "no:nuiitivet", "-p", "no:asyncio")
    result.assert_outcomes(passed=1)


_FIXTURE_TEST = """
import nuiitivet.material as nv

def test_mounts(nuiitivet_mount):
    host = nuiitivet_mount(nv.Text("Report", key="name"))
    host.layout(200, 50)
    assert host.get(key="name").text == "Report"
"""


def test_with_autoload_off_the_fixture_is_not_found(pytester, monkeypatch):
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    pytester.makepyfile(_FIXTURE_TEST)
    result = pytester.runpytest_subprocess()
    result.assert_outcomes(errors=1)
    result.stdout.fnmatch_lines(["*fixture 'nuiitivet_mount' not found*"])


@pytest.mark.parametrize("autoload_off", [True, False])
def test_the_page_s_addopts_loads_the_plugin(pytester, monkeypatch, autoload_off):
    if autoload_off:
        monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    else:
        monkeypatch.delenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", raising=False)
    pytester.makepyprojecttoml(
        """
        [tool.pytest.ini_options]
        addopts = "-p nuiitivet"
        """
    )
    pytester.makepyfile(_FIXTURE_TEST)
    result = pytester.runpytest_subprocess()
    result.assert_outcomes(passed=1)


# --- What the page's sentences claim -------------------------------------------


def test_without_the_harness_clock_the_write_lands_on_another_thread(pytester, monkeypatch):
    result = _unittest(
        pytester,
        monkeypatch,
        """
        import threading
        import time
        import unittest

        import nuiitivet.material as nv
        from samples.testing.plugin import download


        class DownloadTests(unittest.TestCase):
            def test_status(self) -> None:
                status = nv.State("Nothing downloaded")
                applied_on = []
                status.subscribe(lambda _: applied_on.append(threading.current_thread()))
                worker = threading.Thread(target=download, args=("report.pdf", status))
                worker.start()
                worker.join()
                deadline = time.monotonic() + 10.0
                while status.value != "report.pdf finished" and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertEqual(status.value, "report.pdf finished")
                self.assertNotIn(threading.main_thread(), applied_on)
                self.assertNotIn(worker, applied_on)
        """,
    )
    assert result.ret == 0, result.stderr.str()


_LEAKY = """
import unittest

import nuiitivet.material as nv
from nuiitivet.testing import mount, track_subscriptions


class Leaky(nv.ComposableWidget):
    def __init__(self, active: nv.State[int]) -> None:
        super().__init__()
        active.subscribe(lambda count: nv.App.of(self).badge.set(count or None))

    def build(self) -> nv.Widget:
        return nv.Text("Downloads")


class LeakTests(unittest.TestCase):
    def setUp(self) -> None:
        if TRACK:
            self.enterContext(track_subscriptions())

    def test_leaky(self) -> None:
        with mount(Leaky(nv.State(3))) as host:
            host.layout(300, 100)
"""


def test_without_track_subscriptions_a_leaking_widget_passes(pytester, monkeypatch):
    result = _unittest(pytester, monkeypatch, "TRACK = False\n" + _LEAKY)
    assert result.ret == 0, result.stderr.str()


def test_with_track_subscriptions_a_leaking_widget_fails(pytester, monkeypatch):
    result = _unittest(pytester, monkeypatch, "TRACK = True\n" + _LEAKY)
    assert result.ret != 0
    result.stderr.fnmatch_lines(["*SubscriptionLeakError*"])


def test_a_with_block_installs_a_clock_and_puts_the_previous_one_back(pytester, monkeypatch):
    result = _unittest(
        pytester,
        monkeypatch,
        """
        import time
        import unittest

        import nuiitivet.material as nv
        from nuiitivet.testing import HarnessClock, mount
        from samples.testing.plugin import files_matching


        class FilterTests(unittest.TestCase):
            def test_debounce(self) -> None:
                before = nv.Clocks.get()
                query = nv.State("")
                shown = query.debounce(0.3).map(files_matching)
                with mount(nv.Text(shown.map(", ".join), key="files")) as host:
                    host.layout(300, 100)
                    self.assertIsInstance(nv.Clocks.get(), HarnessClock)
                    query.value = "re"
                    time.sleep(0.3)
                    host.clock.pump()
                    host.settle()
                    self.assertEqual(host.get(key="files").text, "report.pdf, reply.txt")
                self.assertIs(nv.Clocks.get(), before)
        """,
    )
    assert result.ret == 0, result.stderr.str()


def test_wait_for_runs_in_an_isolated_asyncio_test_case(pytester, monkeypatch):
    result = _unittest(
        pytester,
        monkeypatch,
        """
        import unittest

        import nuiitivet.material as nv
        from nuiitivet.testing import AppHarness
        from samples.testing.plugin import files_matching


        class FilterTests(unittest.IsolatedAsyncioTestCase):
            async def test_debounce(self) -> None:
                query = nv.State("")
                shown = query.debounce(0.3).map(files_matching)
                with AppHarness(nv.Text(shown.map(", ".join), key="files"), size=(300, 100)) as app:
                    query.value = "re"
                    await app.wait_for(label="report.pdf, reply.txt")
        """,
    )
    assert result.ret == 0, result.stderr.str()
