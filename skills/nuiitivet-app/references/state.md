# State & reactivity (`nv.State`)

`State` is Nuiitivet's state primitive. It binds directly to the UI (like
Signals) and carries Rx-style operators (like ReactiveProperty, its inspiration).
The rule that prevents 90% of leaks: **assign `.value`, bind the `State` into
the widget, never manually push into the UI.**

## Create, read and write

```python
import nuiitivet.material as nv

name  = nv.State("Alice")
count = nv.State(0)
items = nv.State([])

current = count.value        # get
count.value = current + 1    # set  -> bound UI updates automatically
```

A lambda cannot assign, so writes in expression position — callback props,
`subscribe` lambdas — use `set()` instead. Never `setattr(obs, "value", v)`:

```python
nv.Button("Increment", on_click=lambda: count.set(count.value + 1))
```

Same write path as `.value =` (same de-duping, `compare`, batching, dispatch);
use `.value =` wherever a statement fits.

Custom equality when needed (keyword-only `compare`):

```python
user = nv.State(None, compare=lambda a, b: (a is b) if (a is None or b is None) else a.uid == b.uid)
```

A numpy array or a DataFrame answers `==` with no `bool`: the `State` warns
and compares every element. Pass `compare=nv.same_object`, never a hand-written
`lambda a, b: a is b`. `map`, `State.compute` and `combine(...).compute` take
it too:

```python
self.frame = self.frame_index.map(make_frame, compare=nv.same_object)
```

## Bind into the UI

Pass the `State` itself where a value is expected — do not read `.value` at
build time if you want it to stay live, and do not `subscribe()` to update a
widget by hand. Widgets that take a string (e.g. `Text`) accept a
`State[str]`; map non-string state through `.map(...)` first:

```python
def build(self):
    return nv.Column([
        nv.Text(self.count.map(str)),                # rebinds when count changes
        nv.Button("Increment", on_click=self.inc),
    ])

def inc(self):
    self.count.value += 1                            # the Text follows on its own
```

A `State` handed to an input widget (`nv.TextField(value=self.query)`) is
that widget's value, displayed *and* written to — see [inputs.md](inputs.md).

Drawing is on-demand: a frame repaints when state changes, not on a fixed loop.
Bind to a `State`; never drive an animation with a per-frame `while` loop
or busy polling.

## Derive a value (declare a formula, not an update)

```python
self.a = nv.State(0)
self.b = nv.State(0)
# total recomputes whenever a or b changes; bind `self.total` straight into the UI
self.total = self.a.combine(self.b).compute(lambda a, b: a + b)
```

`map` is the single-source shorthand; `combine(...).compute(...)` derives from
several. A standalone `nv.State.compute(fn)` builds a computed value from any
`State`s read inside `fn`.

## Derive over time or off the UI thread (Rx operators, then bind)

```python
self.query   = nv.State("")
self.results = self.query.debounce(0.3).map(format_query)   # thin the keystrokes, then map
# bind self.results into the UI like any other State
```

`throttle(seconds)` is the rate-limited sibling of `debounce`.

**`map` is synchronous — no I/O in it.** It runs on the thread that triggered the
change, the UI thread in a `debounce` chain, so `.map(search_api)` freezes the
window. Use `switch_map`.

`filter(pred, initial=...)` updates only on values passing `pred`. **`initial` is
required and keyword-only** — a filtered `State` has no value of its own until
something passes, so the caller states what the UI shows meanwhile:

```python
self.valid_amount = self.amount.filter(lambda n: n > 0, initial=0)
```

Rejected values change nothing: no notification, and `.value` keeps reporting the
last one that passed. The source's current value is tested at construction too, so
`initial` shows only while nothing has passed. `pred` must be a pure function of
the value it is handed — reading another `State` inside it creates no
dependency and will not re-run the filter; use `combine` for that.

### `switch_map(fn, initial=...)` — async `map`

