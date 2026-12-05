# Dev Modes

The dev modes run human to app. The human points at a widget in the running
app. The dev runner acts on that widget's source: source jump opens a line it
was built from, comment mode marks it for the agent, layout edit mode rewrites
the call that built it. Source jump does not latch; the two modes do. Every
bridge surface ([DEV_BRIDGE.md](DEV_BRIDGE.md)) runs the other way, agent to app.

## What the Gestures Share

The three gestures share the input layers the dev runner attaches, the record
of which line built each widget, and the glass every gesture paints on. The
Structure is the whole page: the shared modules and the three gestures as
groups.

### Structure

```mermaid
flowchart TB
    human[Human]
    agent[Coding agent]
    devrunner["dev/__main__.py"]
    runner["backends/pyglet/runner.py"]
    recorder[dev/interaction.py]
    subgraph gestures[the three gestures, offered in this order]
        jump[source jump]
        comment[comment mode]
        layout[layout edit mode]
    end
    gesture[dev/gesture.py]
    window["runtime/window.py"]
    gpuframe["backends/pyglet/gpu_frame.py"]
    sites[dev/source.py]
    hud[dev/hud.py]
    field[dev/inline_field.py]
    editing[widgets/text_editing.py]

    human -- "mouse · keys" --> runner -- "every event, in order" --> jump
    jump -- "not consumed" --> comment -- "not consumed" --> layout -- "not consumed" --> window
    runner -- "what no layer consumed" --> recorder
    agent -- "click · type · key, synthesized" --> window
    devrunner -- "install(project root)" --> sites
    devrunner -- "attached to each window" --> gestures
    devrunner -- "attached to each window" --> recorder
    comment <-- "leave(window), in every window" --> layout
    jump -- "jump_targets(widget)" --> sites
    comment -- "payload(widget)" --> sites
    layout -- "construction_frame(widget) · site_owner(widget) · widgets_built_at(root, frame)" --> sites
    jump & comment & layout -- "drag · pick · chord handling" --> gesture
    comment & layout -- "app_windows(window)" --> gesture
    gesture -- "invalidate(content=False) · app" --> window
    window & gpuframe -- "paint_comments · paint_layout_edit · paint_jump_list" --> gestures
    comment & layout -- "Splash.show(text) · Placement" --> hud
    comment & layout -- "InlineField.open(text) · key · type" --> field
    field -- "the editing operations" --> editing
```

| Module | Role |
| --- | --- |
| `dev/__main__.py` | the dev runner: starts the site record, attaches the layers and the recorder to each window |
| `backends/pyglet/runner.py` | offers each real input event to the layers in their order, then to the window |
| `dev/interaction.py` | records the human's coarse actions from the events no layer consumed |
| source jump | opens in the editor a line the clicked widget was built from |
| comment mode | marks widgets and regions for the agent, with the human's text |
| layout edit mode | turns a drag or a pick into an edit of the widget's source |
| `dev/gesture.py` | the drag, pick and chord handling the three gestures share, and the windows a mode's entering or leaving reaches |
| `runtime/window.py` | dispatches what no layer consumed into the widget tree, paints the glass after the tree |
| `backends/pyglet/gpu_frame.py` | paints the glass after the tree on the GPU path |
| `dev/source.py` | records the construction site of every widget |
| `dev/hud.py` | the splash, the help sheet and the notice box, which is layout edit mode's badge |
| `dev/inline_field.py` | the text field both modes open over the glass |
| `widgets/text_editing.py` | the editing operations the field shares with `EditableText` |

### Promises

- Every chord the dev runner claims while no mode is latched starts with
  `Ctrl+Shift`.
- No action of the agent reaches a mode.
- A layer that consumes an event ends the walk.
- Comment mode is latched in the app's one `Comments`. Layout edit mode is
  latched per window.
- Comment mode and layout edit mode are never latched at once, in one
  window or across two. Entering either mode makes the other leave in every
  window.
- A latched mode lets the other's chord pass.
- The dev runner wraps `Widget.__init__`. The wrap records, for every
  widget built after it, the innermost user frames. A user frame's file lies
  under the project root, outside the install directories, outside the
  `nuiitivet` package. The project root is the directory the app is imported
  from: the working directory for `--module`, the parent of the outermost
  package for a path. An install directory inside the project root, such as a
  project-local `.venv`, is still outside. The record is rebuilt with the tree
  on reload.
