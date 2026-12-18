# Interaction Architecture

## Input and Focus

Input and focus carry what the user does with the pointer and the keys to
the widget it is meant for. They decide which widget the keys drive.

### Structure

#### A widget becomes a host

How a widget comes to take input.

```mermaid
flowchart LR
    interaction["widgets/<br>interaction.py"]
    hosts[the host widgets]
    modifiers[the interaction modifiers]
    window[the window]
    overlay[the overlay]

    hosts -- "build their nodes at construction" --> interaction
    modifiers -- "add a node to the widget, or to one region around it" --> interaction
    window -- "builds its drag area as a host" --> interaction
    overlay -- "makes hosts of its barrier and its dialogs' buttons" --> interaction

    classDef endpoint fill:none
    class hosts,modifiers,window,overlay endpoint
```

#### A pointer event reaches a node

A pointer event or a file drop, from the backend to the node that takes it.

```mermaid
flowchart LR
    backend[the backend]
    window[the window]
    events["runtime/<br>app_events.py"]
    hit[the hit test]
    input["widgeting/<br>widget_input.py"]
    interaction["widgets/<br>interaction.py"]
    capture["runtime/<br>pointer.py"]
    lifecycle["widgeting/<br>widget_lifecycle.py"]
    scrollable[the scrollable]
    keepers[the widgets that keep the focus on a press]
    batching[observable/]

    backend -- "pointer input" --> window
    window -- "delivers each event" --> events
    events -- "the widget under the pointer" --> hit
    hit -- "whether a widget handles pointer input" --> input
    hit -- "whether a host catches on its surface" --> interaction
    events -- "offers the event up from its target" --> input
    input -- "batches the State writes of one event" --> batching
    input -- "hands the event to its own handler" --> scrollable
    scrollable -- "owns the pointer for a drag" --> input
    events -- "the owner of the pointer" --> capture
    events -- "records the widget under the pointer" --> window
    events -- "clears the focus a press left" --> window
    events -- "whether a press keeps the focus" --> keepers
    events -- "asks for a frame" --> window
    input -- "hands the event to the host's nodes" --> interaction
    interaction -- "captures the pointer" --> input
    input -- "records the owner" --> capture
    interaction -- "focuses the pressed host" --> window
    window -- "the owner of the pointer" --> capture
    window -- "a held-key change at the pointer" --> interaction
    lifecycle -- "cancels an unmounting widget's captures" --> capture
    capture -- "a cancelled capture" --> window
    window -- "a cancel event to the owner" --> input

    classDef endpoint fill:none
    class backend,window,hit,lifecycle,scrollable,keepers,batching endpoint
```

#### The cursor follows the pointer

The mouse cursor, from a widget's answer to the OS window.

```mermaid
flowchart LR
    backend[the backend]
    window[the window]
    events["runtime/<br>app_events.py"]
    interaction["widgets/<br>interaction.py"]
    capture["runtime/<br>pointer.py"]
    cursorhosts[the hosts with a cursor of their own]
    cursormod["modifiers/<br>cursor.py"]

    backend -- "pointer input" --> window
    window -- "delivers each event" --> events
    cursormod -- "a cursor, or a State of one" --> interaction
    interaction -- "asks the host's own answer" --> cursorhosts
    cursorhosts -- "its own answer changed" --> interaction
    interaction -- "a host's answer changed" --> window
    window -- "resolves the cursor again" --> events
    events -- "the owner of the pointer" --> capture
    events -- "asks each widget up from the target" --> interaction
    events -- "the cursor to show" --> window
    window -- "shows a changed cursor" --> backend

    classDef endpoint fill:none
    class backend,window,cursorhosts,cursormod endpoint
```

#### A key reaches a handler

A key or text event, from the backend to the handler that takes it.

```mermaid
flowchart LR
    backend[the backend]
    window[the window]
    interaction["widgets/<br>interaction.py"]
    shortcuts["runtime/<br>shortcut_dispatch.py"]
    overlay[the overlay]
    navigator[the navigator]
    batching[observable/]

    backend -- "keyboard input" --> window
    window -- "batches the State writes of one event" --> batching
    window -- "keyboard input, along the focused chain" --> interaction
    window -- "a declined key, to the shortcut bindings" --> interaction
    window -- "whether a binding's widget is in the foreground" --> shortcuts
    window -- "a back action, along the focused chain" --> interaction
    window -- "closes the topmost entry" --> overlay
    window -- "pops a route" --> navigator

    classDef endpoint fill:none
    class backend,window,shortcuts,overlay,navigator,batching endpoint
```

