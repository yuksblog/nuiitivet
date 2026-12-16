# Overlay

## The Overlay

An overlay shows a widget above the window's content until it is closed. It
tells the code that showed the widget how it ended.

### Structure

#### A widget finds its overlay

A lookup from a mounted widget to the overlay of its window.

```mermaid
flowchart LR
    lookups[the lookups]
    overlay["overlay/<br>overlay.py"]
    ctxlookup[the context lookup]
    window[the window]

    lookups -- "resolve the overlay from a mounted widget" --> overlay
    overlay -- "finds an Overlay ancestor, or the window" --> ctxlookup
    overlay -- "takes the window's overlay" --> window

    classDef endpoint fill:none
    class lookups,ctxlookup,window endpoint
```

#### A ViewModel reaches the overlay

A ViewModel's overlay, from its type to the window's overlay each call
reaches.

```mermaid
flowchart LR
    code[the app's code]
    protocols["overlay/<br>protocols.py"]
    overlay["overlay/<br>overlay.py"]
    proxy["overlay/<br>proxy.py"]

    code -- "types the overlay a ViewModel takes" --> protocols
    code -- "asks for a stand-in made from a widget" --> overlay
    overlay -- "makes the stand-in" --> proxy
    code -- "calls the overlay through the stand-in" --> proxy
    proxy -- "forwards each call to the overlay it resolves" --> overlay

    classDef endpoint fill:none
    class code endpoint
```

#### An entry is shown

An entry, from the code that shows its content to its layer on screen.

```mermaid
flowchart LR
    callers[the callers]
    dsoverlay[the design system's overlay]
    resolver["overlay/<br>intent_resolver.py"]
    overlay["overlay/<br>overlay.py"]
    entry["overlay/<br>overlay_entry.py"]
    handle["overlay/<br>overlay_handle.py"]
    aware["overlay/<br>overlay_aware.py"]
    kernel[the transition kernel]
    lstack["layout/<br>stack.py"]
    clock[the clock]

    callers & dsoverlay -- "show content" --> overlay
    dsoverlay -- "turns an intent into its widget" --> resolver
    overlay -- "makes each entry with the builder of its layer" --> entry
    overlay -- "makes a handle per entry" --> handle
    overlay -- "hands the content its handle" --> aware
    overlay -- "tracks the layer's enter and runs its motion" --> kernel
    overlay -- "adds the layer's widget, newest on top" --> lstack
    overlay -- "schedules the timeout" --> clock

    classDef endpoint fill:none
    class callers,dsoverlay,kernel,lstack,clock endpoint
```

#### The content is placed

An entry's content, from where its code asks it to sit to its place on
screen.

```mermaid
flowchart LR
    callers[the callers]
    dsoverlay[the design system's overlay]
    overlay["overlay/<br>overlay.py"]
    composer["overlay/<br>layer_composer.py"]
    position["overlay/<br>overlay_position.py"]
    pointer[the pointer events]
    alignment["layout/<br>alignment.py"]
    measure["layout/<br>measure.py"]

    callers & dsoverlay -- "choose where the content sits" --> position
    overlay -- "hands the composer where the content sits" --> composer
    composer -- "places the content it paints" --> position
    position -- "reads an anchor's rect at each layout" --> callers
    position -- "reads where a pointer event happened" --> pointer
    position -- "reads an anchor in the nine points" --> alignment
    position -- "measures the content" --> measure

    classDef endpoint fill:none
    class callers,dsoverlay,pointer,alignment,measure endpoint
```

#### The content stays off the obstacles

The widgets an entry's content placed to avoid them moves off, from their
marks to the rects the content reads.

```mermaid
flowchart LR
    markers[the obstacle markers]
    tree[the widget tree]
    obstacles["overlay/<br>obstacles.py"]
    overlay["overlay/<br>overlay.py"]
    position["overlay/<br>overlay_position.py"]
    onscreen[the on-screen test]
    utils["layout/<br>layout_utils.py"]

    markers -- "mark a widget as an obstacle, or clear the mark" --> obstacles
    tree -- "keeps an obstacle registered while it is mounted" --> obstacles
    obstacles -- "resolves the overlay an obstacle registers with" --> overlay
    position -- "reads the rects of the obstacles that count, at each layout" --> obstacles
    obstacles -- "reads each obstacle's rect" --> tree
    obstacles -- "asks whether an obstacle is on screen" --> onscreen
    position -- "has its content placed again when those rects move" --> utils

    classDef endpoint fill:none
    class markers,tree,onscreen,utils endpoint
```

