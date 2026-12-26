# App and Window

## App and Window

The app runs its windows on the platform's loop and decides when it ends.
Each window shows one widget tree, and any widget in it finds its window and
its app.

### Structure

The roles of the app and its windows, and who reaches whom.

```mermaid
flowchart LR
    code[the app's code]
    web[the browser runner]
    dswindow[the design system's window]
    pyglet[pyglet]
    rest[the rest of the framework]
    subgraph A[the app and its windows]
        app["runtime/<br>app.py"]
        window[the window]
        lookup[the context lookup]
        runner[the desktop runner]
    end

    app <--> window
    app <--> lookup
    window <--> lookup
    app <--> runner
    runner --> window

    code --> A
    web <--> A
    A --> dswindow
    A --> pyglet
    A <--> rest

    classDef endpoint fill:none
    class code,web,dswindow,pyglet,rest endpoint
```

| Box | Role |
| --- | --- |
| `runtime/app.py` | `App`, the runtime of the process, which keeps the open windows, decides when the app ends and stands at the root of each window's tree as its `AppScope` |
| the window | one window of the app, which holds its widget tree, takes its input and draws its frames: `runtime/window.py`, and `runtime/title_bar.py`, the widget that lets the user drag it by a custom header |
| the context lookup | the walk up from a widget to its app, its window or another provider, run at once or by a stand-in at each use: `widgeting/context_lookup.py` and `runtime/proxy.py` |
| the desktop runner | the runner on Windows, Linux and macOS, which runs the app on the platform's loop, each open window in an OS window: `backends/pyglet/runner.py`, `backends/pyglet/window_placement.py` and `backends/pyglet/quit_macos.py` |
| the app's code | the app's own code, which builds the app and its windows, operates them and gives each window the factories of its content and its overlay |
| the browser runner | the runner in a browser, which runs the main window in the page: `backends/web/runner.py` ([WEB_TARGET.md](WEB_TARGET.md)) |
| the design system's window | the `Window` subclass a design system adds, which gives its own default navigator and overlay ([MATERIAL.md](MATERIAL.md)) |
| pyglet | the OS windows, their events and the platform loop on the desktop, and AppKit's application delegate on macOS through its `cocoapy` |
| the rest of the framework | the framework's other code that the app and the window call or that calls them, the dev tools included, such as `navigation/navigator.py`, `backends/pyglet/event_loop.py` and `dev/controller.py` ([NAVIGATION.md](NAVIGATION.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [HOT_RELOAD.md](HOT_RELOAD.md)) |

### Platforms

| Role | Windows | Linux | macOS | Browser |
| --- | --- | --- | --- | --- |
| the runner | `backends/pyglet/runner.py` and `backends/pyglet/window_placement.py` | `backends/pyglet/runner.py` and `backends/pyglet/window_placement.py` | `backends/pyglet/runner.py`, `backends/pyglet/window_placement.py` and `backends/pyglet/quit_macos.py` | `backends/web/runner.py` ([WEB_TARGET.md](WEB_TARGET.md)) |

### Rules

- Every widget of a window's tree, the overlay's entries included, sits
  under the window's `AppScope`, then its `WindowScope`, then the root
  `Geometry`.
- While an open modal child blocks a window, the window hands its tree no
  pointer, key, text, IME or file-drop event, no semantics action and no
  change of the modifier keys. The reset of the modifier keys and the
  commit of an IME composition when the window deactivates still reach the
  tree.
- After `Window.__init__`, only `Window._dispatch_mouse_press`,
  `Window._dispatch_key_press` and `runtime/semantics_tree.py` write
  `Window._last_input_source`.
- A runner calls `App._build_windows()`, then sets
  `App._realize_window_hook`, then realizes the windows already open, in
  open order.
- Outside `App`, only `backends/pyglet/runner.py`, `backends/web/runner.py`,
  `dev/__main__.py` and `testing/harness.py` call `App._build_windows()`.
- Outside `App` and `Window`, only `backends/pyglet/runner.py` and
  `backends/web/runner.py` write `App._event_loop`,
  `App._realize_window_hook`, `Window._window`, `Window._event_loop`,
  `Window._mouse_cursor_sink`, `Window._ime_discard_sink`,
  `Window._ui_scale_sink` and `Window._title_sink`.
- A runner hands the OS close button to `Window._handle_close_request`,
  never to `Window.close`.
- A desktop runner calls `App._run_on_exit()` once its loop has ended,
  whatever ended it, and before it has the app release the single-instance
  lock.
- On macOS, while the loop runs, every quit request reaches the app as
  `App.exit()`: `NSApp terminate:` and the quit Apple Event alike.
- On macOS, the desktop runner has pyglet's event pump ask AppKit for every
  event in every app, the quit and reopen Apple Events included.
- A hidden window draws no frame.
- A frame that raises anything but `RendererError` stops no other window's
  frame.
- Outside `App` and `Window`, only `dev/__main__.py` writes
  `App._instrument_window_hook`, `App._unregister_window_hook`,
  `Window._interaction_recorder`, `Window._comment_mode`,
  `Window._layout_edit_mode` and `Window._source_jump`.
- `runtime/app.py`, `runtime/window.py`, `runtime/title_bar.py` and
  `runtime/proxy.py` import `backends/`, `dev/` and pyglet only inside a
  call.
- `runtime/app.py`, `runtime/window.py`, `runtime/title_bar.py` and
  `runtime/proxy.py` import no design system's package.
