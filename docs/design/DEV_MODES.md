# Dev Modes

## The Dev Input Layers

The dev input layers let the human act on a widget's source by pointing at
the widget in the running app. The source jump opens a line that built it,
comment mode marks it for the coding agent, and layout edit mode rewrites
the call that built it.

### Structure

#### A widget's construction site is recorded

The construction site, from a widget's constructor to the user frames it
keeps.

```mermaid
flowchart LR
    devrunner[the dev runner]
    sites["dev/<br>source.py"]
    widgetbase[the widget base]
    edits["dev/<br>source_edit.py"]

    devrunner -- "starts recording before the app's code is imported" --> sites
    sites -- "wraps the constructor" --> widgetbase
    sites -- "asks whether a frame's file is the human's" --> edits
    edits -- "reads the install directories" --> devrunner

    classDef endpoint fill:none
    class devrunner,widgetbase endpoint
```

#### The dev runner sets the layers up

The dev input layers, the comment buffer, the edit log and the editor, from
the dev runner's start to each window that opens.

```mermaid
flowchart LR
    app[the app]
    devrunner[the dev runner]
    layers[the dev input layers]
    buffer["dev/<br>comments.py"]
    edits["dev/<br>source_edit.py"]
    editor["dev/<br>editor.py"]

    app -- "hands over each window as it opens" --> devrunner
    devrunner -- "makes a set for each window" --> layers
    devrunner -- "makes the app's one comment buffer" --> buffer
    devrunner -- "makes the app's one edit log" --> edits
    devrunner -- "sets the editor URL" --> editor

    classDef endpoint fill:none
    class app,devrunner endpoint
```

#### An input event reaches a layer

The human's input in one window, from the backend to the layer that takes
it or to the window.

```mermaid
flowchart LR
    backend[the backend]
    layers[the dev input layers]
    window[the window]
    gesture["dev/<br>gesture.py"]
    bridge[the dev bridge]

    backend -- "offers each of the human's input events first" --> layers
    backend -- "hands on an event no layer took" --> window
    bridge -- "the coding agent's actions" --> window
    layers -- "read a gesture the same way" --> gesture
    gesture -- "picks the widget under a point" --> bridge

    classDef endpoint fill:none
    class backend,window,bridge endpoint
```

#### A mode latches

Comment mode or layout edit mode, from its chord to its latch and the other
mode leaving in every window.

```mermaid
flowchart LR
    commentmode["dev/<br>comment_mode.py"]
    layoutmode["dev/<br>layout_edit_mode.py"]
    buffer["dev/<br>comments.py"]
    app[the app]

    commentmode -- "makes it leave in every window" --> layoutmode
    layoutmode -- "makes it leave in every window" --> commentmode
    commentmode -- "latches the mode for the whole app" --> buffer
    commentmode & layoutmode -- "list the open windows" --> app

    classDef endpoint fill:none
    class app endpoint
```

#### A mode's name shows for a moment

The line at the window's centre, from a latched mode's entry or leave to the
frame that takes it away.

```mermaid
flowchart LR
    modes[the latched modes]
    hud["dev/<br>hud.py"]
    clock[the clock]
    window[the window]

    modes -- "show the mode's name as it is entered and left" --> hud
    hud -- "ends the name after a moment" --> clock
    hud -- "asks for a frame as the name ends" --> window

    classDef endpoint fill:none
    class clock,window endpoint
```

#### A jump opens the editor

A chorded click, from the source jump to its open list and the editor at a
line.

```mermaid
flowchart LR
    jump["dev/<br>source_jump.py"]
    sites["dev/<br>source.py"]
    file[the source file]
    editor["dev/<br>editor.py"]
    opener[the platform URL opener]
    commentoverlay["dev/<br>comment_overlay.py"]

    jump -- "asks the places a widget was built from" --> sites
    jump -- "reads a place's line" --> file
    jump -- "opens a place" --> editor
    editor -- "hands it the editor URL" --> opener
    commentoverlay -- "paints the open list from its rects" --> jump
    commentoverlay -- "counts the places in the caption" --> sites

    classDef endpoint fill:none
    class file,opener endpoint
```