`fn` runs **off the UI thread**; if the source changes again before it answers,
that answer is **discarded**. Search-as-you-type — do not hand-roll it.

```python
@dataclass(frozen=True)
class SearchOutcome:
    items: list[str] = field(default_factory=list)
    error: str | None = None

def _search(self, query: str, cancel: nv.CancelToken) -> SearchOutcome:
    try:
        return SearchOutcome(items=search_api(query))
    except RequestError as exc:
        return SearchOutcome(items=[], error=str(exc))   # failure is a *value*

self.outcome = self.query.debounce(0.3).switch_map(self._search, initial=SearchOutcome())
self.items   = self.outcome.map(lambda o: o.items)       # chains like any State
```

- **`initial` is required and keyword-only.** No run starts at construction, so
  it is what the UI shows until the first result lands.
- **`fn` takes `(value, cancel)`** — both, always.
- **`fn` must not raise.** Return failure as a value in your own result type;
  there is no `.error` channel. An escaping exception is a bug: logged, nothing
  published.
- **No widgets in `fn`** — it is off the UI thread; read and return `State`
  values only. Results are marshalled back before subscribers run.
- **`cancel.superseded` is optional.** The result is discarded either way;
  checking only saves wasted work, and a blocking call never gets to check.
- **An `async def fn(value)` runs as a task on the UI thread**, no `cancel`
  parameter: a superseded run is cancelled with `asyncio.CancelledError` at its
  `await`. Use it when the work is `await`-able — an HTTP call, a `@nv.server`
  function — and in an app that also runs in a browser, where a plain `fn`
  has no thread to run on.

Only for work that is a **function of a `State`'s value**. Hand-write it
instead (see Cancellation) when it is started by a button — a Retry button
changes no value, so nothing fires — reports progress, is cancelled explicitly,
or appends to the previous result. Neither the amount of data returned nor the
weight of the work matters.

### `scan(fn, initial=...)` — accumulate over emissions

`fn(accumulator, value)` folds every emission into a running accumulator, and that
accumulator is the returned `State`'s value:

```python
self.debounced = self.raw_count.debounce(0.5)
self.executed = self.debounced.scan(lambda n, _: n + 1, initial=0)   # settled windows so far
```

- **`initial` is required and keyword-only.** It is what the UI shows until the
  source emits, and the value the source holds at construction is not folded in —
  a counter starts at `initial`, not at 1.
- **`fn` must be a pure function of the two values handed to it.** Reading another
  `State` inside it creates no dependency; use `combine` for that.
- **`fn` must not raise.** An escaping exception is a bug: logged, the accumulator
  left as it stood, nothing published.

Use it for what an operator emits: `debounce`, `throttle` and `switch_map` publish
because time passed or a run landed, so there is no handler to hold an imperative
counter. Where a click or a keystroke is what you are counting, write
`self.count.value += 1` in the handler instead.

## Hold what you derive

`q.debounce(0.3)` creates a new `State`, and like every derived `State` it
is collected unless something holds it — by name, by the widget or ViewModel
whose method subscribes to it, or by the `Disposable` that `subscribe()`
returns:

```python
self.results = self.query.debounce(0.3).map(format_query)       # named -> held
self.query.debounce(0.3).subscribe(self._on_query)              # a method -> the widget holds it
self._sub = self.query.debounce(0.3).subscribe(print)           # any other callable: keep it

self.query.debounce(0.3).subscribe(print)                       # nothing held -> never fires
debounced = self.query.debounce(0.3)                            # a local in __init__ is
debounced.subscribe(print)                                      # ...gone when it returns
```

`debounce` / `throttle` / `filter` invite the mistake because they look like Rx streams,
where the source owns the subscription and dropping the handle is normal. The
local-variable spelling is the easy one to miss: it looks like setup, but nothing
survives the constructor.

## Bind a wrapper directly (no `map()` needed)

