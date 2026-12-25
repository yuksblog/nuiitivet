# Edit the app while it runs

Under the dev runner, each save applies to the open window: this is hot
reload. The window keeps its counts, the text typed into it and the screens
open on it. This page shows how to see an edit without a restart, keep an
object that is slow to make, and restart on the same screen when an edit
cannot apply at the save.

## Save an edit

Run `samples/coding_agent/hot_reload_counter.py` under the dev runner, as in
[Set up](setup.md#5-launch-under-the-dev-runner). Change `"increment"` to `"add one"` in the counter's `build()` and
save. The button relabels in the open window, and the count keeps its value.

A save reloads the modules your app imported from its folder. The dev runner
prints that folder when it starts. A data file or an image does not reload.

A save that fails leaves the window under a banner that reads "Hot reload
failed — keeping the previous UI".

Under the VS Code debugger, breakpoints keep firing in the edited code. A
save made while stopped at a breakpoint shows in the window when you resume.

## Keep an object alive across saves

Some objects are slow to make: a catalog read from a large file, a connection
to a device. A save calls the [root factory](setup.md#4-pass-a-root-factory-to-the-window) again and builds every widget anew,
so an object made in a widget or in the root factory is made again too. The
window waits for the catalog on every save. A connection to a device opens
again, and loses the settings the app sent to it.

Make such an object in `main()`, and hand it to the screen from a `lambda`.
The sample is `samples/coding_agent/keep_alive/app.py`, whose catalog takes a
second to load:

```python
def main() -> None:
    catalog = Catalog()  # loaded once
    nv.App(nv.Window(content=lambda: CatalogScreen(catalog))).run()
```

`main()` runs once, so a save does not make the catalog again: change a label
of `CatalogScreen` and save, and the "loaded at" time on the screen stays.

The object stays open until the app exits, when the app's [`on_exit`](../window/multi_window.md#run-code-when-the-app-exits) runs.

A class of the last list in [Every edit that asks for a restart](#every-edit-that-asks-for-a-restart) is replaced
by a new class on every save that changes its file outside a function body.
Your object keeps the old class until a restart. Keep such a class in a file
of its own that imports nothing from `app.py`. A save to `app.py` then leaves
that file, and the object, alone.

[When each edit applies](#when-each-edit-applies) lists the edits that wait for the next start, with
what the console prints.

## Restart with the screen kept

A restart runs `main()` again, and the screen you were testing is gone. Write
a snapshot while that screen is up, before or after the edit. Then restart
from it:

```bash
python -m nuiitivet.dev snapshot
python -m nuiitivet.dev restart
```

A coding agent makes the same two calls with the MCP tools `snapshot` and
`restart`. The window closes and opens again on the screen of the snapshot,
at the same size. The values a save keeps come back. So do the screens pushed
as [intents](../navigation/intent.md) and the dialogs shown from intents. Try it on
`samples/coding_agent/restart_restore.py`.

After a save that prints `… Objects made before it still use the old classes:
catalog.Catalog x1. Restart the app to update them.`, the restart makes those
objects again from the new classes.

`restart` prints what it could not bring back, with the reason. The old
process runs the app's `on_exit` before the new one starts, so a device
released there is free again.

A handler still running at the snapshot does not run again: press "load" in
the sample, snapshot during the load, and the restarted screen says "idle".

`restart` keeps the snapshot, so a second `restart` returns to the same
screen. `restart --fresh` starts without the snapshot. So does a start of
your own, from the terminal or the debugger. A `restart` under the VS Code
debugger ends the debug session.

The snapshot holds the text typed into the app, passwords included. It lives
in `.nuiitivet/`, one file per app. Git never sees it. Closing the window
yourself deletes it.

## If state, a connection or a screen is lost after a save

| After the save | Cause | What to do |
| --- | --- | --- |
| A `State` returns to its initial value | A widget with no `key` holds it, and siblings before that widget were added, removed or reordered | Give the widget a `key` |
| A `State` returns to its initial value | It sits at module top level, and the save changed its file outside a function body, or another file of your app changed a name this file imports | Create it in `main()`, and pass it to the root |
| The `State`s of a ViewModel return to their initial values | The ViewModel was created in the root factory, in `build()` or in an event handler | Create it in the `__init__` of the widget that shows it |
| A connection closes and opens again; what was set up on it, such as a mode sent to a device, is gone | It was opened in a ViewModel's [`while_active`](../state-management/view_model.md#3-listen-while-the-widget-is-mounted) | Open it in [an object made in `main()`](#keep-an-object-alive-across-saves), and pass the object to the ViewModel |
| A connection is gone, and a `State` that says it is open still says so | It was opened in an event handler and kept on a widget | Keep the connection and that `State` on an object made in `main()` |
| A part of a widget keeps its starting look while the `State` holds the kept value | A function subscribed in `on_mount` updates the part only when the `State` changes | [Subscribe a method in `__init__`](../state-management/basic_api.md#3-run-your-code-when-the-value-changes) |
| A dialog, a side sheet or a bottom sheet closes | It was shown from a widget, such as `Overlay.dialog(widget)` | Show an [intent](../overlay/dialogs.md#custom-intents) instead of the widget |
| A snackbar or a loading indicator closes | Always | Nothing keeps it open |
| A screen or a dialog closes | It was pushed or shown in a window other than the main one | Nothing keeps it open |

## When each edit applies

The console lines are those of the sample, where `app.py` holds `main()` and
`catalog.py` holds `Catalog`.

| You edit | It applies | The console prints |
| --- | --- | --- |
| A widget, such as a label in `CatalogScreen.build()` | At the save | Nothing more |
| A method of an object made in `main()`, other than `__init__`: its body, a new parameter, a new method | At the next call, on the same object | Nothing more |
| The `lambda` in `main()` | At the save | Nothing more |
| The `__init__` of an object made in `main()` | At the next start | `Ran with the old code for objects still alive: catalog.Catalog.__init__ x1.` |
| `main()` outside the `lambda`, or a function `main()` calls at the start, such as one that opens a connection | At the next start, or when something calls the function again, such as a button | `Ran once at the start: app.main.` |
| A function still running, such as a loop on a worker thread | At its next call | `Running the old code until their next call: …` |
| The class of an object made in `main()`, in a way [Every edit that asks for a restart](#every-edit-that-asks-for-a-restart) lists | At the next start | `This save re-executed catalog, app. Objects made before it …` |

Where an edit applies at the next start, [restart with the screen kept](#restart-with-the-screen-kept).

## Every edit that asks for a restart

These edits to a class print the line quoted in [Restart with the screen kept](#restart-with-the-screen-kept)
while your app holds objects of it:

- adding, removing, reordering or changing an Enum member or a NamedTuple
  field
- adding or removing `@dataclass`, or changing its arguments
- changing `__slots__` or the classes a class inherits from
- removing, reordering or changing an existing dataclass field, except for
  its default or its `default_factory`
- adding a dataclass field without a plain default: `price: int = 0` goes
  through, `tags: list[str] = field(default_factory=list)` does not
- adding any field to a `@dataclass(slots=True)`

These classes are replaced on any save that changes something outside a
function body in their file, or that changes a name their file imports from
another file of your app. The save prints the same line:

- a class with a class decorator other than `dataclass`
- a class with a metaclass of your own or from a library, such as a pydantic
  model
- a class whose base class, from your app or a library, defines
  `__init_subclass__`

## Next Steps

- [Comment mode](comment_mode.md) — tell the coding agent what to change from the app's own
  screen.
- [With a coding agent](index.md) — the section overview.
