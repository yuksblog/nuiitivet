# Testing a widget

This page shows how to test one widget. A test mounts the widget on a host
with no window, changes the `State` it was given, and reads what it shows. A
test that clicks or types uses `AppHarness`, as [Testing a screen](screens.md) shows.

## Test a widget that reads a State

`ActiveDownloads`, the status line of a download manager, shows how many
downloads are running, from a `State` the app passes in:

```python
import nuiitivet.material as nv


class ActiveDownloads(nv.ComposableWidget):
    def __init__(self, active: nv.State[int]) -> None:
        super().__init__()
        self.active = active

    def build(self) -> nv.Widget:
        return nv.Text(
            self.active.map(lambda count: f"{count} downloading" if count else "No downloads"),
            key="downloads",
        )
```

The widget is in `samples/testing/widgets.py`. Its tests are
`tests/testing/test_guide_widgets.py`.

### 1. Mount the widget and lay it out

Ask for the [`nuiitivet_mount`](../../api/testing.md#nuiitivet.testing.plugin.nuiitivet_mount) fixture and pass it the widget. Lay it out at a
size, then find the text by its `key`:

```python
def test_the_status_follows_the_running_downloads(nuiitivet_mount):
    active = nv.State(3)
    host = nuiitivet_mount(ActiveDownloads(active))
    host.layout(300, 100)
    assert host.get(key="downloads").text == "3 downloading"
```

The [API reference](../../api/testing.md#nuiitivet.testing.WidgetHost) lists `get()` and the other queries.

An app that passes a theme to `nv.App` passes the same one to
`nuiitivet_mount`, in place of the mount line above:

```python
    host = nuiitivet_mount(ActiveDownloads(active), theme=nv.ThemeFactory.light("#00639B"))
```

### 2. Write the State and settle

Write the `State` the test holds, then call `settle()`. The text then shows
the new count:

```python
    active.value = 0
    host.settle()
    assert host.get(key="downloads").text == "No downloads"
```

[The pytest plugin](plugin.md#a-debounce-or-another-delay) shows how to fire a `debounce` in the widget.

### 3. Check what the widget asked for

`ActiveDownloads` also puts the count on the badge of the app's icon. It
subscribes its own method at the end of `__init__`. It adds two methods:

```python
        active.subscribe(self._show_on_badge)

    def on_mount(self) -> None:
        super().on_mount()
        self._show_on_badge(self.active.value)  # the count it starts with

    def _show_on_badge(self, count: int) -> None:
        nv.App.of(self).badge.value = count or None
```

A subscribed method of the widget is no longer called once the widget is
unmounted, so nothing needs disposing.

A test reads the badge the widget wrote from `host.badge`:

```python
def test_the_badge_follows_the_running_downloads(nuiitivet_mount):
    active = nv.State(3)
    host = nuiitivet_mount(ActiveDownloads(active))
    host.layout(300, 100)
    assert host.badge.value == 3

    active.value = 0
    host.settle()
    assert host.badge.value is None
```

The host also records an `exit()` or a `set_theme()` call. The [API reference](../../api/testing.md#nuiitivet.testing.WidgetHost)
names where.

## If a test fails with `SubscriptionLeakError`

A widget such as `BadgeOnly`, which subscribes a lambda in `__init__` to a
`State` the app passed in, fails its test at the end:

```text
SubscriptionLeakError: 1 subscription(s) were created during this test and
never disposed. The State still holds a callback into a widget that has been
unmounted, so firing it now mutates a dead tree:

  BadgeOnly  subscribed at myapp/downloads.py:12
```

Subscribe a method, as `ActiveDownloads` does. Or subscribe the lambda in
`on_mount`, and pass what `subscribe()` returns to `bind()`. The `on_mount` of
`BadgeOnly` then reads:

```python
    def on_mount(self) -> None:
        super().on_mount()
        badge = nv.App.of(self).badge
        badge.value = self.active.value or None  # the count it starts with
        self.bind(self.active.subscribe(lambda count: badge.set(count or None)))  # ends at the unmount
```

---

## Next Steps

- [Testing a screen](screens.md)
- [Testing Overview](index.md)