A wrapper holds what it last emitted, seeded from the source when it is built, so
`.value` is the last shaped emission and nothing has to unwrap it:

```python
nv.Text(self.query.debounce(0.3))            # debounced
```

Until the first emission it reports the seed: `debounce` shows the value the
source had when the chain was built, `throttle` moves on the first change,
`filter` shows `initial` until something passes, and `scan` shows `initial` until
the source emits.

Inline like that is safe under **Hold what you derive**: the widget's binding
holds the wrapper, exactly as `subscribe()`'s `Disposable` does. What is *not*
safe is the local variable in `__init__` under that heading — nothing binds it.

## Write from a background thread

Assign `.value` straight from a worker thread — the write is marshalled onto the
UI thread. No dispatch wrapper, no queue, no hop back.

```python
def start(self, path: str) -> None:
    threading.Thread(target=self._run, args=(path,), daemon=True).start()

def _run(self, path: str) -> None:
    self.rows.value = read_csv(path)      # marshalled; bound widgets just follow
```

- Marshalled writes land on the next tick and are **coalesced**: subscribers see
  the latest value per tick, not every value. Correct for anything rendered.
  A consumer that must see every value subscribes to a `nv.Topic` — see
  **Publish an event (`nv.Topic`)**.
- Reading `.value` back on the worker right after writing returns the old value.
- `nv.State(0, dispatch=False)` opts out — the write applies at once, on the
  writing thread — for state no widget binds to. Derivations inherit it.
- One-shot work with a result: `await asyncio.to_thread(fn, ...)` in an `async`
  handler and assign the result; no thread of your own.

### Cancellation

**Try `switch_map` first** — it owns the threading and the superseding. The rest
of this section is for what it cannot express: work started by a button,
reporting progress, or cancelled explicitly.

There is no cancellation primitive — a Python thread cannot be killed from
outside. Create a `threading.Event` **per run** and pass it to the worker:

```python
def start(self, path: str) -> None:
    self._cancel.set()                          # supersede the previous run
    cancel = self._cancel = threading.Event()   # this run's own flag
    threading.Thread(target=self._run, args=(path, cancel), daemon=True).start()

def _run(self, path: str, cancel: threading.Event) -> None:
    for index, row in enumerate(rows, start=1):
        if cancel.is_set():
            return
        self.imported_rows.value = index
```

Reusing one long-lived `Event` and calling `clear()` is the trap: the superseded
worker sees the flag down and resumes, so two runs write the same `State`s.
Guard `except` / `finally` writes with `cancel.is_set()` too, or a stale run
reports over a live one.

Unmounting does not stop a worker (its writes are inert, not unsafe). If the work
exists only for that screen, cancel from an `on_unmount()` override — not an
`on_unmount` modifier in `build()`, which fires on every rebuild.

### `@nv.worker` and `@nv.server` — the same work when the app also runs in a browser

A browser has no thread: `threading.Thread` and `asyncio.to_thread` raise
`RuntimeError: can't start new thread` there, and a plain `switch_map` `fn`
raises `TypeError` when the `State` is built. Put the work in a `@nv.worker`
function: it runs on a thread on the desktop and on the page's Web Worker in
the browser, and the screen awaits it the same way on both. Mark it
`@nv.server` instead when the work needs what the browser does not run or must
not hold: a library Pyodide lacks, more memory than a tab, a
key the user must not read. Then it runs on a thread on the desktop and on a
server in the browser, and only the call crosses. The two take the same
parameters and the same `await`; a function moves between the marks with no
change to its body or its callers.

```python
# jobs.py — sent to the browser with the app; the page's worker imports it at start
import nuiitivet.material as nv

@nv.worker
def search(query: str, progress: nv.WriteOnlyState[float]) -> list[str]:
    ...                                       # same parameters and rules as @nv.server below

# app.py
from jobs import search

matches = await search(self.query.value, self.progress)   # on the desktop: a runtime thread; in a browser: the worker
```

