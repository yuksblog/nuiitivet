# Single Instance

`app.request_single_instance_lock(name)` keeps one running instance of the
app per user.

Without it, a user who opens a second file with the app while it runs gets
a second window and a second process. Both processes may then write the
same file.

The runnable demo is at [`samples/window/single_instance.py`](https://github.com/yuksblog/nuiitivet/blob/main/samples/window/single_instance.py).

A second launch with a file name reaches the running instance like this:

```mermaid
sequenceDiagram
    participant You
    participant Second as Later launch
    participant First as Running instance
    You->>Second: launch with todo.txt
    Second->>First: argv and cwd
    Second->>Second: exits
    Note over First: UI thread
    First->>First: on_second_instance(argv, cwd)
    First->>You: todo.txt in the list, window in front
```

## 1. Take the lock before `run()`

Take the lock between `nv.App(...)` and `run()`, and exit when another
instance holds it.

```python
window = nv.Window(content=build_root)
app = nv.App(window)

if not app.request_single_instance_lock("my-app"):
    sys.exit(0)
app.run()
```

Launch the app twice. The window of the running instance comes to the
front.

Work that must happen once, such as opening a device, goes after the
`if`. Code above the call runs in every launch.

## 2. Open what a later launch asked for

Pass `on_second_instance` to receive the later launch's `sys.argv` and its
working directory. Resolve each file name against that directory, which
may differ from the running instance's.

```python
def on_second_instance(argv: list[str], cwd: str) -> None:
    open_files(argv[1:], cwd)  # stand-in for your app's own code
    window.show()


if not app.request_single_instance_lock("my-app", on_second_instance=on_second_instance):
    sys.exit(0)
```

The handler may change widgets and `State`s directly. With a handler, the
window stays behind other windows, or minimized, until the handler calls
`show()`.

On macOS, a click on the Dock icon, or opening the packaged app again, also
calls the handler, with an empty list. `python app.py` run twice behaves as
on Windows and Linux.

## Keep in mind

### Pick one name per app, and never change it

Launches share the lock only under the same name. Pick one name per app,
such as its bundle identifier.

### On macOS, a launch from a terminal may leave the window behind

macOS keeps the app the user works in at the front. A later launch from a
terminal brings the running instance's window back, but the window may
stay behind the terminal. A click on the Dock icon, or opening the packaged
app again, brings it to the front.

## What does nothing

- In a browser, a second tab runs a second instance.
- On macOS, a file double-clicked in the Finder, or dropped on the Dock
  icon, while the packaged app runs does not reach the running instance.