#### The focus moves

The focus, from whoever asks for it to the node that takes it.

```mermaid
flowchart LR
    backend[the backend]
    window[the window]
    events["runtime/<br>app_events.py"]
    interaction["widgets/<br>interaction.py"]
    overlay[the overlay]
    blockers[the blockers]
    containers[the containers]
    roving[the roving widgets]
    assistive[the semantics tree]
    viewport[the scroll viewports]
    batching[observable/]

    backend -- "key events" --> window
    window -- "batches the State writes of a focus change" --> batching
    window -- "the open entries the keyboard reaches" --> overlay
    window -- "whether a subtree is hidden" --> blockers
    window -- "the children the walk descends into" --> containers
    window -- "moves the focus" --> interaction
    interaction -- "requests or gives up the focus" --> window
    interaction -- "the members of a stop group" --> window
    events -- "clears the focus a press left" --> window
    roving -- "how its parts share one stop" --> interaction
    interaction -- "moves a scope's current member" --> roving
    roving -- "reads how the user drives the app" --> window
    roving -- "clears its focus" --> window
    roving -- "scrolls an unbuilt item's slot on screen" --> viewport
    assistive -- "marks the input as the keyboard" --> window
    assistive -- "focuses a widget, or a part of it" --> interaction

    classDef endpoint fill:none
    class backend,window,overlay,blockers,containers,roving,assistive,viewport,batching endpoint
```

#### The focus settles after a layout

The focus, kept on a widget the user can reach, after each layout.

```mermaid
flowchart LR
    backend[the backend]
    window[the window]
    interaction["widgets/<br>interaction.py"]
    overlay[the overlay]
    blockers[the blockers]
    containers[the containers]
    viewport[the scroll viewports]
    settle[the settle]
    roving[the roving widgets]

    backend -- "settles the focus after the layout" --> window
    settle -- "settles the focus after its layout, as a frame does" --> window
    window -- "the open entries the keyboard reaches" --> overlay
    window -- "whether a subtree is hidden" --> blockers
    window -- "the children the walk descends into" --> containers
    window -- "the nodes of a scope's members" --> roving
    window -- "moves the focus" --> interaction
    window -- "scrolls a focus the keyboard gave on screen" --> viewport

    classDef endpoint fill:none
    class backend,window,overlay,blockers,containers,viewport,settle,roving endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `widgets/interaction.py` | the nodes a widget takes its input and focus through, and the hosts that carry them, such as the `InteractionRegion` a modifier wraps around a widget |
| `runtime/app_events.py` | the window's pointer dispatch: the target of each pointer event and file drop, and the cursor over it |
| `runtime/pointer.py` | `PointerCaptureManager`, the record of which widget owns each pointer, one per window |
| `widgeting/widget_input.py` | `InputHubMixin`, every widget's entry for a pointer event or a file drop, and its calls to capture the pointer |
| the backend | the loop that delivers the OS events and runs the frames: `backends/pyglet/runner.py`, `backends/pyglet/gpu_frame.py` and pyglet on the desktop, `backends/web/runner.py` in the browser ([APP_WINDOW.md](APP_WINDOW.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [WEB_TARGET.md](WEB_TARGET.md)) |
| the window | the one holder of the focused `FocusNode` and the entry of every input event: `runtime/window.py` and its drag area in `runtime/title_bar.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the hit test | the widget under a point: `widgeting/widget_kernel.py` and `widgeting/hit_participation.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [HIT_TESTING.md](HIT_TESTING.md)) |
| `widgeting/widget_lifecycle.py` | the unmount of a widget ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the scrollable | the widget that takes its pointer events in its own handler, without nodes: `layout/scrollable.py` ([LAYOUT.md](LAYOUT.md)) |
| the widgets that keep the focus on a press | the widgets that answer that a press inside them leaves the focus where it is: a design system's search container ([MATERIAL.md](MATERIAL.md)) |
| `observable/` | the batch that holds back the derivations a State write reaches until it ends: `observable/batching.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the interaction modifiers | the modifiers that give a widget input: `modifiers/focus.py`, `modifiers/clickable.py`, `modifiers/hover.py`, `modifiers/pointer_input.py`, `modifiers/drop_target.py`, `modifiers/cursor.py`, `modifiers/key_shortcut.py`, `modifiers/context_menu.py` and `modifiers/tooltip.py` ([MODIFIER.md](MODIFIER.md), [KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md)) |
| the host widgets | the widgets that inherit `InteractionHostMixin` directly, such as `widgets/clickable.py`, `widgets/editable_text.py`, `widgets/scrollbar.py` and a design system's widgets ([TEXT_EDITING.md](TEXT_EDITING.md), [LAYOUT.md](LAYOUT.md), [MATERIAL.md](MATERIAL.md)) |
| `modifiers/cursor.py` | the `cursor()` modifier, which sets the cursor a widget shows ([MODIFIER.md](MODIFIER.md)) |
| the hosts with a cursor of their own | the hosts that answer a cursor of their own when no `cursor()` is set, such as `widgets/clickable.py`, `widgets/editable_text.py` and a design system's text fields ([TEXT_EDITING.md](TEXT_EDITING.md), [MATERIAL.md](MATERIAL.md)) |
| `runtime/shortcut_dispatch.py` | the test that says whether a widget is in the foreground, for a shortcut binding ([KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md)) |
| the overlay | the entries a window shows above its content, and those among them the keyboard reaches: `overlay/overlay.py` ([OVERLAY.md](OVERLAY.md)) |
| the navigator | the routes of a window: `navigation/navigator.py` ([NAVIGATION.md](NAVIGATION.md)) |
| the blockers | the `FocusTraversalBlocker`s, which hide their subtree from Tab at times: `Clickable` in `widgets/clickable.py`, `Collapsible` in `layout/collapsible.py`, and `modifiers/block_focus_traversal.py`, which `modifiers/visible.py` uses ([LAYOUT.md](LAYOUT.md), [MODIFIER.md](MODIFIER.md)) |
| the containers | the children a walk descends into, narrowed by a container that keeps children mounted off screen: `widgeting/widget_children.py`, `layout/deck.py` and `navigation/navigator.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [LAYOUT.md](LAYOUT.md), [NAVIGATION.md](NAVIGATION.md)) |
| the roving widgets | a design system's widgets that move the focus among their parts, such as a menu, a slider and a list ([MATERIAL.md](MATERIAL.md)) |
| the semantics tree | the bridge that carries an action of assistive technology to a widget: `runtime/semantics_tree.py` ([ACCESSIBILITY.md](ACCESSIBILITY.md)) |
| the scroll viewports | the viewports that scroll a widget or a rect on screen: `layout/scroll_viewport.py` ([LAYOUT.md](LAYOUT.md)) |
| the settle | the passes a driver runs to bring the tree up to date outside a frame: `_interaction/action.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |

