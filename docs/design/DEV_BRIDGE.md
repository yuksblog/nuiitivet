# Dev Bridge

## Dev Bridge

The dev bridge lets a coding agent read and drive a running app. It keeps
what happened in the app between the agent's turns.

### Structure

The roles of the dev bridge, and who reaches whom.

```mermaid
flowchart LR
    agent[the coding agent]
    hot[the hot reload]
    modes[the dev modes]
    rest[the rest of the framework]
    subgraph D[the dev bridge]
        clients[the dev clients]
        bridge["dev/<br>bridge.py"]
        core[the interaction core]
        marks[the action overlay]
        records[the records]
    end

    clients --> bridge
    bridge --> core & marks & records
    marks & records --> core

    agent --> D
    hot <--> D
    modes <--> D
    rest <--> D

    classDef endpoint fill:none
    class agent,hot,modes,rest endpoint
```

| Box | Role |
| --- | --- |
| the dev clients | the code that carries the coding agent's requests, from another process, to `dev/bridge.py` of a running app: `dev/client.py` and `dev/mcp_server.py` |
| `dev/bridge.py` | `DevBridge`, the server in the app's process that answers the dev clients' requests |
| the interaction core | the verbs, the settle and the queries a driver reads and drives a mounted tree with: `_interaction/action.py`, `_interaction/perception.py` and `_interaction/tree.py` |
| the action overlay | the markers that show the human, over the frame on screen, each action `dev/bridge.py` drives: `dev/action.py`, `dev/action_observer.py` and `dev/action_overlay.py` |
| the records | what records and times the app's run for the agent to read between its turns: `dev/journal.py`, `dev/interaction.py`, `dev/runtime_journal.py`, `dev/runtime_capture.py`, `dev/slow_calls.py`, `common/call_probe.py` and `dev/profiling.py` |
| the coding agent | the agent that edits the app's code, and reads and drives the running app through the dev clients |
| the hot reload | the command `python -m nuiitivet.dev`, whose `run` starts the app under hot reload and opens `dev/bridge.py` and whose other subcommands call a running app through `dev/client.py`, with the session it installs, its reloads and its restarts: `dev/__main__.py`, `dev/session.py`, `dev/controller.py` and `dev/restart.py` ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the dev modes | the layers the human points at a widget with, and the comment buffer they share with the agent, such as `dev/comment_mode.py`, `dev/comments.py` and `dev/gesture.py` ([DEV_MODES.md](DEV_MODES.md)) |
| the rest of the framework | the framework's other code that the dev bridge calls or that calls it: the windows and their backend, the widgets, the clock, and the code that reads or drives a tree through the interaction core, such as `runtime/window.py`, `observable/runtime.py` and `testing/harness.py` ([APP_WINDOW.md](APP_WINDOW.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [LAYOUT.md](LAYOUT.md), [NAVIGATION.md](NAVIGATION.md), [BOX.md](BOX.md), [OVERLAY.md](OVERLAY.md), [OBSERVABLE.md](OBSERVABLE.md), [VIEW_MODEL.md](VIEW_MODEL.md), [TYPOGRAPHY.md](TYPOGRAPHY.md), [ERROR_HANDLING.md](ERROR_HANDLING.md), [CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md), [TESTING.md](TESTING.md), [ACCESSIBILITY.md](ACCESSIBILITY.md)) |

### Rules

- The interaction core and `common/call_probe.py` import nothing from
  `dev/`.
- `dev/client.py`, with all it imports, loads no third-party package.
- The interaction core reaches a widget's hooks by name, never through the
  widget's class: `focus_traversal_children()`, `_shown_children()`,
  `visual_offset()`, `visual_clip_rect()`, `is_visually_empty()`,
  `scroll_metrics()` and `scroll_rect_into_view()`.
- A verb dispatches its input through the window's `_dispatch_*` methods,
  never through the backend's input handlers.
- A verb that dispatches input refuses a window a modal child blocks.
- A verb aimed at a widget dispatches only at a point that reaches the
  widget.
- Every verb settles the tree before it returns.
- The action overlay keeps its markers outside the widget tree.
- The action overlay holds a window only weakly.
- The interaction core and the action overlay reach the window's
  `_modal_blocked()`, `_modal_child()`, `_finish_layout()`, `_focused_node`,
  `_focused_target` and `_window` by name.
- Only `dev/profiling.py` replaces the `paint` of a defined widget class,
  between its start and its stop.
- Each journal `dev/bridge.py` serves takes its lock on each write and
  each read.
- Every entry of a journal `dev/bridge.py` serves carries a `seq` that
  grows over the app's run.
- Besides their own modules, only `testing/plugin.py` writes `_registries`
  of `dev/action_overlay.py`, `_active` of `dev/profiling.py` and `_probe`
  of `common/call_probe.py`.