- Each frame records the span of the executing call.
- A frame records whether it built the widget directly.
- Every gesture paints on the glass, never into the tree. A gesture's change
  repaints the glass without repainting the tree.
- Each gesture paints in a colour family of its own.

## Source Jump

Source jump opens in the editor a place the clicked widget was built from.
The clicked widget is the one under the pointer at the press. A place is a
file and a line: a user call that was running when the widget, or a widget
around it, was built.

### Structure

```mermaid
flowchart LR
    devrunner["dev/__main__.py"]
    jump[dev/source_jump.py]
    source[dev/source.py]
    editor[dev/editor.py]
    opener[the platform URL opener]
    overlay[dev/comment_overlay.py]
    layoutoverlay[dev/layout_edit_overlay.py]
    reload[dev/controller.py]
    gesture[dev/gesture.py]

    devrunner -- "validate(spec) · configure(spec)" --> editor
    jump -- "pick(app, x, y) · chord_held(keys)" --> gesture
    jump -- "jump_targets(clicked widget)" --> source
    jump -- "open_at(file, line)" --> editor -- "the URL" --> opener
    overlay -. "reads at paint: hovered · menu · notice · row_rects(menu)" .-> jump
    overlay -. "jump_targets(hovered widget)" .-> source
    layoutoverlay -. "reads at paint: hovered · notice" .-> jump
    reload -- "on_reload(window)" --> jump
```

| Module | Role |
| --- | --- |
| `dev/source_jump.py` | tracks the hover and the click, holds the open list of places and its geometry |
| `dev/editor.py` | fills the `--editor` URL template, checks the editor is installed, launches |
| `dev/__main__.py` | validates the `--editor` option and hands it over (What the Gestures Share) |
| `dev/gesture.py` | answers which widget is under the press and whether the chord is held (What the Gestures Share) |
| `dev/source.py` | answers which places the clicked widget was built from (What the Gestures Share) |
| `dev/comment_overlay.py` | paints the jump's brackets, caption and list on the glass (Comment Mode) |
| `dev/layout_edit_overlay.py` | paints the jump's notice in its own box while its mode is latched (Layout Edit Mode) |
| `dev/controller.py` | tells the jump that a window's tree was rebuilt ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the platform URL opener | opens the editor URL |

### Promises

- The rows of the jump's open list are `jump_targets(clicked widget)`, in
  its order. The caption counts the same list.
- The jump's open list consumes every press, release, move and scroll of the
  pointer, and the keys that drive it. The modes see none of them.
- Nothing a mode paints covers the jump's open list. The list is painted
  from the rects a click is tested against.
- A rebuild of the tree closes the jump's open list.
- The editor is reached by a URL through the platform's URL opener. The URL
  is the `--editor` template, or VS Code's when none is passed and VS Code
  is found, with the place's file and line filled in.
- `--editor` is validated when the app starts.

## Comment Mode

Comment mode records what the human pointed at, as nodes and as regions,
with what they wrote on each mark. The agent reads the marks through the
bridge and answers on them.

### Structure

```mermaid
flowchart LR
    mode[dev/comment_mode.py]
    picker[_interaction/perception.py]
    buffer[(dev/comments.py)]
    bridge[dev/bridge.py]
    agent[Coding agent]
    controller[dev/controller.py]
    overlay[dev/comment_overlay.py]
    field[dev/inline_field.py]
    gesture[dev/gesture.py]
    sites[dev/source.py]
    hud[dev/hud.py]
    journal[dev/interaction.py]

    mode -- "visible_rect(node)" --> picker
    gesture -- "pick_at(root, x, y)" --> picker
    mode -- "enter · leave · add · write · undo · send" --> buffer
    bridge -- "see_comments(root, comments) · wait(since, timeout) · answer(number, outcome, text)" --> buffer
    agent -- "see_comments · wait_for_comments · answer_comments" --> bridge
    controller -- "note_widgets() · restore(each window's rebuilt root)" --> buffer
    mode -- "InlineField.open(text)" --> field
    field -- "the committed text" --> mode
    mode -- "drag · pick · chord handling" --> gesture
    buffer -- "payload(node)" --> sites
    mode -- "Splash.show(text) · Placement" --> hud
    mode -- "record_comment()" --> journal
    overlay -. "reads at paint" .-> mode
    overlay -. "marks · badges · threads" .-> buffer
```