#### A widget is marked

A click or a drag in comment mode, from the mode to a mark in the comment
buffer.

```mermaid
flowchart LR
    commentmode["dev/<br>comment_mode.py"]
    buffer["dev/<br>comments.py"]
    bridge[the dev bridge]
    devrunner[the dev runner]

    commentmode -- "changes the marks" --> buffer
    commentmode -- "counts a comment in the interaction journal" --> bridge
    buffer -- "reads where a marked widget is and what it is named" --> bridge
    buffer -- "keeps a marked widget's structural path" --> devrunner

    classDef endpoint fill:none
    class bridge,devrunner endpoint
```

#### The coding agent reads and answers the marks

The marks, between the comment buffer and the coding agent.

```mermaid
flowchart LR
    agent[the coding agent]
    bridge[the dev bridge]
    buffer["dev/<br>comments.py"]
    commentmode["dev/<br>comment_mode.py"]
    sites["dev/<br>source.py"]

    agent -- "takes the comments after a send, and answers them" --> bridge
    bridge -- "serves the marks after a send, and writes the answers" --> buffer
    commentmode -- "sends the marks" --> buffer
    buffer -- "describes each marked widget" --> bridge
    buffer -- "names the lines a marked widget was built at" --> sites

    classDef endpoint fill:none
    class agent,bridge endpoint
```

#### A drag edits the source

A release in layout edit mode, from the mode to the file it writes and the
reload it asks for.

```mermaid
flowchart LR
    layoutmode["dev/<br>layout_edit_mode.py"]
    lands[where a drag lands]
    containers[the editable containers]
    measure[the measure]
    bridge[the dev bridge]
    sites["dev/<br>source.py"]
    edits["dev/<br>source_edit.py"]
    file[the source file]
    devrunner[the dev runner]

    layoutmode -- "reads a drag as the value it writes" --> lands
    lands -- "read how they place and share out their children" --> containers
    lands -- "measure a widget's own size" --> measure
    lands -- "read where the widgets are on screen" --> bridge
    layoutmode -- "finds the call that built the widget" --> sites
    layoutmode -- "plans and writes the edit" --> edits
    edits -- "replaces the spans" --> file
    layoutmode -- "asks for a reload of the file" --> devrunner

    classDef endpoint fill:none
    class containers,measure,bridge,file,devrunner endpoint
```

#### A preset is picked from the bar

The bar over the selection, from the widget's declaration to the preset
written.

```mermaid
flowchart LR
    layoutmode["dev/<br>layout_edit_mode.py"]
    presets["dev/<br>presets.py"]
    withpresets[the widgets with presets]
    companions[the companion classes]
    toolbar["dev/<br>toolbar.py"]
    layoutoverlay["dev/<br>layout_edit_overlay.py"]
    edits["dev/<br>source_edit.py"]

    layoutmode -- "reads the presets of the selection" --> presets
    presets -- "reads the keywords a widget names" --> withpresets
    presets -- "reads the choices a class offers" --> companions
    layoutmode -- "hit-tests the bar" --> toolbar
    layoutoverlay -- "paints the bar from its rects" --> toolbar
    layoutmode -- "plans and writes the pick" --> edits

    classDef endpoint fill:none
    class withpresets,companions endpoint
```

#### A mode edits text in the field

The inline field, from the mode that opens it to its text and its caret.

```mermaid
flowchart LR
    modes[the latched modes]
    field["dev/<br>inline_field.py"]
    editing["widgets/<br>text_editing.py"]
    lines["widgets/<br>text_lines.py"]
    clipboard[the clipboard]
    ime["platform/<br>ime.py"]

    modes -- "open a field and feed it the input" --> field
    field -- "computes the next value" --> editing
    field -- "lays its text out in lines" --> lines
    field -- "copies, cuts and pastes" --> clipboard
    field -- "is the caret source while open" --> ime
    ime -- "asks for the caret at each read" --> field

    classDef endpoint fill:none
    class editing,lines,clipboard,ime endpoint
```

