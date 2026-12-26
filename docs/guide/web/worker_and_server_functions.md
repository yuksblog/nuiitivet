# Worker and Server Functions

A worker function is a plain function that your button's handler awaits,
while the window keeps answering. It runs on a thread on the desktop. In a
browser, which has no thread to start, it runs in a Web Worker: a second
Python beside the app's. Marked as a server function instead, it runs on your
server when the app is in a browser.

You need one when the work takes long. A search for the words close to what
the user typed, among 200,000, would freeze the window until it ends.

## Run the work in a worker function

The diagram follows one press of Search to the matches:

```mermaid
sequenceDiagram
    actor you as You
    participant screen as SearchScreen
    participant search as search()
    you->>screen: press Search
    screen->>search: await search("word1", progress)
    Note over search: on a thread, or in a Web Worker in a browser
    loop every 2,000 words
        search->>screen: progress.value = 0.01
        Note over screen: on the UI thread, the bar moves
    end
    search-->>screen: the matches
    Note over screen: on the UI thread, shows how many
```

The sample is `samples/web/worker_functions/app.py`, with `search` in the
`jobs.py` beside it.

### 1. Mark the function

Write the work as a plain `def` at the top level of a module, with the type
of each parameter and of the result. Mark it with `@nv.worker`:

```python
# jobs.py
from difflib import SequenceMatcher

import nuiitivet.material as nv

WORDS = [f"word{n}" for n in range(200_000)]


@nv.worker
def search(query: str) -> list[str]:
    return [word for word in WORDS if SequenceMatcher(None, query, word).ratio() > 0.9]
```

