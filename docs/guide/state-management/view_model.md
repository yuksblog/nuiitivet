# ViewModel

A ViewModel holds the state and the logic of one screen, outside the widget
that draws it. The widget keeps `build()` and forwards what the user does.
The logic can then be [tested without a widget](../testing/view_models.md).

The framework starts a ViewModel and stops it with its widget.

## Write a ViewModel for a widget

A downloader lives as long as your app. It keeps the number of finished
files in `count`. It calls a callback you register each time a file is done.

You want a dialog that shows the count while it is open. A callback left on
the downloader after the dialog closed would keep the closed dialog's logic
running.

The diagram follows the dialog from Open to Close:

```mermaid
sequenceDiagram
    actor you as You
    participant dialog as DownloadsDialog
    participant vm as DownloadsViewModel
    participant downloader as Downloader
    Note over dialog,vm: the dialog's __init__ created the ViewModel
    you->>dialog: press Open downloads
    vm->>downloader: _listen() calls on_progress(callback)
    loop each finished file
        Note over downloader: on the downloader's thread
        downloader->>vm: callback(3)
        Note over dialog: on the UI thread, shows "3 file(s) downloaded"
    end
    you->>dialog: press Close
    vm->>downloader: calls what on_progress returned
    Note over you,dialog: the dialog is gone
```

### 1. Write the ViewModel

Subclass `nv.ViewModel`. Keep what the dialog shows in a `State`:

```python
import nuiitivet.material as nv


class DownloadsViewModel(nv.ViewModel):
    def __init__(self, downloader: Downloader) -> None:
        self._downloader = downloader
        self.finished = nv.State(0)
```

### 2. Create it in the widget's `__init__`

Create the ViewModel in the `__init__` of the dialog. `build()` shows its
`finished`:

```python
class DownloadsDialog(nv.ComposableWidget):
    def __init__(self, downloader: Downloader) -> None:
        super().__init__()
        self.vm = DownloadsViewModel(downloader)

    def build(self) -> nv.Widget:
        return nv.Card(
            child=nv.Text(
                self.vm.finished.map(lambda count: f"{count} file(s) downloaded"),
                padding=24,
            )
        )
```

Open the dialog, and it shows `0 file(s) downloaded`. Nothing feeds the count
yet.

### 3. Listen while the widget is mounted

Hand `while_active()` a method that registers the callback and returns what
removes it:

```python
from collections.abc import Callable


class DownloadsViewModel(nv.ViewModel):
    def __init__(self, downloader: Downloader) -> None:
        ...
        self.while_active(self._listen)

    def _listen(self) -> Callable[[], None]:
        self.finished.value = self._downloader.count
        return self._downloader.on_progress(self.finished.set)
```

`_listen` runs when the dialog opens. It reads the count so far and
registers the callback. `on_progress` returns the function that removes the
callback. `while_active()` calls that function when the dialog closes.