#### A reload carries what the layers hold

A rebuild of the tree, from the dev runner to what the dev input layers
and the comment buffer held of the old tree, and the edit the edit log
waits on.

```mermaid
flowchart LR
    devrunner[the dev runner]
    buffer["dev/<br>comments.py"]
    jump["dev/<br>source_jump.py"]
    edits["dev/<br>source_edit.py"]
    sites["dev/<br>source.py"]
    lands[where a drag lands]
    presets["dev/<br>presets.py"]
    bridge[the dev bridge]
    containers[the editable containers]
    layoutmode["dev/<br>layout_edit_mode.py"]

    devrunner -- "carries the marks across the rebuild" --> buffer
    buffer -- "finds each marked widget by its structural path" --> devrunner
    devrunner -- "closes the open list" --> jump
    devrunner -- "reports the reload, or its failure" --> edits
    edits -- "finds the widgets the edited call built" --> sites
    edits -- "reads where the edited widget landed" --> lands
    edits -- "reads the preset the edited widget holds" --> presets
    edits -- "reads where the edited widget is on screen" --> bridge
    edits -- "reads the children the edited container lays out" --> containers
    edits -- "tells it the reload landed" --> layoutmode
    layoutmode -- "finds the selection by its structural path" --> devrunner

    classDef endpoint fill:none
    class devrunner,bridge,containers endpoint
```

#### A change asks for a frame

A change of what a dev input layer shows, from the layer to the window.

```mermaid
flowchart LR
    layers[the dev input layers]
    window[the window]

    layers -- "ask for a frame, the tree left clean" --> window

    classDef endpoint fill:none
    class window endpoint
```

#### The glass is painted

A frame on screen, from the live frame paths to what each dev input layer
shows over the tree.

```mermaid
flowchart LR
    paths[the live frame paths]
    overlays[the dev overlays]
    layers[the dev input layers]
    hud["dev/<br>hud.py"]
    field["dev/<br>inline_field.py"]
    bridge[the dev bridge]
    fontpath[the font path]
    iconfont[the design system's icon font]

    paths -- "paint them over the tree" --> overlays
    overlays -- "read each layer's state at paint" --> layers
    overlays -- "draw their text boxes" --> hud
    overlays -- "paint the open field" --> field
    overlays -- "read where a widget is on screen" --> bridge
    overlays -- "draw their text" --> fontpath
    hud -- "measures and draws its text" --> fontpath
    hud -- "draws its icons" --> iconfont
    field -- "measures and draws its text" --> fontpath

    classDef endpoint fill:none
    class paths,bridge,fontpath,iconfont endpoint
```

#### The marks are painted

Comment mode's candidate, marks and threads, from the comment buffer to the
glass of the window each was made in.