#### A layer is composed

One entry's layer, from its content to the backdrop, the blocking layer and
the content stacked, each with the hits it takes.

```mermaid
flowchart LR
    callers[the callers]
    dsoverlay[the design system's overlay]
    overlay["overlay/<br>overlay.py"]
    composer["overlay/<br>layer_composer.py"]
    boxw["widgets/<br>box.py"]
    hitpart["widgeting/<br>hit_participation.py"]
    nodes["widgets/<br>interaction.py"]
    lstack["layout/<br>stack.py"]

    dsoverlay -- "gives the overlay its composer" --> overlay
    overlay -- "has each layer painted, with its content and its motion" --> composer
    overlay -- "paints the backdrop when it was given no composer" --> boxw
    overlay -- "wraps the backdrop and the blocking layer, each with whether it takes a hit" --> hitpart
    overlay -- "turns a tap on the blocking layer into an outside tap" --> nodes
    overlay -- "reads the rect the blocking layer leaves open, at each hit" --> callers
    overlay -- "stacks the backdrop, the blocking layer and the content" --> lstack

    classDef endpoint fill:none
    class callers,dsoverlay,boxw,hitpart,nodes,lstack endpoint
```

#### An entry ends

An entry, from a close or a dismissal to the result its handle hands back.

```mermaid
flowchart LR
    callers[the callers]
    window[the window]
    nodes["widgets/<br>interaction.py"]
    clock[the clock]
    tree[the widget tree]
    handle["overlay/<br>overlay_handle.py"]
    result["overlay/<br>result.py"]
    overlay["overlay/<br>overlay.py"]
    entry["overlay/<br>overlay_entry.py"]
    backhandlers[the back handlers]
    tasks[the framework's tasks]
    kernel[the transition kernel]
    lstack["layout/<br>stack.py"]

    callers -- "close an entry, or ask to, through its handle" --> handle
    callers -- "learn how their entry ended" --> handle
    callers -- "close the topmost entry, or the one holding a widget" --> overlay
    handle -- "closes its entry, or asks to" --> overlay
    window -- "asks to close the topmost entry for a back action" --> overlay
    nodes -- "reports an outside tap" --> overlay
    clock -- "fires the timeout" --> overlay
    tree -- "unmounts the overlay with the window's root" --> overlay
    overlay -- "asks the content before a dismissal" --> backhandlers
    overlay -- "awaits an async answer as a task" --> tasks
    overlay -- "settles how the entry ended" --> handle
    overlay -- "states how each entry ended" --> result
    overlay -- "cancels the timeout of an entry closed first" --> clock
    overlay -- "runs the layer's exit" --> kernel
    kernel -- "disposes the layer as its exit ends" --> overlay
    overlay -- "disposes the entry, which unmounts the content" --> entry
    overlay -- "removes the layer's widget" --> lstack

    classDef endpoint fill:none
    class callers,window,nodes,clock,tree,backhandlers,tasks,kernel,lstack endpoint
```

#### The keyboard stops at an entry

A key, held back by the open entries from the widgets below them.

```mermaid
flowchart LR
    window[the window]
    shortcuts["runtime/<br>shortcut_dispatch.py"]
    overlay["overlay/<br>overlay.py"]

    window -- "asks for the entry that traps the keyboard, which the keys do not pass" --> overlay
    window -- "asks for the topmost entry, which takes a back action first" --> overlay
    shortcuts -- "asks whether an entry that traps the keyboard is above a widget" --> overlay

    classDef endpoint fill:none
    class window,shortcuts endpoint
```

#### A test or an agent reads the open entries

What is open, read by a test or an agent without changing what is on
screen.

```mermaid
flowchart LR
    harness[the test harness]
    bridge[the dev bridge]
    overlay["overlay/<br>overlay.py"]
    entry["overlay/<br>overlay_entry.py"]

    harness -- "lists the open entries" --> overlay
    harness -- "reads each one's content, without building it" --> entry
    bridge -- "asks whether the overlay draws anything" --> overlay

    classDef endpoint fill:none
    class harness,bridge endpoint
```

#### A reload carries an entry

An entry shown from an intent, from the old overlay to the one a reload
rebuilds.