- **Cancelling a running `@nv.worker` call in the browser ends the worker**;
  the page starts another, and the next call waits a second or two for it.
- **One call at a time on the page's worker**: a second call waits for the first.
- **`@nv.worker(parallel=N)`** runs up to N calls at once: on pooled threads
  on the desktop, on N Web Workers in the browser. **`process=True`** moves the
  desktop's calls to child processes (one at a time without `parallel`); the
  browser ignores it. The number is the function's ceiling, the pool is shared
  by every such function, and `warm=True` starts the N Pythons with the app.
  Cancelling ends the process or Web Worker running the call, and sets the
  token on a thread. Write this instead of `ProcessPoolExecutor` or
  `multiprocessing`, which die in the browser.

```python
# jobs.py — the module reaches the browser as written; the body runs only on the server
import nuiitivet.material as nv

@nv.server
def search(
    query: str,
    progress: nv.WriteOnlyState[float],  # the function writes, the screen reads
    cancel: nv.CancelToken = nv.CancelToken(),  # keep the default; set when the caller cancels
) -> list[str]:
    matches: list[str] = []
    for index, word in enumerate(WORDS):
        if cancel.cancelled:
            break
        progress.value = index / len(WORDS)   # latest value per tick reaches the screen
    return matches

# app.py
from jobs import search

async def start(self) -> None:
    self._task = asyncio.ensure_future(search(self.query.value, self.progress))
    try:
        matches = await self._task            # on the desktop: a runtime thread; in a browser: HTTP
    except asyncio.CancelledError:
        return                                # self._task.cancel() from the Cancel button
    except nv.RemoteError as error:
        self.status.value = str(error)        # a non-built-in exception: "Rejected: not for you"
```

- **Module-level `def`, every parameter and the return annotated, or the
  import raises.** A `@nv.server` or `@nv.worker` method, lambda, nested or
  `async` function is not accepted.
- **`nv.server_only()` at the top of a module, or in a package's
  `__init__.py`, keeps it off the browser**: the page gets a stub with the
  same `@nv.server` signatures. Write it when the module imports what Pyodide
  lacks (`psycopg2`, `boto3`), opens a connection at import, or holds a key;
  without it the page imports the module and fails at boot, or carries the
  key. A `@nv.worker` function in such a module raises at import.
- **Types come from the annotations, never from the data**: scalars, `bytes`,
  `datetime`/`date`, an `Enum`, a dataclass of these, `list`/`tuple`/`dict[str, …]`/
  `Optional` of these. `Any`, `object`, `set`, a bare `list` raise at import.
  A dataclass defined in a `nv.server_only()` module raises too: the page has
  no class to rebuild it from — put it in a module both sides import.
- **Arguments and the result are copies, on the desktop as well.** A list
  appended to inside the function is unchanged in the caller.
- **A built-in exception (`ValueError`, `KeyError`) reaches the caller as
  itself**; any other class arrives as `nv.RemoteError`. In a browser, a
  `@nv.server` call whose server does not answer raises `ConnectionError`:
  catch it too.
- **Never `threading.Event` here**: cancellation is the `nv.CancelToken`
  parameter, set when the awaiting task is cancelled.

## Run a side effect with `subscribe()`

- OK: side effects — logging, calling a service, analytics.
- Anti-pattern: subscribing to copy a value into a widget. That is what binding
  is for; pass the `State` into the widget instead.

In a widget, subscribe a method of the widget in `__init__`. The widget holds
it: called while mounted, never after the unmount, and again after a re-mount.
No `bind()`, no `on_mount`:

```python
self.user.subscribe(self._log_change)
```

`subscribe(fn)` calls `fn` at the next change, never with the current value. A
subscriber that keeps something in step with the `State` also applies the
current value once, in `__init__`. A mount calls the method again when the value
changed while the widget was not mounted, a hot reload putting a kept value back
included.