| Module | Role |
| --- | --- |
| `dev/comment_mode.py` | tracks the candidate under the pointer, the marks, the open field |
| `dev/comments.py` | the comment buffer: the latch, identity, text, thread, history, the wait on a send |
| `dev/comment_overlay.py` | paints the brackets, badges and threads on the glass |
| `_interaction/perception.py` | picks the node under a point and its visible rect ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `dev/bridge.py` | serves `see_comments`, `answer_comments`, `wait_for_comments` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `dev/controller.py` | restores the marks after a rebuild ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| `dev/interaction.py` | counts a comment in the interaction journal (What the Gestures Share) |
| `dev/inline_field.py`, `dev/gesture.py`, `dev/source.py`, `dev/hud.py` | the shared field, mechanics, sites and splash (What the Gestures Share) |

### Sequence

#### A send wakes the agent's wait

```mermaid
sequenceDiagram
    participant A as coding agent
    participant B as dev/bridge.py (worker thread)
    participant Buf as Comments
    participant M as comment mode (UI thread)
    participant H as human

    A->>B: wait_for_comments(since, timeout)
    B->>Buf: wait(since, timeout)
    Note over Buf: blocks on the condition
    H->>M: marks, text
    M->>Buf: add, write, undo
    alt the human presses Send
        H->>M: Send
        M->>Buf: send()
        Note over Buf: every unanswered mark is marked as awaiting an answer, the undo history is cut
        Buf-->>B: woken, True
        B-->>A: satisfied
        A->>B: see_comments
        B->>Buf: see_comments(root, comments), on the UI thread
        A->>B: answer_comments
        B->>Buf: answer(number, outcome, text), on the UI thread
    else the timeout passes, or the app closes the buffer
        Buf-->>B: woken, False
        B-->>A: timed out
    end
```

### Promises

- The picker descends by geometry. It drops a candidate that is clipped out
  or covered. An idle `Overlay` reports itself out of the way. `Box` exposes
  its `clip_content` clip to the clip check.
- A node mark's rect is its node's visible rect, computed at each read: the
  node's rect intersected with every ancestor clip. The brackets on the
  glass and the rect handed to the agent are the same rect.
- A region stores its rect and the window it was drawn in, nothing it covers.
- One `Comments` per app is shared by the mode on the UI thread, the reload
  controller after a rebuild and the bridge. The bridge waits on its worker
  threads and reads and answers on the UI thread. Nodes and regions share
  one ordered list.
- A mark's number is given when the mark is made. It never changes, and no
  other mark takes it. The badge, the payload's `index` and an answer all
  name the mark by that number.
- Members are keyed on object identity. After a rebuild every member is
  matched back by the key-preferring structural path of [HOT_RELOAD.md](HOT_RELOAD.md). The
  path is looked up in the rebuilt tree of the window the member was marked
  in.
- A member whose widget was collected, or not matched after a rebuild,
  stays in the list with its number and thread. It stays at the widget's
  last visible rect, in the window the widget was in. A member whose widget
  was never on screen has no rect and is left out. The glass paints the
  member as a region. The bridge serves it as a region.
- Every change the human makes to the marks is an undo step. The undo
  history ends at the last send. An answer is outside it.
- Only a send, the timeout or the app going down ends a wait. Leaving the
  mode does not.
- The interaction journal records none of what a comment carries: rects,
  on-screen text, the human's words.

## Layout Edit Mode

Layout edit mode turns a drag on a widget, or a pick from the bar over it,
into an edit of the widget's source. No agent and no turn is involved.

### Structure

```mermaid
flowchart LR
    mode[dev/layout_edit_mode.py]
    subgraph readings[what a gesture means]
        landing[dev/landing.py]
        reorder[dev/reorder.py]
        align[dev/align.py]
        spacing[dev/spacing.py]
        presets[dev/presets.py]
    end
    toolbar[dev/toolbar.py]
    edit[dev/source_edit.py]
    file[(the source file)]
    reload["dev/controller.py"]
    hud[dev/hud.py]
    overlay[dev/layout_edit_overlay.py]
    field[dev/inline_field.py]
    gesture[dev/gesture.py]
    sites[dev/source.py]

    mode -- "a release point · a handle · a pick" --> readings -- "a reading: size, slot, alignment, spacing, preset" --> mode
    mode -- "plan_* · apply(edit) · undo · outcome" --> edit
    mode -- "Toolbar(...) · hit(bar, x, y)" --> toolbar
    mode -- "InlineField.open(text)" --> field
    field -- "the committed text" --> mode
    mode -- "drag · pick · chord handling" --> gesture
    mode -- "construction_frame(widget) · site_owner(widget) · widgets_built_at(root, frame)" --> sites
    edit -- "widgets_built_at(root, frame)" --> sites
    edit -- "the spans" --> file
    mode -- "request_reload(file)" --> reload -- "after_reload(roots) · reload_failed" --> edit
    mode -- "Splash.show(text) · Placement" --> hud
    overlay -. "reads at paint: notice" .-> mode
    overlay -- "paint_hud(notices)" --> hud
    overlay -. "the same rects" .-> toolbar
```