```mermaid
flowchart LR
    commentoverlay["dev/<br>comment_overlay.py"]
    buffer["dev/<br>comments.py"]
    lookup[the context lookup]
    bridge[the dev bridge]
    lines["widgets/<br>text_lines.py"]
    iconfont[the design system's icon font]

    commentoverlay -- "reads the marks of its window, noting where each widget is" --> buffer
    commentoverlay -- "finds the window a marked widget is in" --> lookup
    commentoverlay -- "names the candidate" --> bridge
    commentoverlay -- "breaks a thread into lines" --> lines
    commentoverlay -- "names the glyph of an answer" --> iconfont

    classDef endpoint fill:none
    class lookup,bridge,lines,iconfont endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| the dev input layers | the layers that take the human's input in a window before the window does: `dev/source_jump.py`, `dev/comment_mode.py` and `dev/layout_edit_mode.py` |
| `dev/source_jump.py` | `SourceJump`, the modeless layer that opens the editor at a line a clicked widget was built from |
| `dev/comment_mode.py` | `CommentMode`, the latched layer that marks widgets and areas for the coding agent, with the human's words on each |
| `dev/layout_edit_mode.py` | `LayoutEditMode`, the latched layer that turns a drag or a pick on a widget into an edit of its source |
| the latched modes | the dev input layers that latch and open the inline field: `dev/comment_mode.py` and `dev/layout_edit_mode.py` |
| `dev/gesture.py` | the gesture mechanics every dev input layer shares |
| `dev/source.py` | the construction site of every widget, and the places and the call it names |
| `dev/editor.py` | the editor URL the human chose, and its launch at a file and a line |
| `dev/comments.py` | `Comments`, the app's comment buffer: comment mode's latch, the marks and their threads |
| `dev/source_edit.py` | the span edits of the file that built a widget, and `EditLog`, the app's edits with their undo and the check after each reload |
| where a drag lands | the value a drag lands on, as an edit writes it: `dev/landing.py`, `dev/reorder.py`, `dev/align.py` and `dev/spacing.py` |
| `dev/presets.py` | the choices a widget declares for a keyword, read from the class it names |
| `dev/toolbar.py` | the geometry of the bar over the selection, which its hit test and its paint share |
| the dev overlays | the feedback the dev input layers paint over a frame on screen: `dev/comment_overlay.py` and `dev/layout_edit_overlay.py` |
| `dev/comment_overlay.py` | comment mode's and the source jump's feedback on the glass |
| `dev/layout_edit_overlay.py` | layout edit mode's feedback on the glass |
| `dev/hud.py` | the text boxes the dev input layers draw on the glass |
| `dev/inline_field.py` | `InlineField`, the text field the latched modes open over the glass, outside the widget tree |
| the dev runner | the code that runs the app under hot reload on the desktop: `dev/__main__.py`, `dev/controller.py`, `dev/snapshot.py` and `dev/reloader.py` ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the app | the runtime that lists the open windows and hands each to the dev runner: `runtime/app.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the backend | the loop that delivers the OS events: `backends/pyglet/runner.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the window | the entry of every event no layer takes and of every request for a frame: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the live frame paths | the frames drawn on screen, raster and GPU, which paint the dev overlays over the tree: `runtime/window.py` and `backends/pyglet/gpu_frame.py` ([APP_WINDOW.md](APP_WINDOW.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the dev bridge | the coding agent's view of the running app, with its reading of where a widget is and what it is named, and the interaction journal: `dev/bridge.py`, `_interaction/perception.py` and `dev/interaction.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the coding agent | the agent that reads and answers the marks through the dev bridge |
| the widget base | the base every widget shares, whose constructor `dev/source.py` wraps: `widgeting/widget.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the clock | the installed clock every timer runs on: `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the context lookup | the walk up from a widget to its window: `widgeting/context_lookup.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the font path | the typeface of a family, and the measures and the shaped blob of a string: `rendering/skia/font.py` ([TYPOGRAPHY.md](TYPOGRAPHY.md)) |
| the design system's icon font | the icon font whose glyphs a badge and the help sheet draw: [MATERIAL.md](MATERIAL.md) |
| `widgets/text_editing.py` | the edits of a text, each a function from one value to the next ([TEXT_EDITING.md](TEXT_EDITING.md)) |
| `widgets/text_lines.py` | the lines of a text at a width, and the caret's line and x in them ([TEXT_EDITING.md](TEXT_EDITING.md)) |
| `platform/ime.py` | `IMEManager`, one window's caret source, which the input method is placed by ([TEXT_EDITING.md](TEXT_EDITING.md)) |
| the clipboard | the system clipboard: `platform/clipboard.py` |
| the editable containers | the containers whose order, cells, alignment or gap a drag reads and rewrites, such as `layout/column.py`, `layout/grid.py` and `widgets/box.py` ([LAYOUT.md](LAYOUT.md), [BOX.md](BOX.md)) |
| the measure | a widget's kept measurements: `layout/measure.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the widgets with presets | the widgets that name in `editable_parameters()` a keyword and the class its value is picked from, such as `widgets/text.py` and a design system's buttons ([TYPOGRAPHY.md](TYPOGRAPHY.md), [MATERIAL.md](MATERIAL.md)) |
| the companion classes | the classes a preset is picked from, such as `theme/type_scale.py` and a design system's styles ([TYPOGRAPHY.md](TYPOGRAPHY.md), [MATERIAL.md](MATERIAL.md)) |
| the source file | the file of the app's code that holds the call a place names or an edit rewrites |
| the platform URL opener | the OS's handler of a URL: `open` on macOS, `xdg-open` on Linux and the shell on Windows |