The downloader calls `finished.set` on its own thread. [That is safe](thread_safety.md#the-default-is-safe).

The count follows the downloads while the dialog is open. You wrote no
`bind()` and no `on_unmount()`.

A callback is one way to listen. [Choose how it listens](#choose-how-it-listens) has the others.

The whole app is `samples/state-management/view_model.py`. Its home screen
keeps one dialog and shows it at each press. It also shows how many
callbacks the downloader holds.

## Choose how it listens

| The ViewModel listens to | It writes | While the widget is not mounted |
| --- | --- | --- |
| a `State` | `state.subscribe(self._method)` | the method is not called |
| a `Topic` | `topic.subscribe(self._method)` | the method is not called |
| anything else | `self.while_active(start)` | what `start` returned has been called |

A dialog is mounted from open to close. A screen is mounted from push to
pop, also while another screen covers it.

### To a State

Subscribe a method in `__init__`. Here the search box clears when the user
picks another folder:

```python
class DownloadsViewModel(nv.ViewModel):
    def __init__(self, downloader: Downloader, library: Library) -> None:
        ...
        self.query = nv.State("")
        library.folder.subscribe(self._on_folder)

    def _on_folder(self, folder: str) -> None:
        self.query.value = ""
```

You do not keep what `subscribe()` returns. A folder switched while the
dialog was closed clears the box when the dialog opens again. A folder that
changed and changed back does not.

A value the widget only shows needs no method: bind
`library.folder.map(...)` to the widget.

### To a Topic

Subscribe a method in `__init__`, as for a `State`:

```python
class DownloadsViewModel(nv.ViewModel):
    def __init__(self, downloader: Downloader, library: Library, overlay: nv.OverlayProtocol) -> None:
        ...
        self._overlay = overlay
        library.failed.subscribe(self._on_failed)

    def _on_failed(self, name: str) -> None:
        self._overlay.snackbar(f"{name} failed")
```

A file that fails while the dialog is closed shows no snackbar, and none
when the dialog opens again. The overlay comes from the widget, as in
[Give it the navigator, the overlay, the window or the app](#give-it-the-navigator-the-overlay-the-window-or-the-app).

### To anything else

`while_active()` also takes a coroutine function. It runs as a task that is
cancelled when the dialog closes. Here the dialog asks for the speed once a
second:

```python
import asyncio


class DownloadsViewModel(nv.ViewModel):
    def __init__(self, downloader: Downloader) -> None:
        ...
        self.speed = nv.State(0)
        self.while_active(self._watch_speed)

    async def _watch_speed(self) -> None:
        while True:
            self.speed.value = self._downloader.speed()
            await asyncio.sleep(1.0)
```

## Give it the navigator, the overlay, the window or the app

A ViewModel that pushes a screen, shows a snackbar or closes the window needs
the object that does it. The widget makes a stand-in with `proxy(self)` in
its `__init__` and passes it to the ViewModel's constructor.

```python
class DownloadsViewModel(nv.ViewModel):
    def __init__(self, downloader: Downloader, library: Library, overlay: nv.OverlayProtocol) -> None:
        self._overlay = overlay
        ...

    async def retry(self) -> None:
        await asyncio.sleep(1.0)  # stand-in for the retry
        self._overlay.snackbar("Retried")


class DownloadsDialog(nv.ComposableWidget):
    def __init__(self, downloader: Downloader, library: Library) -> None:
        super().__init__()
        self.vm = DownloadsViewModel(downloader, library, nv.Overlay.proxy(self))
```

`nv.Overlay.of(self)` raises `RuntimeError` in `__init__`: the widget is not
in the tree yet. `proxy` takes the same arguments as `of`. Each of the four
objects has one, and a protocol to annotate the parameter with.

| The ViewModel | The widget passes | Annotated as |
| --- | --- | --- |
| pushes or pops a screen | `nv.Navigator.proxy(self)` | `nv.NavigatorProtocol` |
| shows a dialog, a snackbar or a sheet | `nv.Overlay.proxy(self)` | `nv.OverlayProtocol` |
| closes, hides or resizes the window | `nv.Window.proxy(self)` | `nv.WindowProtocol` |
| exits the app or changes the theme | `nv.App.proxy(self)` | `nv.AppProtocol` |

A stand-in has the methods of its protocol. For any other, such as the
overlay's `show()`, call `nv.Overlay.of(self)` in the widget's event handler.

What a call does depends on where the widget is at that moment.

| The widget | Navigator, Overlay | Window, App |
| --- | --- | --- |
| is not mounted yet | raises `RuntimeError` | raises `RuntimeError` |
| is mounted, on top or under a pushed screen | works | works |
| has left the tree | nothing happens | reaches the window and the app the widget was in |

Press Retry and close the dialog before the retry ends, and no snackbar
appears. `await overlay.dialog(...)` returns at once with `value` `None` and
the reason [`DISPOSED`](../overlay/primitives.md#overlayhandle-and-overlayresult). The navigator's `can_pop()` returns `False`.

## Keep in mind

### A ViewModel made outside a widget's `__init__` never stops

A ViewModel created in `build()`, in an event handler or in the function
that builds the root keeps listening after the widget it serves is gone.
Nothing stops it.

A test that creates one directly gets it listening, with no widget. To test
what the widget's unmount does, mount the widget with [`mount()`](../testing/widgets.md).

### A start function runs each time the widget is mounted

A widget can be unmounted and mounted again: the sample's dialog at each
press, a row of a long list scrolled away and back. `_listen` runs each
time, so it reads the count before it registers the callback.

For work that must run once, such as reading a file, keep a flag in the
ViewModel:

```python
class DownloadsViewModel(nv.ViewModel):
    def __init__(self, downloader: Downloader) -> None:
        ...
        self.history = nv.State[list[str]]([])
        self._history_loaded = False
        self.while_active(self._load_history)

    async def _load_history(self) -> None:
        if self._history_loaded:
            return
        self.history.value = await asyncio.to_thread(read_history)
        self._history_loaded = True
```

Close the dialog while the file is still being read, and the task is
cancelled. The flag is still `False`, and the next open reads the file
again.

### Each widget creates its own ViewModel

A ViewModel created in another ViewModel's `__init__` keeps listening after
the row or the panel it serves is gone. So does one a parent widget creates
and passes to a child.

A row that needs a ViewModel creates it in its own `__init__`, from what its
parent passes to its constructor: plain values, `State`s of the parent's
ViewModel, the downloader.

### After `__init__`, subscribe a method, not a lambda

A lambda subscribed to a `State` in a method a button calls keeps being
called after the widget is unmounted. Subscribe a method of the ViewModel
there. Inside `__init__` a lambda is as good as a method.

---

## Next Steps

- [Patterns and Recipes](patterns_and_recipes.md)
- [State Management Overview](index.md)
