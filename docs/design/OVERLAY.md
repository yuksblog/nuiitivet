# Overlay

## The Overlay

An overlay shows a widget above the window's content until it is closed. It
tells the code that showed the widget how it ended.

### Structure

#### A widget finds its overlay

A lookup from a widget, at once or through a stand-in kept for later.

```mermaid
flowchart LR
    code[the app's code]
    popups[the popups]
    window[the window]
    overlay["overlay/<br>overlay.py"]
    proxy["overlay/<br>proxy.py"]
    protocols["overlay/<br>protocols.py"]
    lookup[the context lookup]

    code -- "resolves the overlay from a mounted widget" --> overlay
    code -- "keeps a stand-in made from a widget" --> proxy
    code -- "types the overlay a ViewModel takes" --> protocols
    popups -- "resolve the window's overlay" --> overlay
    window -- "builds the overlay from its factory" --> overlay
    overlay -- "makes the stand-in" --> proxy
    proxy -- "forwards each call to the overlay it resolves" --> overlay
    overlay -- "finds an Overlay ancestor, or the window" --> lookup
    overlay -- "takes the window's overlay" --> window

    classDef endpoint fill:none
    class code,popups,window,lookup endpoint
```

#### An entry is shown

An entry, from the code that shows its content to its layer on screen.

```mermaid
flowchart LR
    code[the app's code]
    popups[the popups]
    dev[the dev runner]
    dsoverlay[the design system's overlay]
    resolver["overlay/<br>intent_resolver.py"]
    overlay["overlay/<br>overlay.py"]
    entry["overlay/<br>overlay_entry.py"]
    handle["overlay/<br>overlay_handle.py"]
    aware["overlay/<br>overlay_aware.py"]
    kernel[the transition kernel]
    lstack["layout/<br>stack.py"]
    clock[the clock]

    code -- "shows a widget" --> overlay
    popups -- "show content anchored to a widget" --> overlay
    dev -- "shows the error banner" --> overlay
    dsoverlay -- "shows its shortcuts' content" --> overlay
    dsoverlay -- "turns an intent into its widget" --> resolver
    overlay -- "keeps each entry" --> entry
    overlay -- "makes a handle per entry" --> handle
    overlay -- "hands the content its handle" --> aware
    overlay -- "tracks the layer's enter and runs its motion" --> kernel
    overlay -- "adds the layer's widget, newest on top" --> lstack
    overlay -- "schedules the timeout" --> clock

    classDef endpoint fill:none
    class code,popups,dev,dsoverlay,kernel,lstack,clock endpoint
```

#### A layer is composed

One entry's layer, from its content to the backdrop, the blocking layer and
the content stacked.

```mermaid
flowchart LR
    code[the app's code]
    popups[the popups]
    dsoverlay[the design system's overlay]
    overlay["overlay/<br>overlay.py"]
    composer["overlay/<br>layer_composer.py"]
    box["widgets/<br>box.py"]
    position["overlay/<br>overlay_position.py"]
    pointer[the pointer events]
    alignment["layout/<br>alignment.py"]
    measure["layout/<br>measure.py"]
    hitpart["widgeting/<br>hit_participation.py"]
    nodes[the interaction nodes]
    lstack["layout/<br>stack.py"]

    dsoverlay -- "gives the overlay its composer" --> overlay
    overlay -- "has each layer's backdrop and content painted" --> composer
    overlay -- "paints the backdrop when it was given no composer" --> box
    code & popups -- "choose where the content sits" --> position
    overlay -- "wraps the content where it was asked to sit" --> position
    position -- "reads where a pointer event happened" --> pointer
    position -- "reads an anchor in the nine points" --> alignment
    position -- "measures the content" --> measure
    overlay -- "decides whether the backdrop or the blocking layer catches a hit" --> hitpart
    overlay -- "turns a tap on the blocking layer into an outside tap" --> nodes
    overlay -- "stacks the backdrop, the blocking layer and the content" --> lstack

    classDef endpoint fill:none
    class code,popups,dsoverlay,box,pointer,alignment,measure,hitpart,nodes,lstack endpoint
```

#### An entry ends

An entry, from a close or a dismissal to the result its handle hands back.