### Sequence

#### A send wakes the coding agent's wait

A wait for the human's comments, from the coding agent's request to the
answers it writes.

```mermaid
sequenceDiagram
    participant A as the coding agent
    participant B as the dev bridge
    participant C as dev/<br>comments.py
    participant M as dev/<br>comment_mode.py
    participant H as the human

    A->>B: waits for the next send
    B->>C: waits for a send, on a worker thread
    H->>M: marks and writes
    M->>C: changes the marks
    alt the human sends
        H->>M: presses Send
        M->>C: sends the marks
        C->>B: wakes the wait
        B->>A: a send came
        A->>B: reads the comments
        B->>C: reads the marks, on the UI thread
        A->>B: answers a comment
        B->>C: writes the answer, on the UI thread
    else the timeout passes
        C->>B: ends the wait with no send
        B->>A: no send came
    else the app goes down
        B->>C: releases every wait
        C->>B: ends the wait with no send
    end
```

#### An edit lands through the reload

One edit of layout edit mode, from the release to the notice in its box.

```mermaid
sequenceDiagram
    participant H as the human
    participant M as dev/<br>layout_edit_mode.py
    participant E as dev/<br>source_edit.py
    participant F as the source file
    participant R as the dev runner
    participant S as dev/<br>source.py
    participant O as dev/<br>layout_edit_overlay.py
    participant D as dev/<br>hud.py

    H->>M: releases a drag, or picks a row
    M->>E: plans and writes the edit
    E->>F: replaces the spans, keeping the inverse
    M->>R: asks for a reload of the file
    alt the reload lands
        R->>E: reports the rebuilt trees
        E->>S: finds the widgets the edited call built
        E->>M: tells it the reload landed
    else the reload fails
        R->>E: reports the failure
    end
    O->>M: reads the notice, at the next paint
    O->>D: paints the notice in the notice box
```

### Rules

- The backend offers each of the human's input events to the dev input
  layers before the window, the source jump first.
- A dev input layer that takes an event ends its walk. No later layer and
  not the window sees it.
- No action of the coding agent reaches a dev input layer.
- With no mode latched and no open list of the source jump, a dev input
  layer takes only an event that holds `Ctrl+Shift` (`Cmd+Shift` on macOS),
  or the rest of a gesture such an event began.
- Comment mode and layout edit mode are never latched at once, in one window
  or across two.
- A latched mode lets the other mode's chord pass.
- Nothing a dev input layer shows enters the widget tree.
- A dev input layer and the comment buffer hold a widget only weakly.
- Each dev input layer's feedback is painted in a colour family of its own,
  apart from the others and from the markers of the coding agent's actions.
- A list, a bar or a button on the glass is painted from the rects its layer
  hit-tests.
- The source jump's caption and its open list name the places
  `jump_targets` gives, in its order.
- A live marked widget's brackets on the glass and the rect the coding agent
  reads are its visible rect, read anew at each paint and each read.
- Layout edit mode writes a file only through `EditLog`.
- A layout edit writes a value the call accepts, never a coordinate.
- Layout edit mode, where a drag lands, `dev/presets.py` and
  `dev/source_edit.py` name no design system's class.