```python
def __init__(self) -> None:
    super().__init__()
    self.items.subscribe(self._show_item_count)
    self._show_item_count(self.items.value)   # the value now
```

A side effect that reports a change (a log line, a snackbar) subscribes
without that last line.

A lambda is not held. Subscribe it in `on_mount` and keep its `Disposable` with
`self.bind(...)`, which disposes it at the unmount. In `__init__`, `self.bind()`
around a method's subscription ends it at the first unmount, and nothing makes
it again.

A lambda whose `Disposable` is dropped fails in one of two opposite ways, so
neither symptom points at the cause on its own:

| Subscribed to | Symptom |
| --- | --- |
| a plain `State` | the source holds the callback, so it keeps firing after unmount — into a dead tree |
| anything derived (`map`, `combine`, `debounce`, `throttle`, `filter`, `scan`) | nothing holds the derived `State`, so it is collected and never fires at all — see **Hold what you derive** |

## Publish an event (`nv.Topic`)

A worker finishes a file, and the screen shows a snackbar. What the logic
reports while no UI event handler is running is a `nv.Topic`, never a
`State`: a `State` drops a value equal to the last and keeps only the newest
of a worker's writes. A `Topic` has no `.value`, and no widget parameter
takes one.

```python
class CsvImporter:                                 # the logic publishes
    finished = nv.Topic[str]()

    def start(self, paths: list[str]) -> None:
        threading.Thread(target=self._run, args=(paths,), daemon=True).start()

    def _run(self, paths: list[str]) -> None:
        for path in paths:
            import_csv(path)
            self.finished.publish(path)            # from any thread

class ImportScreen(nv.ComposableWidget):           # the screen subscribes a method
    def __init__(self, importer: CsvImporter) -> None:
        super().__init__()
        self._importer = importer
        importer.finished.subscribe(self.show_finished)  # in __init__: no on_mount, no bind()

    def show_finished(self, path: str) -> None:    # on the UI thread, once per publish, in order
        nv.Overlay.of(self).snackbar(f"Imported {path}")
```

- **Inside a UI event handler, call `nv.Overlay.of(self)` directly.** A
  `Topic` is for what happens while no handler is running.
- **Subscribe a method, not a lambda.** A lambda or a nested function is held
  only by the returned `Disposable`: as a bare statement,
  `importer.finished.subscribe(lambda path: ...)` never fires.
- **A plain class subscribes a method and keeps nothing.**
  `importer.finished.subscribe(self._on_finished)` is held weakly and stops
  when the object is collected.
- **A widget's method is called only while the widget is mounted.** A publish
  made at any other time never reaches it. What it must still show is a
  `State`. A screen under a pushed one is still mounted.
- **`subscribe(cb, dispatch=False)`** runs `cb` inside `publish()`, on the
  publishing thread. Use it for a subscriber that belongs to the worker, such
  as a log line; no widget in that `cb`.

## Run setup exactly once

`State`s go in `__init__`. So does a provider that is kept: `nv.X.proxy(self)`,
never `nv.X.of(self)`, which raises there. Setup that needs the widget **in the
tree** — async loading — goes in an `on_mount()` override, which runs once per
instance: a rebuild replaces the built subtree, not the host.

```python
import asyncio

class DashboardScreen(nv.ComposableWidget):
    def __init__(self):
        super().__init__()
        self.rows = nv.State([])

    def on_mount(self):
        super().on_mount()                # REQUIRED: this is what runs build()
        self._loading = asyncio.create_task(self._load())  # once; keep the task, or it may be collected

    async def _load(self):
        self.rows.value = await fetch_rows()
```

**Never omit that `super()` call.** It is what invokes `build()`; without it the
widget mounts with no children. Put it first, or last if `build()` reads what the
setup produces. A debug build raises when it is missing.

