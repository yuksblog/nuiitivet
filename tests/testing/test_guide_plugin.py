"""The tests the guide's "The pytest plugin" page shows, on the functions of its sample.

Written as an app's test suite: through ``nv``, the test functions not
annotated. The second part checks what the page's sentences claim.
"""

from __future__ import annotations

import threading
import time

import pytest

import nuiitivet.material as nv
from samples.testing.plugin import download, files_matching

# --- The page's tests --------------------------------------------------------


def test_the_download_writes_its_status(nuiitivet_clock):
    status = nv.State("Nothing downloaded")
    worker = threading.Thread(target=download, args=("report.pdf", status))
    worker.start()
    worker.join()

    nuiitivet_clock.pump_immediate()  # applies the write, on the test thread
    assert status.value == "report.pdf finished"


def test_the_list_follows_the_filter_once_typing_pauses(nuiitivet_clock):
    query = nv.State("")
    shown = query.debounce(0.3).map(files_matching)

    query.value = "re"
    wait = nuiitivet_clock.next_deadline  # seconds until the debounce fires
    assert wait is not None
    time.sleep(wait)
    nuiitivet_clock.pump()
    assert shown.value == ["report.pdf", "reply.txt"]


@pytest.mark.nuiitivet(clock="strict")
def test_the_debounce_test_passes_under_the_strict_clock(nuiitivet_clock):
    test_the_list_follows_the_filter_once_typing_pauses(nuiitivet_clock)


# --- What the page's sentences claim -----------------------------------------


def test_a_debounce_under_a_mounted_widget_fires_with_the_host_clock(nuiitivet_mount):
    query = nv.State("")
    shown = query.debounce(0.3).map(files_matching)
    host = nuiitivet_mount(nv.Text(shown.map(", ".join), key="files"))
    host.layout(300, 100)

    query.value = "re"
    wait = host.clock.next_deadline
    assert wait is not None
    time.sleep(wait)
    host.clock.pump()
    host.settle()
    assert host.get(key="files").text == "report.pdf, reply.txt"


def test_a_mounted_text_field_arms_its_own_timer_so_the_test_sleeps_the_debounce(nuiitivet_mount):
    query = nv.State("")
    shown = query.debounce(0.3).map(files_matching)
    host = nuiitivet_mount(
        nv.Column(
            children=[
                nv.TextField(value=query, label="Filter", key="filter"),
                nv.Text(shown.map(", ".join), key="files"),
            ]
        )
    )
    host.layout(300, 160)

    query.value = "re"
    wait = host.clock.next_deadline
    assert wait is not None and wait < 0.3  # the text field's timer, not the debounce

    time.sleep(0.3)
    host.clock.pump()
    host.settle()
    assert host.get(key="files").text == "report.pdf, reply.txt"


@pytest.mark.nuiitivet(clock="harness", isolate=True, callback_errors="error", leak_check="error", wait_timeout=1.0)
def test_the_defaults_the_page_lists_are_accepted_as_a_marker(nuiitivet_clock):
    test_the_list_follows_the_filter_once_typing_pauses(nuiitivet_clock)


def test_without_the_pump_the_worker_write_has_not_landed(nuiitivet_clock):
    status = nv.State("Nothing downloaded")
    worker = threading.Thread(target=download, args=("report.pdf", status))
    worker.start()
    worker.join()

    assert status.value == "Nothing downloaded"
    nuiitivet_clock.pump_immediate()


def test_without_the_wait_the_list_still_shows_every_file(nuiitivet_clock):
    query = nv.State("")
    shown = query.debounce(0.3).map(files_matching)

    query.value = "re"
    nuiitivet_clock.pump()
    assert shown.value == ["report.pdf", "photo.png", "reply.txt"]


def test_settle_applies_the_worker_write_under_a_harness(nuiitivet_mount):
    status = nv.State("Nothing downloaded")
    host = nuiitivet_mount(nv.Text(status, key="status"))
    host.layout(300, 100)
    worker = threading.Thread(target=download, args=("report.pdf", status))
    worker.start()
    worker.join()

    host.settle()
    assert host.get(key="status").text == "report.pdf finished"


def test_a_subscriber_that_raised_fails_the_test_at_teardown(pytester: pytest.Pytester):
    pytester.makepyfile(
        """
        import nuiitivet.material as nv

        def _show(names: list[str]) -> None:
            raise ValueError("the subscriber broke")

        def test_subscriber():
            shown = nv.State(["report.pdf"])
            shown.subscribe(_show)
            shown.value = []
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=1, errors=1)


def test_the_warnings_filter_by_their_public_names(pytester: pytest.Pytester):
    pytester.makepyprojecttoml(
        """
        [tool.pytest.ini_options]
        filterwarnings = [
            "error::nuiitivet.testing.NuiitivetPendingWorkWarning",
            "error::nuiitivet.testing.NuiitivetHarnessWarning",
            "error::nuiitivet.testing.NuiitivetClockWarning",
        ]
        """
    )
    pytester.makepyfile(
        """
        from nuiitivet.testing import AppHarness
        import nuiitivet.material as nv

        def test_left_open():
            AppHarness(nv.Text("x"), size=(100, 100))
        """
    )
    # In a subprocess: an in-process run imports modules the outer session then forgets.
    result = pytester.runpytest_subprocess("-p", "no:asyncio")
    result.assert_outcomes(passed=1, errors=1)
    result.stdout.fnmatch_lines(["*NuiitivetHarnessWarning*"])