```mermaid
flowchart LR
    dev[the dev runner]
    dsoverlay[the design system's overlay]
    overlay["overlay/<br>overlay.py"]
    resolver["overlay/<br>intent_resolver.py"]
    handle["overlay/<br>overlay_handle.py"]

    dsoverlay -- "records a modal entry shown from an intent, with its replay" --> overlay
    dev -- "carries the recorded entries across a reload" --> overlay
    overlay -- "replays a record on the rebuilt overlay" --> dsoverlay
    dsoverlay -- "resolves an intent made before the reload" --> resolver
    overlay -- "hands the old handle to the new entry" --> handle

    classDef endpoint fill:none
    class dev,dsoverlay endpoint
```

#### A restart carries an entry

An entry shown from an intent, from its record to its replay in a new
process.

```mermaid
flowchart LR
    dev[the dev runner]
    dsoverlay[the design system's overlay]
    overlay["overlay/<br>overlay.py"]
    handle["overlay/<br>overlay_handle.py"]
    aware["overlay/<br>overlay_aware.py"]

    dsoverlay -- "records a modal entry shown from an intent, with its replay" --> overlay
    dev -- "reads the recorded entries" --> overlay
    dev -- "asks whether a handle is awaited or held" --> handle
    dev -- "finds the content's own hold on its handle" --> aware
    dev -- "replays a recorded entry in the new process" --> dsoverlay

    classDef endpoint fill:none
    class dev,dsoverlay endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `overlay/overlay.py` | `Overlay`, the entries one window shows above its content, each with its layer, its input and how it ended, the class a design system's overlay subclasses |
| `overlay/overlay_entry.py` | `OverlayEntry`, which builds an entry's layer on demand and unmounts it at its disposal |
| `overlay/overlay_handle.py` | `OverlayHandle`, which closes its entry and is awaited for how it ended; `disposed_handle()`, a handle already ended |
| `overlay/result.py` | `OverlayResult`, the value an entry ended with, and `OverlayDismissReason`, how it ended |
| `overlay/overlay_aware.py` | `OverlayAware`, the mixin of a content widget that holds its own handle |
| `overlay/layer_composer.py` | `OverlayLayerComposer`, the contract a design system paints a layer to, with the facts it gets and the paint it returns |
| `overlay/overlay_position.py` | `OverlayPosition`, where an entry's content sits: aligned in the window, anchored to a rect, or at a point |
| `overlay/obstacles.py` | the obstacles an entry's content placed to avoid them moves off, each registered with its overlay while mounted |
| `overlay/proxy.py` | `OverlayProxy`, the stand-in `Overlay.proxy` makes from a widget, which a design system's stand-in extends |
| `overlay/protocols.py` | `OverlayProtocol`, the core surface a ViewModel is typed against, which a design system's surface extends |
| `overlay/intent_resolver.py` | `IntentResolver` and `MappingIntentResolver`, which turn an intent into the widget that shows it |
| the lookups | the code that resolves the overlay from a widget, such as the app's code, `modifiers/popup.py`, `menubar/bar.py` and `runtime/shortcut_dispatch.py` ([MODIFIER.md](MODIFIER.md), [MENU_BAR.md](MENU_BAR.md), [KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md)) |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the callers | the code that shows content on the overlay or ends an entry, such as the app's code, `modifiers/popup.py` with the tooltip and the context menu built on it, `menubar/bar.py`, the reload error banner in `dev/error_overlay.py`, and a design system's overlay, submenus and widgets ([MODIFIER.md](MODIFIER.md), [MENU_BAR.md](MENU_BAR.md), [HOT_RELOAD.md](HOT_RELOAD.md), [MATERIAL.md](MATERIAL.md)) |
| the design system's overlay | the `Overlay` subclass a design system adds, with its shortcuts, its composer and its intents: [MATERIAL.md](MATERIAL.md) |
| the window | the holder of a window's overlay, which asks it what holds the keyboard back: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the context lookup | the walk up from a widget behind `Overlay.of`: `widgeting/context_lookup.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the transition kernel | which layers enter, stay and exit, and the motion of each: `transition/stack.py`, `transition/engine.py`, `transition/state.py` and `transition/spec.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| `layout/stack.py` | `Stack`, which paints its children in order and hit-tests them the last first ([LAYOUT.md](LAYOUT.md)) |
| the clock | the installed clock every timer runs on: `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| `widgets/box.py` | `Box`, which paints the backdrop of the overlay's own composer ([BOX.md](BOX.md)) |
| the pointer events | the event a pointer callback receives: `input/pointer.py` |
| `layout/alignment.py` | the nine-point vocabulary an anchor is read in ([LAYOUT.md](LAYOUT.md)) |
| `layout/measure.py` | the measure of a widget's preferred size ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| `widgeting/hit_participation.py` | `HitParticipationBox`, which fixes whether a hit descends to its child and whether the box takes it ([HIT_TESTING.md](HIT_TESTING.md)) |
| `widgets/interaction.py` | the region that turns a press into a click ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the widget tree | the root and the widgets below it, mounted, measured and painted through `widgeting/widget.py` and `widgeting/widget_lifecycle.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the back handlers | the root of an entry's content, which may refuse a dismissal or hand the question to its child: `modifiers/will_pop.py`, `widgets/box.py` and `widgeting/widget_builder.py` ([MODIFIER.md](MODIFIER.md), [BOX.md](BOX.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the framework's tasks | where the framework's tasks are born: `widgeting/callbacks.py` ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| `runtime/shortcut_dispatch.py` | the test that decides whether a shortcut's widget is in the foreground ([KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md)) |
| the test harness | the app a test drives, which names what is open: `testing/harness.py` ([TESTING.md](TESTING.md)) |
| the dev bridge | the picking that drops what draws nothing: `_interaction/perception.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the on-screen test | the test of whether a widget is on screen, not on a hidden page or under a covered route: `_interaction/perception.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the obstacle markers | the code that marks a widget as an obstacle: `modifiers/overlay_obstacle.py` and a design system's widgets, such as its FABs and toolbars ([MATERIAL.md](MATERIAL.md)) |
| `layout/layout_utils.py` | the frame's layout, which places again a widget whose inputs moved ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the dev runner | the runner of an app under hot reload, which carries the recorded entries across a reload or a restart: `dev/controller.py`, `dev/overlay_snapshot.py` and `dev/restart.py` ([HOT_RELOAD.md](HOT_RELOAD.md)) |

### Sequence

One entry, from a close or a dismissal to its removal.

```mermaid
sequenceDiagram
    participant C as the callers
    participant W as the window
    participant I as widgets/<br>interaction.py
    participant T as the clock
    participant H as overlay/<br>overlay_handle.py
    participant O as overlay/<br>overlay.py
    participant S as the back handlers
    participant K as the transition kernel
    participant N as overlay/<br>overlay_entry.py
    participant L as layout/<br>stack.py

    alt a close
        C->>H: closes the entry
        H->>O: closes its entry
    else a close through the overlay
        C->>O: closes the topmost entry, or the one holding a widget
    else the timeout
        T->>O: fires the timeout
    else a request to close
        C->>H: asks to close the entry
        H->>O: asks to close its entry
    else an outside tap
        I->>O: reports an outside tap
    else a back action
        W->>O: asks to close the topmost entry
    end
    opt a request, an outside tap or a back action, which goes on only if the content lets it
        O->>S: asks whether the content lets the entry close
        S->>O: lets the entry close
    end
    O->>H: settles how the entry ended
    O->>T: cancels the timeout, if the entry has one
    O->>K: marks the layer exiting
    opt the layer has a transition and the overlay is mounted
        O->>K: starts the exit motion
        K->>O: the exit motion ends
    end
    O->>K: completes the exit
    K->>O: disposes the layer, which stops its motion
    O->>N: disposes the entry, which unmounts the content
    O->>L: removes the layer's widget
```

### Rules

- `overlay/` imports no design system's package and nothing from
  `navigation/`.
- Every path that takes an entry out of `Overlay._entry_to_layer` settles
  the entry's outcome in the same call, unless the entry is in
  `_carried_entries`.
- `Overlay._carried_entries` holds its entries weakly.
- The window's focus walk and the shortcut dispatch ask for the entry that
  traps the keyboard, never `occluding_content_widget()`: an entry with a
  `passthrough_rect` leaves its anchor reachable to the pointer, and the
  keyboard agrees.
- `overlay/obstacles.py` holds every widget weakly: the keys of `_MARKS`,
  the overlays and the obstacles of `_REGISTRY`, and the widget and the
  overlay of each mark.
- A shortcut an `Overlay` subclass adds, which shows a modal entry from an
  intent, records the entry with `_record_for_restore`.
- The framework holds the handle of an entry recorded with
  `_record_for_restore` only in the entry's `_ShowRecord` and in its
  content's `_overlay_handle`.