`on_unmount` needs `super()` too, on every widget: it disposes the bindings, so
omitting it leaks each `bind()` on every re-mount.

Inside `build()` it is different: `X.modifier(nv.on_mount(cb))` registers on a
widget that is rebuilt every time, so guard it with a flag owned by something that
outlives the rebuild (the ViewModel). A flag on that widget dies with it.

No `on_appear()` / `on_disappear()` exists — a covered route stays mounted and
nothing fires. Pause/resume from the caller side, or a `nv.Deck` index `State`.
The looping indicators and `RasterSurface` pause by themselves while hidden: do
not unmount them or pass them a "shown" `State`.

## Separate logic into a ViewModel

Move a screen's `State`s and logic into a subclass of `nv.ViewModel`, created
in the `__init__` of the widget that shows it. `build()` stays declarative,
and the event handlers call the ViewModel's methods.

```python
class DownloadsViewModel(nv.ViewModel):
    def __init__(self, downloader: Downloader, library: Library, overlay: nv.OverlayProtocol) -> None:
        self._downloader = downloader
        self._overlay = overlay
        self.finished = nv.State(0)
        self.while_active(self._listen)              # outside the framework: start returns its stop
        library.folder.subscribe(self._on_folder)    # a State: a method, nothing kept
        library.failed.subscribe(self._on_failed)    # a Topic: a method, nothing kept

    def _listen(self) -> Callable[[], None]:
        self.finished.value = self._downloader.count      # runs at every start: read the current value
        return self._downloader.on_progress(self.finished.set)

    def _on_folder(self, folder: str) -> None: ...
    def _on_failed(self, name: str) -> None:
        self._overlay.snackbar(f"{name} failed")

class DownloadsDialog(nv.ComposableWidget):
    def __init__(self, downloader: Downloader, library: Library) -> None:
        super().__init__()
        self.vm = DownloadsViewModel(downloader, library, nv.Overlay.proxy(self))   # in __init__
```

- **Create it in the widget's `__init__`, never in `build()`, an event handler
  or the root factory.** Created there it belongs to no widget: it is active
  from its creation on and releases nothing.
- **It is active while its widget is mounted.** While it is not, no `Topic`
  and no `State` calls its methods, and what `while_active` started is
  stopped. Never a `dispose()` method, `self.bind(self.vm)` or an
  `on_unmount()` override for it.
- **`self.while_active(start)`** for what the framework cannot see: a callback
  on a service, a timer. `start` returns the function that undoes it, or an
  object with `dispose()`. An `async def start` runs as a task that is
  cancelled at the stop.
- **A ViewModel never opens a connection.** Each hot reload stops it and
  starts a new one. A connection its `start` opened closes and opens again.
  A connection its handler opened is gone. Open it in a model made in
  `main()`, with its `State`s (`connected`, the latest reading) on the model.
  The ViewModel takes the model in its constructor, binds or listens to those
  `State`s, and its methods call `model.connect()`.
- **`start` runs at every start.** A widget that left and came back starts its
  ViewModel again. Run-once work keeps a flag on the ViewModel and sets it
  after the work.
- **Subscribe a method of the ViewModel, not a lambda.** A method is paused
  with the ViewModel wherever it is subscribed. A lambda subscribed to a
  `State` is paused only when subscribed inside `__init__`. A lambda
  subscribed to a `Topic` is never paused.
- **One ViewModel per widget.** A ViewModel creates no other ViewModel. The
  child widget creates its own in its `__init__`, from the values, the
  `State`s and the model its parent passes.
- **No Widget in a ViewModel.** For dialogs and navigation it issues
  **Intents** to the navigator or the overlay its constructor receives
  (`nv.Navigator.proxy(self)` / `nv.Overlay.proxy(self)` from the widget),
  annotated with `nv.NavigatorProtocol` / `nv.OverlayProtocol`. See
  [navigation.md](navigation.md).
