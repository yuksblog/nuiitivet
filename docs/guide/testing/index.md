# Testing

`nuiitivet` ships a pytest plugin that makes a test suite behave predictably:
each test runs isolated from every other test, and scheduled timers fire on the
test thread only when the test asks. It activates automatically on install —
no `conftest.py` boilerplate — the moment `nuiitivet` is importable in the
environment pytest runs in.

On top of that environment sit the two objects you write tests against:

| Level | Unit of test | Entry point |
| --- | --- | --- |
| Unit | one widget | [`mount()`](widgets.md) |
| Integration | a screen: state, tree, input | [`AppHarness`](screens.md) |
| E2E | the running process | [the dev bridge](../coding_agent/dev_bridge.md) |

Targeting is by `key` at every level and the action verbs are the dev bridge's,
so what you learn at any level carries to the others. This page covers the
environment underneath all three.

A ViewModel needs none of the three. [Testing a ViewModel](view_models.md) passes fakes to its
constructor.

## Why the isolation exists

The framework keeps process-global state: pending widget invalidations, the
theme reader stack, the once-per-process log de-duplication, and — most
importantly — `runtime.clock`, which schedules every delayed callback in the
framework (`debounce`, tooltip delays, overlay auto-dismiss, and the marshal
behind every cross-thread `State` write).

Without the plugin, two things go wrong, and both have the same expensive
signature — **the test that fails is not the test that is wrong**:

- A test that touches process-global state and dies mid-way leaves it corrupted
  for every later test in the session. Whether an unrelated test passes then
  depends on collection order, and the failure moves when you reorder or filter
  the suite with `-k`.
- With no backend running, the fallback clock fires scheduled callbacks on its
  own servicing thread at wall-clock time. A widget that arms a delayed
  callback and is never torn down leaves it armed; it fires in the middle of
  some later test, mutating widget state off the UI thread.

