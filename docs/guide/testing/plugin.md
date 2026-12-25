# The pytest plugin

Installing `nuiitivet` adds a pytest plugin. It acts on every test of the
suite, with nothing to set up.

## What every test gets

| What | What the test sees |
| --- | --- |
| A clean start | A window, a timer or a pending rebuild an earlier test left behind does not reach this test. What the test changes in the framework is undone after it. A font your app registers when its module is imported stays. A font the test registers with `nv.Fonts.register()` is dropped after it. |
| Delayed work waits for the test | A `debounce`, a tooltip delay and a worker thread's `State` write run only when the test fires them, on the test thread. [Fire delayed work](#fire-delayed-work) shows how. Work that came due and never ran warns at the end with `NuiitivetClockWarning`. |
| A callback that raised fails the test | An exception out of an `on_click`, a `build()` or a subscriber keeps its type and fails the test. Under `nuiitivet_mount` or `nuiitivet_app`, the call that ran the callback, such as `click()` or `settle()`, raises it. Anywhere else, the test fails at its end. |
| A subscription left behind fails the test | A subscription that outlives its widget fails the test with `SubscriptionLeakError`. [Testing a widget](widgets.md#if-a-test-fails-with-subscriptionleakerror) shows the fix. |
| `async def` tests run | Each on an event loop of its own, with no `pytest-asyncio`. `asyncio.sleep()` waits real time. |
| Parallel runs in processes | `pytest -n 4` from `pytest-xdist` works. Under a plugin that runs tests on threads, such as `pytest-parallel`, each test fails with a message. |

## Fire delayed work

The example is a download manager. Its list follows the filter once the typing
pauses for 0.3 s: `query.debounce(0.3).map(files_matching)`.
`files_matching()` returns the names that hold the filter's text. A download
finishes on a worker thread and writes its status there:

```python
import time

import nuiitivet.material as nv


def download(name: str, status: nv.State[str]) -> None:
    time.sleep(0.1)  # stand-in for downloading the file
    status.value = f"{name} finished"  # on the worker thread
```

The app is `samples/testing/plugin.py`. Its tests are
`tests/testing/test_guide_plugin.py`.

In a test, the list keeps showing every file after the filter changes. The
status keeps its old text after the worker ends.

### A debounce or another delay

Write the `State`, sleep until the debounce is due, then call `pump()` on the
`nuiitivet_clock` fixture:

```python
def test_the_list_follows_the_filter_once_typing_pauses(nuiitivet_clock):
    query = nv.State("")
    shown = query.debounce(0.3).map(files_matching)

    query.value = "re"
    wait = nuiitivet_clock.next_deadline  # seconds until the debounce fires
    assert wait is not None
    time.sleep(wait)
    nuiitivet_clock.pump()
    assert shown.value == ["report.pdf", "reply.txt"]
```

There is no fake time to advance. The test sleeps, then `pump()` runs what
is due by then. Under `nuiitivet_mount`, call `pump()` on `host.clock`, then
`host.settle()`. A mounted widget that animates, such as the `TextField` the
filter is typed in, arms a timer of its own, and `next_deadline` names that
one. Sleep the debounce's 0.3 s instead. Under `nuiitivet_app`, the test
awaits `wait_for()`, as [Testing async flows](async.md#test-a-result-that-comes-after-a-delay) shows.

!!! warning "Assert the list after the wait"
    An assertion that the list still shows every file also passes when the
    debounce never fires. `clock="strict"` fails such a test.

### A State written on a worker thread

Run the worker, then call `pump_immediate()` on the `nuiitivet_clock`
fixture:

```python
def test_the_download_writes_its_status(nuiitivet_clock):
    status = nv.State("Nothing downloaded")
    worker = threading.Thread(target=download, args=("report.pdf", status))
    worker.start()
    worker.join()

    nuiitivet_clock.pump_immediate()  # applies the write, on the test thread
    assert status.value == "report.pdf finished"
```

Under `nuiitivet_mount` or `nuiitivet_app`, `settle()` applies the write, as
[Thread Safety](../state-management/thread_safety.md#testing) shows.

## Change a default

Mark a test with `@pytest.mark.nuiitivet(...)` to change what it gets:

| You want | Mark the test with |
| --- | --- |
| A test to fail when delayed work it started never ran | `clock="strict"` |
| A test of real timer threads, such as one of a clock you wrote. `nuiitivet_mount` and `nuiitivet_app` then raise | `clock="real"` |
| A test that reads what earlier tests left in the framework. What it changes stays for later tests | `isolate=False` |
| A test of what the app does when a callback raises | `callback_errors="off"` |
| A subscription that outlives its widget on purpose | `leak_check="off"` |
| Each raising callback and leak of an existing suite as a warning, so its first run under the plugin finishes | `callback_errors="warn", leak_check="warn"` |
| `wait_for()` and `idle()` of `nuiitivet_app` to wait longer than their one second | `wait_timeout=2.0` |

Without a marker, a test gets `clock="harness"`, `isolate=True`,
`callback_errors="error"`, `leak_check="error"` and `wait_timeout=1.0`.

### Where a change applies

The keys of `[tool.nuiitivet.testing]` in `pyproject.toml` are the marker's
arguments:

=== "One test"

    ```python
    @pytest.mark.nuiitivet(clock="strict")
    def test_the_list_follows_the_filter_once_typing_pauses(nuiitivet_clock):
        ...
    ```

=== "A file"

    ```python
    pytestmark = pytest.mark.nuiitivet(clock="strict")
    ```

=== "The suite"

    ```toml
    [tool.nuiitivet.testing]
    clock = "strict"
    ```

A test's marker wins over its file's, key by key. A file's wins over
`pyproject.toml`.

## Which loop runs an async test

The loop depends on the test's marker and on whether the plugin it names is
installed:

| The test is marked | That plugin installed | That plugin missing |
| --- | --- | --- |
| `@pytest.mark.asyncio` | pytest-asyncio's | the nuiitivet plugin's |
| `@pytest.mark.anyio` | anyio's | the nuiitivet plugin's |
| with neither | pytest-asyncio's in its auto mode, else the nuiitivet plugin's | the nuiitivet plugin's |

---

## Next Steps

- [Testing without the pytest plugin](without_plugin.md)
- [Testing Overview](index.md)