```mermaid
flowchart LR
    code[the app's code]
    content[the content]
    popups[the popups]
    dev[the dev runner]
    window[the window]
    nodes[the interaction nodes]
    handle["overlay/<br>overlay_handle.py"]
    result["overlay/<br>result.py"]
    overlay["overlay/<br>overlay.py"]
    entry["overlay/<br>overlay_entry.py"]
    willpop[the will_pop scopes]
    tasks[the async work]
    kernel[the transition kernel]
    lstack["layout/<br>stack.py"]
    clock[the clock]

    code -- "closes its entry, or asks to" --> handle
    code -- "awaits how its entry ended" --> handle
    code -- "closes the topmost entry, or the one holding a widget" --> overlay
    content -- "closes its own entry through its handle" --> handle
    content -- "closes the entry that holds it" --> overlay
    popups -- "close their entry" --> handle
    popups -- "follow their entry to its end" --> handle
    dev -- "closes the error banner" --> overlay
    handle -- "closes its entry, or asks to" --> overlay
    window -- "asks to close the topmost entry for a back action" --> overlay
    window -- "unmounts the overlay with its root" --> overlay
    nodes -- "reports an outside tap" --> overlay
    clock -- "fires the timeout" --> overlay
    overlay -- "asks whether the content lets a dismissal through" --> willpop
    overlay -- "awaits an answer that takes time" --> tasks
    overlay -- "settles how the entry ended" --> handle
    overlay -- "states how each entry ended" --> result
    overlay -- "cancels the timeout of an entry closed first" --> clock
    overlay -- "runs the layer's exit" --> kernel
    kernel -- "disposes a layer as it leaves" --> overlay
    overlay -- "disposes the entry, which unmounts the content" --> entry
    overlay -- "removes the layer's widget" --> lstack

    classDef endpoint fill:none
    class code,content,popups,dev,window,nodes,willpop,tasks,kernel,lstack,clock endpoint
```

#### The open entries are asked about

The open entries, as the input, the tests and the dev tools see them.

```mermaid
flowchart LR
    pointer[the pointer dispatch]
    window[the window]
    shortcuts["runtime/<br>shortcut_dispatch.py"]
    harness[the test harness]
    bridge[the dev bridge]
    overlay["overlay/<br>overlay.py"]
    entry["overlay/<br>overlay_entry.py"]

    pointer -- "hit-tests the layers, the newest first" --> overlay
    window -- "asks for the blocking entry, where the Tab walk and a back action stop" --> overlay
    window -- "asks for the topmost entry's content, for a back claimant" --> overlay
    shortcuts -- "asks whether a blocking entry is above a widget" --> overlay
    harness -- "lists the open entries" --> overlay
    harness -- "reads each one's content, without building it" --> entry
    bridge -- "asks whether the overlay draws anything" --> overlay

    classDef endpoint fill:none
    class pointer,window,shortcuts,harness,bridge endpoint
```

#### A reload carries an entry

An entry shown from an intent, from its record to its replay after a reload
or a restart.

