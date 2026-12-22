# Dev Modes

## Overview

The dev modes let the human point at a widget in the running app and act
on the code that built it. The source jump opens that code in the editor,
comment mode marks the widget for the coding agent, and layout edit mode
rewrites the call.

### Structure

The roles of the dev modes, and who reaches whom.

```mermaid
flowchart LR
    hot[the hot reload]
    bridge[the dev bridge]
    rest[the rest of the framework]
    code[the app's code]
    subgraph D[the dev modes]
        layers[the dev input layers]
        buffer[the comment buffer]
        sites[the construction sites]
        edits[the source edits]
        glass[the glass]
    end

    layers --> buffer & sites & edits
    layers <--> glass
    glass --> buffer & sites
    buffer --> sites
    edits <--> sites

    hot <--> D
    bridge <--> D
    rest <--> D
    D --> code

    classDef endpoint fill:none
    class hot,bridge,rest,code endpoint
```

| Box | Role |
| --- | --- |
| the dev input layers | the human's input in a window, read before the window gets it as a gesture on the widget the human points at: `dev/source_jump.py`, `dev/comment_mode.py`, `dev/layout_edit_mode.py` and `dev/gesture.py` |
| the comment buffer | `Comments`, the app's one set of marks and their threads, which comment mode writes and the coding agent reads and answers: `dev/comments.py` |
| the construction sites | the way from a widget to the lines of the app's code that built it: `dev/source.py` and `dev/editor.py` |
| the source edits | the edit of the call that built a widget, which a drag or a pick asks for: `dev/landing.py`, `dev/reorder.py`, `dev/align.py`, `dev/spacing.py`, `dev/presets.py` and `dev/source_edit.py` |
| the glass | what the dev input layers show over a frame: `dev/comment_overlay.py`, `dev/layout_edit_overlay.py`, `dev/hud.py`, `dev/toolbar.py` and `dev/inline_field.py` |
| the hot reload | the command `python -m nuiitivet.dev`, which gives each window its dev input layers and carries what the dev modes hold across each reload: `dev/__main__.py`, `dev/controller.py`, `dev/snapshot.py` and `dev/reloader.py` ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the dev bridge | the coding agent's way into the running app, and the interaction core that says which widget is under a point, where it is and what it is named: `dev/bridge.py`, `dev/interaction.py`, `_interaction/perception.py` and `_interaction/tree.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the rest of the framework | the framework's other code that the dev modes call or that calls them: the windows and their backend, the widgets and their containers, the menu bar, the text edits, the fonts and the clock, such as `backends/pyglet/runner.py`, `runtime/window.py` and `widgeting/widget.py` ([APP_WINDOW.md](APP_WINDOW.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [LAYOUT.md](LAYOUT.md), [MENU_BAR.md](MENU_BAR.md), [TEXT_EDITING.md](TEXT_EDITING.md), [TYPOGRAPHY.md](TYPOGRAPHY.md), [OBSERVABLE.md](OBSERVABLE.md), [TESTING.md](TESTING.md)) |
| the app's code | the app's source files, which the dev modes read, open at a line in the human's editor through the OS's handler of a URL, and rewrite |

### Rules

- Only the input handlers of the backend, `backends/pyglet/runner.py`,
  offer an event to the dev input layers. They offer it before the
  window does.
- A dev input layer that takes an event ends its walk: no later layer and
  no widget sees it.
- The backend, the glass and the hot reload reach a window's dev input
  layers by name, through its `_source_jump`, `_comment_mode` and
  `_layout_edit_mode`.
- With no mode latched and no open list of the source jump, a dev input
  layer takes only an event that holds `Ctrl+Shift` (`Cmd+Shift` on
  macOS), or the rest of a gesture such an event began.
- The dev input layers and the comment buffer hold a widget only weakly,
  but for the widgets of a drag in flight.
- Layout edit mode changes a widget only by writing the call that built it
  and asking the hot reload for a reload.
- Layout edit mode writes a file only through `EditLog`.
- A source edit writes a value the call accepts, never a coordinate.
- `dev/layout_edit_mode.py` and the source edits import no design
  system's package.
- Nothing the glass shows enters the widget tree.
- A list, a bar or a button on the glass is painted from the rects its
  layer hit-tests.
- Each dev input layer's feedback on the glass takes a colour of its own,
  apart from the other layers' and from the markers of
  `dev/action_overlay.py`.
- A live marked widget's brackets on the glass, and the rect the coding
  agent reads of it, are its `visible_rect`, read anew at each paint and
  each read.
- Only `dev/source.py` replaces `Widget.__init__` and `MenuEntry.__init__`,
  between its `install` and its `uninstall`.
- Besides `dev/source.py`, only `menubar/bar.py` writes `_source_site`.
- Besides its own module, only `testing/plugin.py` writes `_template` of
  `dev/editor.py`.

## The Dev Input Layers

The dev input layers read the human's input before the window does. Two
of them, comment mode and layout edit mode, latch.

### Structure

The modules of the dev input layers that its rules bind, and who reaches
whom.

```mermaid
flowchart LR
    subgraph L[the dev input layers]
        comment["dev/<br>comment_mode.py"]
        layout["dev/<br>layout_edit_mode.py"]
    end

    comment <-- "makes the other leave in every window" --> layout
```

| Box | Role |
| --- | --- |
| `dev/comment_mode.py` | `CommentMode`, the latched layer that marks widgets and areas for the coding agent, with the human's words on each |
| `dev/layout_edit_mode.py` | `LayoutEditMode`, the latched layer that turns a drag or a pick on a widget into an edit of its source |

### Rules

- Comment mode and layout edit mode are never latched at once, in one
  window or across two.
- A latched mode lets the other mode's chord pass.