The [API reference](../../api/nuiitivet.md#nuiitivet.server) lists the types a parameter and the result can have.

!!! warning "Pass what the screen knows as an argument"
    A thread on the desktop sees a global that the screen has set. A Web
    Worker imports `jobs.py` anew, so in a browser the same global still has
    its first value.

### 2. Await it in the handler

Make the button's handler `async def`, and await the call:

```python
# app.py
import nuiitivet.material as nv
from jobs import search


class SearchScreen(nv.ComposableWidget):
    query = nv.State("word1")
    status = nv.State("")

    async def run_search(self) -> None:
        self.status.value = "searching"
        matches = await search(self.query.value)
        self.status.value = f"{len(matches)} words close to {self.query.value}"
```

### 3. Show the progress

Give the function a [`nv.WriteOnlyState`](../../api/nuiitivet.md#nuiitivet.WriteOnlyState) parameter, and write to it in the
loop:

```python
# jobs.py
@nv.worker
def search(
    query: str,
    progress: nv.WriteOnlyState[float],  # the caller passes a State
) -> list[str]:
    matches: list[str] = []
    for index, word in enumerate(WORDS):
        if SequenceMatcher(None, query, word).ratio() > 0.9:
            matches.append(word)
        if index % 2000 == 0:
            progress.value = index / len(WORDS)
    return matches
```

In the screen, pass a `State` to the call and bind it to the progress bar:

```python
# app.py
class SearchScreen(nv.ComposableWidget):
    query = nv.State("word1")
    status = nv.State("")
    progress = nv.State(0.0)

    def build(self) -> nv.Widget:
        return nv.LinearProgressIndicator(value=self.progress)

    async def run_search(self) -> None:
        self.status.value = "searching"
        matches = await search(self.query.value, self.progress)
        self.status.value = f"{len(matches)} words close to {self.query.value}"
```

### 4. Let the user cancel

Give the function a [`nv.CancelToken`](../../api/nuiitivet.md#nuiitivet.CancelToken) parameter with a default, and leave the
loop once `cancelled` is `True`. The caller never passes the token:

```python
# jobs.py
@nv.worker
def search(
    query: str,
    progress: nv.WriteOnlyState[float],  # the caller passes a State
    cancel: nv.CancelToken = nv.CancelToken(),  # set when the caller gives up
) -> list[str]:
    matches: list[str] = []
    for index, word in enumerate(WORDS):
        if cancel.cancelled:
            break
        if SequenceMatcher(None, query, word).ratio() > 0.9:
            matches.append(word)
        if index % 2000 == 0:
            progress.value = index / len(WORDS)
    return matches
```

In the screen, keep the call as a task, for the Cancel button to cancel:

```python
# app.py
import asyncio

import nuiitivet.material as nv
from jobs import search


class SearchScreen(nv.ComposableWidget):
    ...  # query, status, progress and build(), as in step 3

    def __init__(self) -> None:
        super().__init__()
        self._task: asyncio.Task[list[str]] | None = None

    async def run_search(self) -> None:
        self.status.value = "searching"
        self._task = asyncio.ensure_future(search(self.query.value, self.progress))  # starts the call
        try:
            matches = await self._task
            self.status.value = f"{len(matches)} words close to {self.query.value}"
        except asyncio.CancelledError:
            self.status.value = "cancelled"

    def cancel(self) -> None:
        if self._task is not None:
            self._task.cancel()
```

The screen says "cancelled" at once. On the desktop, a function that never
checks the token still runs to its end. In a browser its Web Worker is
stopped.

### 5. Show an error

Raise in the function as usual, a built-in exception or one of your own:

```python
# jobs.py
class QueryTooLong(Exception):
    pass


@nv.worker
def search(
    query: str,
    progress: nv.WriteOnlyState[float],  # the caller passes a State
    cancel: nv.CancelToken = nv.CancelToken(),  # set when the caller gives up
) -> list[str]:
    if not query:
        raise ValueError("type something to look for")  # built-in: the caller gets a ValueError
    if len(query) > 20:
        raise QueryTooLong("at most 20 characters")  # your own class: the caller gets an nv.RemoteError
    matches: list[str] = []
    ...  # the loop of step 4
    return matches
```

Catch both where the handler awaits the task:

```python
# app.py, in run_search()
        try:
            matches = await self._task
            self.status.value = f"{len(matches)} words close to {self.query.value}"
        except asyncio.CancelledError:
            self.status.value = "cancelled"
        except ValueError as error:
            self.status.value = str(error)
        except nv.RemoteError as error:
            self.status.value = str(error)  # "QueryTooLong: at most 20 characters"
```

Your own class arrives as an `nv.RemoteError`, on the desktop and in a
browser. An `except QueryTooLong` here catches nothing.

## Run the function on a server

Some work cannot run in a browser: it reads your database, or needs a library
that a browser does not run. Mark that function `@nv.server`, and leave the
rest as it is. Here `WORDS` stands for a table of your database:

```python
# jobs.py
@nv.server
def search(
    query: str,
    progress: nv.WriteOnlyState[float],  # the caller passes a State
    cancel: nv.CancelToken = nv.CancelToken(),  # set when the caller gives up
) -> list[str]:
    matches: list[str] = []
    ...  # the checks of step 5 and the loop of step 4
    return matches
```

The progress, the cancel and the errors work as in the steps above. On the
desktop the function still runs on a thread. In a browser the two marks
differ:

| | `@nv.worker` | `@nv.server` |
| --- | --- | --- |
| Runs on | The user's machine, with the memory a browser tab may use | Your server |
| Libraries | The standard library, and [the packages Pyodide ships](desktop_differences.md#the-first-load) | Anything installed on the server |
| Each call | No network | One request to the server |
| Wait for a worker to start | A second or two, just after the page loads or after a cancel | None |
| The function's code | In the browser, where anyone can read it | Also in the browser, unless you [keep the module on the server](#keep-a-module-on-the-server) |
| You deploy | [The site alone](building_and_deploying.md#deploying-the-site-alone) | [The site and the server](building_and_deploying.md#deploying-the-site-and-the-server) |

Use `@nv.worker` unless you need something from the server's column.

A server can be down when the user presses Search. Add one more `except` to
the handler of step 5:

```python
# app.py, in run_search()
        except ConnectionError:
            self.status.value = "the server did not answer"
```

The sample is `samples/web/server_functions/app.py`.

### Keep a module on the server

The browser gets every module of your app. It imports the ones your screens
import. A module that imports `psycopg2` stops the app there, because the
browser does not have it. A module that holds a key shows the key to anyone.

Call `nv.server_only()` at the top of such a module. In the `__init__.py` of
a package, the call covers every module of the package:

```python
# backend/__init__.py
import nuiitivet.material as nv

nv.server_only()  # no code under here reaches the browser
```

Put the server functions inside the package. The screens import them as
before: the browser gets their signatures, without the bodies.

```text
myapp/
├── app.py           # the screens: from backend.orders import load_orders
├── jobs.py          # the @nv.worker functions
└── backend/
    ├── __init__.py  # nv.server_only()
    └── orders.py    # the @nv.server functions, and import psycopg2
```

## Set how many calls run at once

Start three searches together. On the desktop all three run at once, and
so would a hundred. In a browser they run one after the other. Pass
`parallel` to set one limit for both:

```python
# jobs.py
@nv.worker(parallel=3)  # a fourth call waits for one of the three
def search(query: str) -> list[str]:
    return [word for word in WORDS if SequenceMatcher(None, query, word).ratio() > 0.9]
```

The number is not reserved for `search`. With `search` at 3 and an `export`
at 2, at most three calls run together. An export waits while three searches
run.

### Start the workers with the app

The first search waits while its Web Worker starts, a second or two. So does
each further search that runs beside it. Pass `warm=True` to start all three
with the app:

```python
# jobs.py
@nv.worker(parallel=3, warm=True)
def search(query: str) -> list[str]:
    return [word for word in WORDS if SequenceMatcher(None, query, word).ratio() > 0.9]
```

Each one holds tens of megabytes for as long as the app runs. A thread on the
desktop starts at once, with or without `warm`.

## Run calls in a process

On the desktop, three searches at once take as long as three in a row,
because Python's threads share one core. Pass `process=True` to run each in a
child process, on a core of its own:

```python
# jobs.py
@nv.worker(parallel=3, process=True)
def search(query: str) -> list[str]:
    return [word for word in WORDS if SequenceMatcher(None, query, word).ratio() > 0.9]
```

Two more kinds of work need `process=True`:

- **A call with no place to check the token**, such as one long call into a
  library. A cancel ends the process.
- **Native code that may crash.** The window stays open. The caller gets a
  `ConnectionError`.

A child process does not see a global that the screen has set. Its start
delays the first call by a fraction of a second. Add `warm=True` to start the
processes with the app.

An app you package with PyInstaller needs one more line, or no call gets an
answer. Call `freeze_support()` before anything else in the entry script:

```python
# app.py
import multiprocessing

if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
```

## Next Steps

- [Building and Deploying](building_and_deploying.md)
- [Web overview](index.md)