### Sequence

#### A Tab press

A Tab press, from the backend to the node it focuses.

```mermaid
sequenceDiagram
    participant B as the backend
    participant W as the window
    participant I as widgets/<br>interaction.py
    participant R as the roving widgets
    participant O as the overlay
    participant K as the blockers
    participant C as the containers

    B->>W: a Tab press
    opt a scope encloses the focused node
        W->>I: offers the Tab to the innermost scope around the focus
        I->>R: moves to the next member, or meets the boundary
    end
    alt the scope moved, or its policy took the Tab at the boundary
        W-->>B: consumed
    else the Tab leaves the scope, or no scope encloses the focused node
        W->>O: the open entries the keyboard reaches, where the walk goes
        W->>K: whether each subtree is hidden
        W->>C: the children to descend into
        W->>I: focuses the next stop in the Tab's direction, as the keyboard
        opt a scope encloses the next stop
            W->>I: enters the innermost scope around the next stop
            I->>R: makes the policy's entry member current
        end
    end
```

### Rules

- No pointer capture outlives the mount of its widget.
- The OS cursor changes only through the window's `_mouse_cursor_sink`. Only
  `_apply_mouse_cursor` calls it.
- Only `Window.request_focus` gives a `FocusNode` the focus, or takes it,
  while its owner is in a window.
- Only `FocusNode._set_focused` writes `InteractionState.focused`.
- `_last_input_source` is written by the window's pointer press dispatch,
  its key press dispatch and an action of assistive technology only.
- The Tab stops, the members of a `stop_group` and whether `_focused_node`
  is reachable all come from one walk: `_iter_focus_traversal` from each of
  `_focus_traversal_roots()`.
- A Tab press reaches the innermost `FocusScope` around `_focused_node`
  before the Tab stops are collected.
- Every backend hands every input event to the window's dispatch methods,
  never to a widget.
- `widgets/interaction.py` imports nothing from `runtime/`.