| Module | Role |
| --- | --- |
| `dev/layout_edit_mode.py` | holds the selection, the drag in flight and the open preset list; turns each gesture into a reading and each reading into an edit |
| `dev/landing.py` | a size from a release point |
| `dev/reorder.py` | a slot or a cell from a release point |
| `dev/align.py` | an alignment from a release point |
| `dev/spacing.py` | a padding side or a gap from a handle |
| `dev/presets.py` | the choices a widget declares, their parameters, the default |
| `dev/toolbar.py` | the bar's geometry |
| `dev/source_edit.py` | plans and applies span edits, keeps the edit log with each edit's inverse, checks the pending edit after the reload |
| the source file | what the spans are written into |
| `dev/layout_edit_overlay.py` | paints the mode's state on the glass, the edit's outcome in the badge |
| `dev/controller.py` | reloads the file and reports back ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| `dev/inline_field.py`, `dev/gesture.py`, `dev/source.py`, `dev/hud.py` | the shared field, mechanics, sites and badge (What the Gestures Share) |

### Sequence

#### An edit lands through the reload

```mermaid
sequenceDiagram
    participant H as human
    participant M as dev/layout_edit_mode.py
    participant L as EditLog (dev/source_edit.py)
    participant F as source file
    participant C as dev/controller.py
    participant S as dev/source.py
    participant O as dev/layout_edit_overlay.py
    participant Bd as badge (dev/hud.py)

    H->>M: release the drag, or pick from the bar
    M->>L: apply(edit)
    L->>F: write the spans, keep the inverse
    M->>C: request_reload(file)
    C->>C: next UI tick, rebuild the tree from the factory
    alt the reload landed
        C->>L: after_reload(roots)
        L->>S: widgets_built_at(root, frame)
        Note over L: the outcome is the miss, when there is one
    else the reload failed
        C->>L: reload_failed(traceback)
        Note over L: the outcome is the failure, blamed on the pending edit
    end
    O->>M: notice, at the next paint
    M->>L: outcome
    O->>Bd: paint_hud(notices)
```

### Promises

- During a gesture only the overlay moves.
- The frame an edit targets is the innermost user frame outside any
  `__init__`, when it and every frame inside it built the widget directly.
- A pointer on a widget no user call built resolves to the nearest ancestor
  a user call did build. A widget with no frame an edit targets is refused.
- A write is a set of spans in one file, or in two files for a move into a
  container another file builds. Nothing around a span is reformatted.
- An edit is undone by its inverse spans. The undo is refused when the text
  they expect has moved. A refusal reaches the badge and never the
  `Comments`.
- What is written is a value, never a delta. A landing value is measured
  from the live tree.
- Every laid-out child of a reordered container maps to one element of a
  list literal in the file. An order not written in one list literal is
  refused.
- Alignment is written on the container. A `CrossAligned` the human wrote is
  rewritten in place.
- The handle is the only grab zone for spacing.
- Spacing is written in the shape its handles stand for. The file's brackets
  are kept. The sides the drag did not touch are taken from the live widget.
- A widget declares in `editable_parameters()` which class each preset
  keyword is picked from. The choices are that class's classmethods whose
  parameters are all optional `Literal`s, or its uppercase attributes when
  it has no classmethod. `default()` names the default. `dev/presets.py`
  names no design-system class.
- What is written is spelled as the destination's module spells it, a preset
  as a call of its companion class, a `GridItem` by the name the module
  imports. No import is added.
- A preset choice replaces whatever expression its keyword holds. Any other
  value is written only over a literal.
- A miss, an edited call that builds nothing after the reload, or a failed
  reload reaches the badge.