The plugin ends both: around every test it installs a fresh [`HarnessClock`](#the-harness-clock)
and resets the framework's process-global state. Disabling it re-opens both
failure modes — do it only for a test that genuinely needs the real clock, and
know what you are trading away.

Fonts are put back rather than reset, so your app's own fonts survive every
test. A font the test registers with `nv.Fonts.register()` is dropped after
it. A default family it sets with `nv.Fonts.set_default_family()` is put back
after it. A font registered before the test starts, such as at your app's
import, stays.

## The harness clock

`HarnessClock` holds every scheduled callback in a queue and fires it only when
the test **pumps** — on the test thread, deterministically, never on a timer
thread.

A `State` written on a worker thread takes the new value on the UI thread,
through a zero-delay callback the write schedules. The test plays that callback
with a pump:

```python
def import_files(status: nv.State[str]) -> None:
    status.value = "done"                # on the worker thread


def test_the_import_result_reaches_the_ui_thread(nuiitivet_clock):
    status = nv.State("importing")
    worker = threading.Thread(target=import_files, args=(status,))
    worker.start()
    worker.join()
    nuiitivet_clock.pump_immediate()     # play the write, on the test thread
    assert status.value == "done"
```

The `nuiitivet_clock` fixture returns the installed clock, typed. Two pumps
exist because `delay == 0` is a different request:

- `pump_immediate()` fires **zero-delay one-shots only**. In this framework
  `schedule_once(fn, 0)` means "not on this call stack" — a marshal to the UI
  thread, or a deferral to the next frame. A synchronous test can honour that:
  the pump call *is* the next stack.
- `pump()` fires **everything already due**. A delayed callback is a genuine
  wait, and it becomes due only when real time has genuinely passed — there is
  no `advance()`; the clock runs in real time.

`due_now` and `next_deadline` (seconds until the earliest callback is due,
`None` when nothing is armed) let a test wait exactly as long as needed:

```python
def test_the_search_runs_once_the_typing_settles(nuiitivet_clock):
    query = nv.State("")
    debounced = query.debounce(0.3)
    searched: list[str] = []
    debounced.subscribe(searched.append)

    query.value = "hel"
    wait = nuiitivet_clock.next_deadline
    assert wait is not None              # the debounce armed its callback
    time.sleep(wait)
    nuiitivet_clock.pump()
    assert searched == ["hel"]
```

## Do not assert the absence of a timed effect

A synchronous test never pumps a delayed callback, so this passes whether the
debounce works or was deleted outright:

```python
query.value = "hel"
assert searched == []    # debounce not elapsed — or debounce broken
```

Assert the **presence** of the effect after making time pass (as in the
example above) instead. Two mechanisms back this rule up:

- By default, a test that ends with callbacks **due and never pumped** gets a
  `NuiitivetClockWarning` naming each callback and where it was scheduled.
- [`clock="strict"`](#fail-a-test-whose-timed-effect-never-fired) **fails** the test if any callback was armed and never fired.

## A callback that raised fails the test

The framework catches an exception out of your callback and carries on. In a
running app, one broken `on_click` must not take the frame down with it: the
exception is logged, and the next frame paints.

In a test, that containment hides the failure:

```python
def _save(self) -> None:
    self.status.value = "saving"
    self._client.put(self.form)      # raises ConnectionError
    self.status.value = "saved"

app.click(key="save")
assert app.get(key="status").text != "saved"    # passes, for the wrong reason
```

The handler stopped on its second line, and the status stayed at "saving". The
assertion read that as success, so the test is green and the feature is broken.

Under `mount()` or `AppHarness`, the action that ran your callback raises its
exception:

```python
with pytest.raises(ConnectionError):
    app.click(key="save")
```

It arrives **as itself**: a `ValueError` stays a `ValueError`. The traceback
points at the line inside your callback. A note names the widget and the place
the framework caught it. This holds for each callback the framework calls for
you, such as `on_click`, `build()` and a `State` subscriber.

Where it surfaces depends on when the callback runs. A synchronous handler has
finished raising by the time the action returns, so `click()`, `hover()`,
`type()`, `key()`, `scroll()`, `resize()` and `settle()` all raise. Anything
that fails later, such as an async handler or a dispose callback at unmount,
surfaces at the next `await idle()`, at the next `await wait_for(...)`, or at
teardown.

A test that has already failed still gets the report, as a warning rather than a
second failure. A callback that raised is usually *why* the assertion below it
failed.

## Changing the defaults

One marker, `@pytest.mark.nuiitivet(...)`, changes a default for one test.

### Fail a test whose timed effect never fired

Without a marker, a test whose debounce never fires can still pass: the
callback left armed only warns, and only once it is due. Mark the test
`clock="strict"` to fail it instead:

```python
@pytest.mark.nuiitivet(clock="strict")
def test_the_search_runs_once_the_typing_settles(nuiitivet_clock):
    ...
```

A debounce that the next keystroke restarted does not count as never fired.

### Run a test on real timer threads

Mark the test `clock="real"` only when it is about real timer threads, such as
a test of a clock you wrote. A debounce then fires on its own, on another
thread, sometimes in the middle of an assertion.

A test that asks for `nuiitivet_clock` then fails. `AppHarness` raises
`RuntimeError` when the test builds it. A `mount()` host raises it at its first
`layout()`. To install a clock of your own in place of the fallback, see
[Testing outside the harness](clock.md).

### Keep the state earlier tests left

Mark the test `isolate=False` only when it examines the framework's global state
across tests on purpose. The test sees what earlier tests left behind, and what
it changes stays for every later test. A test that only reads a global needs no
opt-out.

### Keep a subscription that outlives its widget

A subscription that would still call into a widget after its unmount fails
the test at harness teardown, naming the line that created it.
[Testing a widget](widgets.md#if-a-test-fails-with-subscriptionleakerror) covers the report and the fix. A test that has already
failed gets no such report. A subscription meant to outlive its widget takes
`leak_check="off"`. Read the report before you turn the check off.

### Test that a raising callback is contained

A test about the containment itself, such as "a raising handler leaves the
screen working", needs the production behaviour. Mark it
`callback_errors="off"`. The click then raises nothing:

```python
@pytest.mark.nuiitivet(callback_errors="off")
def test_a_failed_save_leaves_the_status_at_saving(nuiitivet_app):
    app = nuiitivet_app(EditorScreen(), size=(400, 300))
    app.click(key="save")
    assert app.get(key="status").text == "saving"
```

### Work through a suite that leaks or raises

An existing suite can hold many leaks and raising callbacks when it first runs
under the plugin. `"warn"` turns each failure into a warning, so the suite runs
while you fix them one at a time:

```toml
[tool.nuiitivet.testing]
leak_check = "warn"
callback_errors = "warn"
```

With `callback_errors="warn"`, an action raises nothing. Every callback that
raised is listed in one warning at teardown.

### Apply a change to a file or the whole suite

A file-wide `pytestmark` and a per-test marker combine, the nearest winning per
key:

```python
pytestmark = pytest.mark.nuiitivet(clock="strict")   # the whole file is strict

@pytest.mark.nuiitivet(isolate=False)                # this test: strict and unisolated
def test_cross_test_bookkeeping():
    ...
```

Put a suite-wide default in `pyproject.toml`. Its keys are the marker's
arguments:

```toml
[tool.nuiitivet.testing]
clock = "strict"
wait_timeout = 2.0   # default seconds for wait_for() and idle()
```

## Async tests

A bare `async def` test just runs — no `pytest-asyncio`, no marker, no
configuration:

```python
async def test_fetch_updates_the_model(nuiitivet_clock):
    await model.refresh()
    assert model.items
```

The plugin creates a fresh event loop for the test, runs the coroutine to
completion on it, and closes the loop afterwards. Any task the test left
pending is cancelled before the loop closes, so a forgotten background task
cannot warn (or fire) outside its test. The loop runs in **real time** — the
[harness clock](#the-harness-clock) controls the framework's scheduled callbacks, not asyncio's.

If your suite already uses a dedicated async plugin, nothing changes:

- A test marked `@pytest.mark.asyncio` runs under **pytest-asyncio** whenever
  that plugin is installed — including its auto mode, which marks every async
  test for you.
- A test marked `@pytest.mark.anyio` runs under **anyio** whenever that plugin
  is installed.

The plugin stands aside only when the marked-for plugin is *actually there*.
A marker without its plugin — say `@pytest.mark.asyncio` left behind after
dropping the dependency — is orphaned; standing aside for it would defer to
nobody and the test would silently never run. Orphaned tests run on the
plugin's own loop instead, and their markers are registered so
`--strict-markers` stays quiet.

One behavioural consequence: with pytest-asyncio installed in strict mode, an
*unmarked* `async def` test used to be collected and skipped with a warning.
Now it runs, on the plugin's loop.

Running the coroutine is only half of it. Knowing when the app has finished
reacting — an async `on_click`, an awaited dialog, a debounced search — is
[`idle()` and `wait_for()`](async.md).

## Concurrency

Tests must run **one at a time in one thread**. Plain pytest does that, and
`pytest-xdist` preserves it — `-n 4` parallelises across worker *processes*.
Thread-parallel plugins (`pytest-parallel` and similar) are refused with an
error: everything above is process-global, so concurrent tests in one process
would race on it. This is a property of the framework, not of the plugin.

## Next Steps

- [Testing a ViewModel](view_models.md)
- [Guides](../index.md)