```mermaid
flowchart LR
    dev[the dev runner]
    dsoverlay[the design system's overlay]
    overlay["overlay/<br>overlay.py"]
    resolver["overlay/<br>intent_resolver.py"]
    handle["overlay/<br>overlay_handle.py"]
    aware["overlay/<br>overlay_aware.py"]

    dsoverlay -- "records a modal entry shown from an intent, with its replay" --> overlay
    dev -- "carries the recorded entries across a reload" --> overlay
    dev -- "writes the recorded entries into a restart's snapshot" --> overlay
    overlay -- "replays a record on the rebuilt overlay" --> dsoverlay
    dev -- "replays a recorded entry in the new process" --> dsoverlay
    dsoverlay -- "resolves an intent made before the reload" --> resolver
    overlay -- "hands the old handle to the new entry" --> handle
    dev -- "tells an awaited or held handle from a free one" --> handle
    dev -- "finds the content's own hold on its handle" --> aware

    classDef endpoint fill:none
    class dev,dsoverlay endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `overlay/overlay.py` | `Overlay`, the entries one window shows above its content, each with its layer, its input and how it ended, the class a design system's overlay subclasses |
| `overlay/overlay_entry.py` | `OverlayEntry`, which builds an entry's widget on demand and unmounts it at its disposal |
| `overlay/overlay_handle.py` | `OverlayHandle`, which closes its entry and is awaited for how it ended; `disposed_handle()`, a handle already ended |
| `overlay/result.py` | `OverlayResult`, the value an entry ended with and the `OverlayDismissReason` |
| `overlay/overlay_aware.py` | `OverlayAware`, the mixin of a content widget that holds its own handle |
| `overlay/layer_composer.py` | `OverlayLayerComposer`, the contract a design system paints a layer to, with the facts it gets and the paint it returns |
| `overlay/overlay_position.py` | `OverlayPosition`, where an entry's content sits: aligned in the window, anchored to a rect, or at a point |
| `overlay/proxy.py` | `OverlayProxy`, the stand-in `Overlay.proxy` makes from a widget, which a design system's stand-in extends |
| `overlay/protocols.py` | `OverlayProtocol`, the core surface a ViewModel is typed against, which a design system's surface extends |
| `overlay/intent_resolver.py` | `IntentResolver` and `MappingIntentResolver`, which turn an intent into the widget that shows it |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the content | the widget an entry shows, which may close its own entry: a widget of the app's or of a design system's ([MATERIAL.md](MATERIAL.md)) |
| the design system's overlay | the `Overlay` subclass a design system adds, with its shortcuts and its composer: [MATERIAL.md](MATERIAL.md) |
| the popups | the widgets that show content anchored to themselves: `modifiers/popup.py`, with `modifiers/tooltip.py` and `modifiers/context_menu.py` built on it, `menubar/bar.py` for a menu, and a design system's submenu ([MODIFIER.md](MODIFIER.md), [MENU_BAR.md](MENU_BAR.md), [MATERIAL.md](MATERIAL.md)) |
| the window | the holder of a window's overlay, which builds it beside the navigator and asks it what blocks the keyboard: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the context lookup | the walk up from a widget behind `Overlay.of`: `widgeting/context_lookup.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the dev runner | the runner of an app under hot reload, which shows its error banner and carries the recorded entries: `dev/error_overlay.py`, `dev/controller.py`, `dev/overlay_snapshot.py` and `dev/restart.py` ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the transition kernel | which layers enter, stay and exit, and the motion of each: `transition/stack.py`, `transition/engine.py`, `transition/state.py` and `transition/spec.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| `layout/stack.py` | `Stack`, which paints its children in order and hit-tests them the last first ([LAYOUT.md](LAYOUT.md)) |
| `widgets/box.py` | `Box`, which paints the backdrop of the overlay's own composer ([BOX_MODEL.md](BOX_MODEL.md)) |
| the pointer events | the event a pointer callback receives: `input/pointer.py` |
| `layout/alignment.py` | the nine-point vocabulary an anchor is read in ([LAYOUT.md](LAYOUT.md)) |
| `layout/measure.py` | the measure of a widget's preferred size ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| `widgeting/hit_participation.py` | `HitParticipationBox`, which decides whether a hit descends to its child and whether the box catches it ([HIT_TESTING.md](HIT_TESTING.md)) |
| the interaction nodes | the region that turns a press into a click: `widgets/interaction.py` ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the will_pop scopes | the widgets that may refuse a dismissal: `modifiers/will_pop.py`, and `widgets/box.py` and `widgeting/widget_builder.py`, which hand the question down to it ([MODIFIER.md](MODIFIER.md), [BOX_MODEL.md](BOX_MODEL.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the async work | the tasks the framework runs a coroutine as: `widgeting/callbacks.py` ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| the clock | the installed clock every timer runs on: `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the pointer dispatch | the path a pointer event takes to the widget under it: `runtime/app_events.py` ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| `runtime/shortcut_dispatch.py` | says whether a widget is in the foreground, for a shortcut binding ([KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md)) |
| the test harness | the app a test drives, which names what is open: `testing/harness.py` ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md)) |
| the dev bridge | the picking that drops what draws nothing: `_interaction/perception.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |

### Sequence

#### A close

One entry, from a close or a dismissal to its removal.

```mermaid
sequenceDiagram
    participant C as the app's code
    participant W as the window
    participant I as the interaction nodes
    participant T as the clock
    participant H as overlay/<br>overlay_handle.py
    participant O as overlay/<br>overlay.py
    participant S as the will_pop scopes
    participant K as the transition kernel
    participant N as overlay/<br>overlay_entry.py
    participant L as layout/<br>stack.py

    alt a close
        C->>H: closes the entry
        H->>O: closes its entry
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
    opt a request, an outside tap or a back action
        O->>S: asks whether the content lets the entry close, and stops here if it refuses
    end
    O->>H: settles how the entry ended
    O->>T: cancels the timeout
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

#### A carry

The entries shown from an intent, from the old overlay to the rebuilt one
across a reload.

```mermaid
sequenceDiagram
    participant D as the dev runner
    participant W as the window
    participant O as overlay/<br>overlay.py (old)
    participant N as overlay/<br>overlay.py (new)
    participant S as the design system's overlay
    participant H as overlay/<br>overlay_handle.py

    D->>O: snapshots the recorded entries, which become carried
    D->>W: commits the rebuilt tree
    W->>O: unmounts the old overlay
    O->>H: settles each entry not carried, with DISPOSED
    D->>N: shows the recorded entries again
    loop each record, bottom to top
        N->>S: replays the record
        S->>N: shows the entry
        N->>H: hands the old handle to the new entry
    end
    D->>N: ends the carry
    N->>H: completes each carried handle that no open entry holds, with DISPOSED
```

### Rules

- `overlay/` imports no design system's package and nothing from
  `navigation/`.
- Every path that takes an entry out of `Overlay._entry_to_layer` settles
  the entry's outcome in the same call, unless the entry is in
  `_carried_entries`.
- `Overlay._carried_entries` holds its entries weakly.
- `Overlay.show` hands an `OverlayAware` content its handle before the
  layer's widget is built.
- A shortcut an `Overlay` subclass adds, which shows a modal entry from an
  intent, records the entry with `_record_for_restore`.
- `OverlayHandle.__await__` is the one caller of `_Outcome.future()`.
- The overlay holds an entry's handle only in the entry's `_ShowRecord`.
- `OverlayAware` holds its handle in `_overlay_handle`.
