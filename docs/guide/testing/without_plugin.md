# Testing without the pytest plugin

This page shows how a test run by `unittest` gets two things the pytest
plugin gives every test: a `HarnessClock`, and the check for subscriptions
left behind. `setUp` adds both. Two things come only with [the plugin](plugin.md#what-every-test-gets): a
window, a timer or a pending rebuild an earlier test left behind does not
reach the next test, and a callback that raised outside `mount()` and
`AppHarness` fails the test.

## Test under unittest

The example tests the download manager of [The pytest plugin](plugin.md#fire-delayed-work) with `unittest`.
A download finishes on a worker thread and writes its status there. With no
`HarnessClock`, the write lands a moment after the worker ends, so a check
right after `join()` passes on one run and fails on another. A widget that
leaves a subscription behind passes.

In place of the `nuiitivet_mount` and `nuiitivet_app` fixtures, a test opens
`with mount(widget) as host:` or
`with AppHarness(screen, size=(480, 360)) as app:`.

The app is `samples/testing/plugin.py`. The tests are
`tests/testing/test_guide_without_plugin.py`.

### 1. Set up each test

In `setUp`, install a `HarnessClock` with `nv.Clocks.set()`, and put the
previous clock back at the end of the test. Then record the test's
subscriptions with `track_subscriptions()`:

```python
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
```

A widget that leaves a subscription behind then fails its test with
`SubscriptionLeakError`. [Testing a widget](widgets.md#if-a-test-fails-with-subscriptionleakerror) shows the fix.

A test that only opens `with mount(...)` or `with AppHarness(...)` needs no
clock of its own.

### 2. Fire the delayed work

Run the worker, then call `pump_immediate()` on the clock:

```python
    def test_the_download_writes_its_status(self) -> None:
        status = nv.State("Nothing downloaded")
        worker = threading.Thread(target=download, args=("report.pdf", status))
        worker.start()
        worker.join()

        self.clock.pump_immediate()  # applies the write, on the test thread
        self.assertEqual(status.value, "report.pdf finished")
```

`self.clock.pump()` fires a debounce, as [The pytest plugin](plugin.md#a-debounce-or-another-delay) shows.

An async test subclasses `unittest.IsolatedAsyncioTestCase`. Its test
methods open `with AppHarness(...) as app:` and await `app.wait_for()` and
`app.idle()`, as [Testing async flows](async.md) shows.

## If pytest reports `fixture 'nuiitivet_app' not found`

The plugin did not load. pytest loads no installed plugin while
`PYTEST_DISABLE_PLUGIN_AUTOLOAD` is set. Load the plugin by name in
`pyproject.toml`:

```toml
[tool.pytest.ini_options]
addopts = "-p nuiitivet"
```

---

## Next Steps

- [Testing Overview](index.md)
