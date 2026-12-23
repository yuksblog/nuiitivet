# Hot Reload

Edit a widget, save, and see the UI update without a restart.

## Reload an edit

Run `samples/coding_agent/hot_reload_counter.py` under the dev runner, as in
[Set up](setup.md#5-launch-under-the-dev-runner). Change `"increment"` to `"add one"` in the counter's `build()` and
save. The button relabels in the open window. The count keeps its value. Saves
anywhere under your app's directory reload.

A save keeps the value of each `State` that is an attribute of a widget on
screen. It keeps each `State` of a ViewModel too, when a widget on screen
created the ViewModel in its `__init__`. In `build()`, a `State` already has
its kept value. [The table below](#if-state-resets-or-a-screen-closes-after-a-save) lists what resets.

### If a save fails

A syntax or build error on save leaves the **previous UI running**. The full
traceback goes to the console (VS Code debug console / terminal). A banner
appears over the app. Fix the code and save again.

### Reload while debugging in VS Code

Hot reload works under the standard **F5** debugger with no extension.
Breakpoints keep firing in the reloaded code. A save made while stopped at a
breakpoint is queued and applied when you resume.

## Keep an object alive across saves

Some objects are slow to make: a catalog read from a large file, a connection
to a device. Make such an object in `main()`. Pass a `lambda` as the root
factory, and the `lambda` hands the object to the screen. `main()` runs once,
so a save does not make the object again. The sample is
`samples/coding_agent/keep_alive/app.py`, whose catalog takes a second to
load.

```python
def main() -> None:
    catalog = Catalog()  # loaded once
    nv.App(nv.Window(content=lambda: CatalogScreen(catalog))).run()
```

A save does not run the app's [`on_exit`](../window/multi_window.md#run-code-when-the-app-exits), so the object stays open. Release
it there.

Keep the object's class in a file of its own that imports nothing from
`app.py`. Then no save to `app.py` asks for a restart because of it. The
sample's `Catalog` is in `catalog.py`.

Change the screen in `app.py`, a label or a class attribute, and save. The
screen changes, and the "loaded at" time on it stays. Change `Catalog` in
`catalog.py` and save: the body of `search`, a new method, a changed
signature. The next search runs the new code on the same catalog.

An edit to `main()` outside the `lambda` applies at the next start. So does
an edit to `Catalog.__init__`, and to a function only `main()` or
`Catalog.__init__` calls. The catalog the screen shows was made by the old
code. After the save, the console names such an edit. An edit to `main()`,
or to a function only these call, prints the first line. An edit to
`Catalog.__init__` prints the second, with the count of objects it made:

```text
[nuiitivet.dev] Ran once at the start: app.main. Restart the app to run the edit there.
[nuiitivet.dev] Ran with the old code for objects still alive: catalog.Catalog.__init__ x1. Restart the app to run the edit there.
```

The first line also names such a function when a button calls it again.
Press the button, and its edit runs with no restart.

An edit to the `lambda` itself applies until a save to `app.py`
changes anything outside a function body. After that, it needs a restart
too. No warning is logged.

### If a save asks for a restart

A save that changes the shape of a class whose objects are alive prints this
line on the console:

```text
[nuiitivet.dev] This save re-executed catalog, app. Objects made before it still use the old classes: catalog.Catalog x1. Restart the app to update them.
```

Adding, removing, reordering or changing an Enum member or a NamedTuple field
is such a save. So is adding or removing `@dataclass`, or changing its
arguments. So is changing `__slots__` or the classes a class inherits from.
So is removing, reordering or changing a dataclass field, except for its
default or its `default_factory`.

Adding a dataclass field asks for a restart unless it has a plain default:
`price: int = 0` goes through, `tags: list = field(default_factory=list)`
does not. In a `@dataclass(slots=True)`, adding any field asks for a
restart.

Some classes are replaced on any save that changes something outside a
function body in their file:

- a class with a class decorator other than `dataclass`
- a class with a metaclass of your own or from a library, such as a pydantic
  model
- a class whose base class, from your app or a library, defines
  `__init_subclass__`

The line names `app` too: `app.py` imports `Catalog`, so the save
re-executes it as well. `main()` does not run again. The catalog on screen
is the one made before the save. It lacks what the save changed. Restart the
app, [with the screen kept](#restart-with-the-screen-kept).

When the rebuild after the save calls something the old catalog lacks, the
save fails. The "Hot reload failed" banner names the old catalog above the
error, and asks for a restart unless the error is in the code you just
changed.

## Restart with the screen kept

A restart runs `main()` again, and the screen you were testing is gone. Write
a snapshot while that screen is up, before the edit or after the save. Then
restart from it:

```bash
python -m nuiitivet.dev snapshot
python -m nuiitivet.dev restart
```

A coding agent makes the same two calls with the MCP tools `snapshot` and
`restart`. The window closes and opens again on the snapshot's screen. It
brings back the values a save keeps, the screens pushed as [intents](../navigation/intent.md), the
dialogs shown from intents and the window size. Try it on
`samples/coding_agent/restart_restore.py`.

`restart` prints what did not come back, with the reason. A dialog whose
result your code awaits does not come back. Neither does a `State` value
whose class gained a field with no default. `main()` runs again, so the
objects it makes are made again. The old process runs the app's `on_exit`
before the new one starts, so a device released there is free again. A
connection opened in `main()` opens again. A connection opened from a
button stays closed until the button is pressed again.

A handler still running at the snapshot does not run again after the
restart. Each `State` it set returns to its value from before the press:
press "load" in the sample, snapshot during the load, and the restarted screen
says "idle".

`restart` keeps the snapshot, so a second `restart` returns to the same
screen. `restart --fresh` starts without the snapshot. So does a start of
your own, from the terminal or the debugger. A `restart` under the VS Code
debugger ends the debug session.

The snapshot holds the text typed into the app, passwords included. It
lives in `.nuiitivet/`, one file per app. Closing the window yourself deletes
it.
The runner puts a `.gitignore` in `.nuiitivet`, which keeps the folder out of
git.

## If state resets or a screen closes after a save

| Pattern | After the save | What to do |
| --- | --- | --- |
| A keyless widget holding a `State`, when widgets before it are added, removed or reordered | The `State` resets to its initial value | Give the widget a `key` |
| A `State` at module top level | The value resets on a save that changes anything outside a function body in its file, or a save to another file that replaces a name this file imports from it | Create it inside the root factory |
| A ViewModel created in the root factory, in `build()` or in an event handler | Its `State`s reset to their initial values | Create it in the `__init__` of the widget that shows it |
| A connection opened in a ViewModel's `while_active` | It closes and opens again. What was set up on it, such as a mode sent to a device, is gone | Open it in [an object made in `main()`](#keep-an-object-alive-across-saves), and pass the object to the ViewModel |
| A connection opened in an event handler and kept on a widget | The connection is gone. A `State` that says it is open still says so | Keep the connection and that `State` on an object made in `main()` |
| A part of a widget set only by a function subscribed to a `State` in `on_mount` | The part shows the initial value, and the `State` holds the kept one | [Subscribe a method in `__init__`](../state-management/basic_api.md#3-run-your-code-when-the-value-changes) |
| A widget pushed with `Navigator.push(widget)` | It closes, with every widget pushed above it | Push an intent: `Navigator.push(intent)` |
| A widget shown on the Overlay: `Overlay.dialog(widget)`, `Overlay.side_sheet(widget)`, `Overlay.bottom_sheet(widget)` | It closes | Show an intent: `Overlay.dialog(intent)`, `Overlay.side_sheet(intent)`, `Overlay.bottom_sheet(intent)` |

## Next Steps

- [Comment mode](comment_mode.md) — tell the coding agent what to change from the app's own
  screen.
- [With a coding agent](index.md) — the section overview.
