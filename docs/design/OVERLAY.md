# Overlay

An overlay shows a widget above the window's content until it is closed. It
tells the code that showed the widget how it ended.

## Overview

### Structure

```mermaid
flowchart LR
    overlay[The Overlay]
    layer[The Layer]
    handle[The Handle]
    material[The Material Overlay]
    plain[The Plain Widgets]
    window["runtime/<br>window.py"]
    shortcuts["runtime/<br>shortcut_dispatch.py"]
    kernel["transition/"]
    snapshot["dev/<br>overlay_snapshot.py"]
    restart["dev/<br>restart.py"]
    app[the app]

    app -- "Overlay.of()<br>Overlay.proxy()<br>show()<br>close()" --> overlay
    app -- "close()<br>request_close()<br>await" --> handle
    app -- "aligned()<br>anchored()<br>at_point()<br>at_pointer()" --> layer
    window -- "overlay_factory()<br>has_entries()<br>topmost_content_widget()<br>occluding_content_widget()<br>async_request_close_topmost()" --> overlay
    overlay -- "_overlay" --> window
    shortcuts -- "Overlay.of()<br>occluding_content_widget()<br>_LayerStack.is_blocked_above()" --> overlay
    overlay -- "compose()<br>make_position_content()" --> layer
    layer -- "OverlayLayerPaint" --> overlay
    overlay -- "OverlayHandle()<br>settle()" --> handle
    handle -- "_close_entry()<br>_request_dismiss_entry()" --> overlay
    overlay -- "StackRuntime<br>TransitionEngine" --> kernel
    material -- "is a<br>show()<br>close()<br>_record_for_restore()<br>MappingIntentResolver()" --> overlay
    overlay -- "replay()" --> material
    material -- "is a<br>aligned()" --> layer
    material -- "disposed_handle()" --> handle
    plain -- "Overlay.of()<br>close()" --> overlay
    snapshot -- "snapshot_stack()<br>restore_stack()<br>end_carry()" --> overlay
    restart -- "_intent_records()" --> overlay
    restart -- "replay()" --> material
    restart -- "_outcome<br>_overlay_handle" --> handle

    classDef endpoint fill:none
    class window,shortcuts,kernel,snapshot,restart,app endpoint
```

| Module | Role |
| --- | --- |
| The Overlay | keeps the entries in a stack of layers, assembles each layer, routes input to it, resolves which overlay a widget shows on |
| The Layer | the protocol a design system paints a layer through, and where the content sits |
| The Handle | closes an entry and reports how it ended |
| The Material Overlay | adds the MD3 shortcuts, the intents and the scrim |
| The Plain Widgets | the plain design system's dialog, loading dialog and toast |
| `runtime/window.py` | builds the overlay from its factory beside the navigator, sends it the back action, asks what blocks the keyboard ([APP_WINDOW.md](APP_WINDOW.md)) |
| `runtime/shortcut_dispatch.py` | asks whether an entry blocks the widget a keyboard shortcut targets ([KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md)) |
| `transition/` | the stack runtime and the transition engine, which the navigator runs on too ([NAVIGATION.md](NAVIGATION.md)) |
| `dev/overlay_snapshot.py` | carries the entries shown from an intent across a hot reload ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| `dev/restart.py` | writes the entries shown from an intent into an agent's snapshot, and shows them again in the new process ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the app | shows entries, closes them, awaits their handles |

### Promises

- `overlay/` imports nothing from `navigation/`. Both import `transition/`.
- `overlay/` imports nothing from `material/`.

## The Overlay

The overlay owns its entries: the order they paint in, when their widgets
mount, and which input reaches them.

### Structure

```mermaid
flowchart LR
    overlay["overlay/<br>overlay.py"]
    proxy["overlay/<br>proxy.py"]
    protocols["overlay/<br>protocols.py"]
    entry["overlay/<br>overlay_entry.py"]
    resolver["overlay/<br>intent_resolver.py"]
    stackrt["transition/<br>stack.py"]
    engine["transition/<br>engine.py"]
    layout["layout/<br>stack.py"]
    lookup["widgeting/<br>context_lookup.py"]
    hit["widgeting/<br>hit_participation.py"]
    interaction["widgets/<br>interaction.py"]
    composer["overlay/<br>layer_composer.py"]
    position["overlay/<br>overlay_position.py"]
    handle["overlay/<br>overlay_handle.py"]
    result["overlay/<br>result.py"]
    aware["overlay/<br>overlay_aware.py"]
    willpop["modifiers/<br>will_pop.py"]
    clock["observable/<br>runtime.py"]
    moverlay["material/<br>overlay.py"]
    window["runtime/<br>window.py"]
    shortcuts["runtime/<br>shortcut_dispatch.py"]
    snapshot["dev/<br>overlay_snapshot.py"]
    restart["dev/<br>restart.py"]
    app[the app]

    app -- "Overlay.of()<br>Overlay.proxy()<br>show()<br>close()" --> overlay
    app -- "close()" --> proxy
    overlay -- "OverlayProxy()" --> proxy
    proxy -- "Overlay.of()<br>close()" --> overlay
    proxy -- "is a" --> lookup
    proxy -- "OverlayProtocol" --> protocols
    overlay -- "OverlayProtocol" --> protocols
    overlay -- "find_provider()<br>find_window()" --> lookup
    overlay -- "_overlay" --> window
    window -- "overlay_factory()<br>has_entries()<br>topmost_content_widget()<br>occluding_content_widget()<br>async_request_close_topmost()" --> overlay
    shortcuts -- "Overlay.of()<br>occluding_content_widget()<br>_LayerStack.is_blocked_above()" --> overlay
    overlay -- "OverlayEntry()<br>build_widget()<br>dispose()" --> entry
    overlay -- "push()<br>mark_active()<br>mark_exiting()<br>begin_pop()<br>complete_exit()" --> stackrt
    stackrt -- "dispose()" --> overlay
    overlay -- "start()" --> engine
    overlay -- "Stack<br>add_child()<br>remove_child()" --> layout
    overlay -- "OverlayLayerCompositionContext<br>compose()" --> composer
    composer -- "OverlayLayerPaint" --> overlay
    overlay -- "make_position_content()" --> position
    overlay -- "HitParticipationBox" --> hit
    overlay -- "ensure_interaction_region()<br>enable_click()" --> interaction
    overlay -- "OverlayHandle()<br>_outcome<br>settle()<br>_overlay<br>_entry" --> handle
    handle -- "_close_entry()<br>_request_dismiss_entry()" --> overlay
    overlay -- "OverlayResult" --> result
    overlay -- "_set_overlay_handle()" --> aware
    overlay -- "handle_back_event()" --> willpop
    overlay -- "schedule_once()<br>unschedule()" --> clock
    moverlay -- "is a<br>show()<br>close()<br>_record_for_restore()" --> overlay
    overlay -- "replay()" --> moverlay
    moverlay -- "is a" --> proxy
    moverlay -- "MappingIntentResolver()<br>resolve()" --> resolver
    snapshot -- "snapshot_stack()<br>restore_stack()<br>end_carry()" --> overlay
    restart -- "_intent_records()" --> overlay

    classDef endpoint fill:none
    class stackrt,engine,layout,lookup,hit,interaction,composer,position,handle,result,aware,willpop,clock,moverlay,window,shortcuts,snapshot,restart,app endpoint
```

| Module | Role |
| --- | --- |
| `overlay/overlay.py` | `Overlay`: the entries, their layers, their outcomes, `of` and `proxy`, and the record of each entry shown from an intent; `_LayerStack`: the layers in a `Stack`, synced one at a time; `_OverlayLayer`: one entry with its transition state; `_PassthroughRectBox`: leaves one window rect to the content behind; `_DefaultOverlayLayerComposer`: a neutral backdrop |
| `overlay/proxy.py` | `OverlayProxy`: a stand-in made from one widget, forwarding `close` to the overlay that widget resolves at that moment |
| `overlay/protocols.py` | `OverlayProtocol`, what `Overlay.proxy` returns: the overlay a ViewModel sees |
| `overlay/overlay_entry.py` | `OverlayEntry`: builds the layer widget on demand, unmounts it on dispose |
| `overlay/intent_resolver.py` | `IntentResolver` and `MappingIntentResolver`: an intent's type to the widget that shows it |
| `transition/stack.py` | tracks which layers enter, stay and exit; disposes a layer as it leaves ([NAVIGATION.md](NAVIGATION.md)) |
| `transition/engine.py` | drives a layer's enter and exit motion ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| `layout/stack.py` | paints the layer widgets in order, and a layer's backdrop, blocker and content ([LAYOUT.md](LAYOUT.md)) |
| `widgeting/context_lookup.py` | the ancestor search and the window lookup behind `Overlay.of`; `ContextProxy`, the weak hold behind a proxy ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `widgeting/hit_participation.py` | a box that decides whether a hit descends to its child and whether the box itself catches it ([HIT_TESTING.md](HIT_TESTING.md)) |
| `widgets/interaction.py` | the region that turns a hit on the blocker into the outside tap ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| `overlay/layer_composer.py` | what a design system paints a layer with (The Layer) |
| `overlay/overlay_position.py` | where the content sits (The Layer) |
| `overlay/overlay_handle.py` | the handle `show` returns (The Handle) |
| `overlay/result.py` | how an entry ended (The Handle) |
| `overlay/overlay_aware.py` | content that receives its own handle (The Handle) |
| `modifiers/will_pop.py` | lets the content refuse a dismissal ([MODIFIER.md](MODIFIER.md)) |
| `observable/runtime.py` | the installed clock, for `timeout` ([OBSERVABLE.md](OBSERVABLE.md)) |
| `material/overlay.py` | the Material shortcuts (The Material Overlay) |
| `runtime/window.py` | holds the overlay beside the navigator, routes a back action to it, asks what blocks the keyboard ([APP_WINDOW.md](APP_WINDOW.md)) |
| `runtime/shortcut_dispatch.py` | asks whether an entry blocks a keyboard shortcut's target ([KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md)) |
| `dev/overlay_snapshot.py` | carries the entries shown from an intent across a hot reload ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| `dev/restart.py` | reads the entries shown from an intent for an agent's snapshot ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the app | shows and closes entries |

### Sequence

#### An entry is shown

```mermaid
sequenceDiagram
    participant A as the app
    participant O as overlay/overlay.py
    participant N as overlay/overlay_entry.py
    participant W as overlay/overlay_aware.py
    participant R as transition/stack.py
    participant E as transition/engine.py
    participant L as layout/stack.py

    A->>O: show(content)
    O->>N: OverlayEntry(builder, on_dispose)
    O->>W: _set_overlay_handle(handle), when the content is OverlayAware
    O->>R: push(layer)
    alt the layer has a transition and the overlay is mounted
        O->>E: start(), the enter motion
    else
        O->>R: mark_active(layer)
    end
    O->>N: build_widget()
    O->>L: add_child(the layer widget), which mounts it when the overlay is mounted
    O-->>A: the handle
    opt the enter motion runs
        E->>O: on_complete
        O->>R: mark_active(layer)
    end
```

#### An entry is closed

```mermaid
sequenceDiagram
    participant A as the app
    participant O as overlay/overlay.py
    participant N as overlay/overlay_entry.py
    participant R as transition/stack.py
    participant E as transition/engine.py
    participant L as layout/stack.py

    A->>O: close(value)
    O->>O: settle the entry's outcome, then forget it
    O->>R: mark_exiting(layer)
    opt the layer has a transition and the overlay is mounted
        O->>E: start(), the exit motion
        E->>O: on_complete
    end
    O->>R: complete_exit(layer)
    R->>O: dispose(), which stops the layer's motion
    O->>N: dispose(), which unmounts the layer widget
    O->>L: remove_child(the layer widget)
```

#### A tap lands on a blocking layer

```mermaid
sequenceDiagram
    actor U as the user
    participant L as layout/stack.py
    participant O as overlay/overlay.py
    participant H as widgeting/hit_participation.py
    participant I as widgets/interaction.py

    U->>L: a tap, hit-tested from the window down
    L->>L: the content first
    alt the tap is on the content
        L-->>U: the content acts
    else outside the content
        alt a passthrough_rect is given and contains the tap
            L->>O: _PassthroughRectBox.hit_test(x, y)
            O-->>L: None, the content behind receives the tap
        else
            L->>H: the blocker box
            H-->>L: the box itself
            opt dismiss_on_outside_tap
                H-->>I: the pointer event bubbles to the region, any button
                I->>O: on_outside_tap
                O->>O: _request_dismiss_entry(entry, OUTSIDE_TAP)
            end
        end
    end
```

### Promises

- A shown entry's layer widget is added as the last child of the layer
  stack.
- On a mounted overlay, an entry's widget mounts once, when it is shown. It
  unmounts once, after its exit motion. A show or a close leaves the other
  entries' widgets mounted.
- `OverlayAware` content holds its handle before its widget is built.
- Unmounting the overlay removes every entry at once, with no exit motion.
- A layer's motion stops when the layer leaves the stack, whether its exit
  motion finished or the overlay was unmounted.
- An entry shown with `passthrough=False` hides every widget below it from
  the keyboard until its exit motion ends.
- A layer with `passthrough=False` catches every hit outside its content,
  except a hit inside its `passthrough_rect`.
- The backdrop never catches a hit.

## The Layer

A design system decides what an entry looks like: the backdrop, and how the
content moves with the transition. The core supplies the function that
places the content. The core decides which input the layer takes.

### Structure

```mermaid
flowchart LR
    composer["overlay/<br>layer_composer.py"]
    position["overlay/<br>overlay_position.py"]
    overlay["overlay/<br>overlay.py"]
    mcomposer["material/<br>overlay_visual_state.py"]
    moverlay["material/<br>overlay.py"]
    app[the app]

    overlay -- "OverlayLayerCompositionContext<br>compose()" --> composer
    composer -- "OverlayLayerPaint" --> overlay
    overlay -- "make_position_content()" --> position
    mcomposer -- "is a" --> composer
    moverlay -- "aligned()" --> position
    app -- "aligned()<br>anchored()<br>at_point()<br>at_pointer()" --> position

    classDef endpoint fill:none
    class overlay,mcomposer,moverlay,app endpoint
```

| Module | Role |
| --- | --- |
| `overlay/layer_composer.py` | `OverlayLayerComposer`, the protocol a design system implements; `OverlayLayerCompositionContext`, what it receives; `OverlayLayerPaint`, the backdrop and the content it returns |
| `overlay/overlay_position.py` | `OverlayPosition`: `aligned`, `anchored`, `at_point`, `at_pointer`; each wraps the content in a widget that places it |
| `overlay/overlay.py` | assembles the layer around what the composer returns (The Overlay) |
| `material/overlay_visual_state.py` | a composer that paints the scrim and moves the content with the transition (The Material Overlay) |
| `material/overlay.py` | places each shortcut's content (The Material Overlay) |
| the app | places the content it shows |

### Promises

- A composer returns the backdrop and the content apart. The core stacks
  them.
- The composition context carries visual facts only. No `passthrough`, no
  dismissibility, no barrier colour reaches a composer.

## The Handle

A handle lets the code that showed an entry close it. Awaited, it tells how
the entry ended.

### Structure

```mermaid
flowchart LR
    handle["overlay/<br>overlay_handle.py"]
    result["overlay/<br>result.py"]
    aware["overlay/<br>overlay_aware.py"]
    overlay["overlay/<br>overlay.py"]
    moverlay["material/<br>overlay.py"]
    restart["dev/<br>restart.py"]
    app[the app]

    overlay -- "OverlayHandle()<br>_outcome<br>settle()<br>_overlay<br>_entry" --> handle
    handle -- "_close_entry()<br>_request_dismiss_entry()" --> overlay
    handle -- "OverlayResult" --> result
    overlay -- "_set_overlay_handle()" --> aware
    moverlay -- "disposed_handle()" --> handle
    restart -- "_outcome" --> handle
    restart -- "_overlay_handle" --> aware
    app -- "close()<br>request_close()<br>await<br>done()<br>result()" --> handle

    classDef endpoint fill:none
    class overlay,moverlay,restart,app endpoint
```

| Module | Role |
| --- | --- |
| `overlay/overlay_handle.py` | `OverlayHandle`: closes its entry, with or without asking `will_pop`, and is awaited for its result; `_Outcome`, the result an entry's handles share; `disposed_handle()`, a handle with no entry, already completed with `DISPOSED` |
| `overlay/result.py` | `OverlayResult`, the value and the reason: `CLOSED`, `OUTSIDE_TAP`, `TIMEOUT` or `DISPOSED` |
| `overlay/overlay_aware.py` | `OverlayAware`, a content widget that receives its own handle |
| `overlay/overlay.py` | settles each entry's outcome with a reason (The Overlay) |
| `material/overlay.py` | returns a completed handle from a shortcut called through a proxy whose widget is unmounted (The Material Overlay) |
| `dev/restart.py` | tells an awaited or held handle from a free one ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the app | holds the handle |

### Sequence

#### A handle is awaited

```mermaid
sequenceDiagram
    participant A as the app
    participant H as overlay/overlay_handle.py
    participant O as overlay/overlay.py

    A->>H: await handle
    alt handle.close(value)
        H->>O: _close_entry(entry, value)
        O->>H: settle(OverlayResult(value, CLOSED))
    else handle.request_close(value), an outside tap, or a back action
        H->>O: _request_dismiss_entry(entry, value, CLOSED), for request_close
        O->>O: ask the content's will_pop
        alt refused
            Note over O: the entry stays open
        else
            O->>H: settle(OverlayResult(value, OUTSIDE_TAP or CLOSED))
        end
    else the timeout fires
        O->>H: settle(OverlayResult(None, TIMEOUT))
    else the entry is removed any other way
        O->>H: settle(OverlayResult(None, DISPOSED))
    end
    H-->>A: the result
```

### Promises

- An entry that leaves the overlay settles its outcome, unless a rebuilt
  overlay took its handle over. An entry removed with no reason of its own
  completes with `DISPOSED`.
- A handle a rebuilt overlay took over shares its result with the new
  entry's handle.
- An outside tap, a back action and `request_close` ask `will_pop`. A
  refusal keeps the entry open. `close()` and a timeout do not ask.

## The Plain Widgets

The plain design system, the one an `App` uses without Material, has a
dialog, a loading dialog and a toast. The tests show them on a bare
`Overlay`.

### Structure

```mermaid
flowchart LR
    intents["overlay/<br>intents.py"]
    dialogs["overlay/<br>dialogs.py"]
    toast["overlay/<br>toast.py"]
    overlay["overlay/<br>overlay.py"]
    interaction["widgets/<br>interaction.py"]
    plaintheme["theme/<br>plain_theme.py"]
    tests[the tests]

    dialogs -- "PlainDialogIntent<br>LoadingDialogIntent" --> intents
    dialogs -- "Overlay.of()<br>close()" --> overlay
    dialogs -- "ensure_interaction_region()<br>enable_click()" --> interaction
    dialogs -- "PlainColorRole" --> plaintheme
    tests -- "PlainDialog()<br>PlainLoadingDialog()<br>PlainToast()<br>show()" --> overlay

    classDef endpoint fill:none
    class overlay,interaction,plaintheme,tests endpoint
```

| Module | Role |
| --- | --- |
| `overlay/intents.py` | `PlainDialogIntent` and `LoadingDialogIntent`, plain data that names a dialog |
| `overlay/dialogs.py` | `PlainDialog`, which closes its own entry from its OK button; `PlainLoadingDialog` |
| `overlay/toast.py` | `PlainToast`, a short message on a dark box |
| `overlay/overlay.py` | shows them and closes them (The Overlay) |
| `widgets/interaction.py` | the OK button's click ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| `theme/plain_theme.py` | `PlainColorRole`, the colours the dialogs read ([STYLE_THEME.md](STYLE_THEME.md)) |
| the tests | show the plain widgets on a bare `Overlay` |

## The Material Overlay

The Material design system gives the overlay its MD3 shortcuts, the intents
every `MaterialOverlay` resolves by default, and the scrim.

### Structure

```mermaid
flowchart LR
    moverlay["material/<br>overlay.py"]
    mcomposer["material/<br>overlay_visual_state.py"]
    intents["material/<br>intents.py"]
    protocols["material/<br>protocols.py"]
    overlay["overlay/<br>overlay.py"]
    proxy["overlay/<br>proxy.py"]
    oprotocols["overlay/<br>protocols.py"]
    handle["overlay/<br>overlay_handle.py"]
    resolver["overlay/<br>intent_resolver.py"]
    composer["overlay/<br>layer_composer.py"]
    position["overlay/<br>overlay_position.py"]
    mwindow["material/<br>window.py"]
    transitions["material/<br>transition_spec.py"]
    visualspec["material/<br>transition_visual_spec.py"]
    roles["material/theme/<br>color_role.py"]
    restart["dev/<br>restart.py"]

    moverlay -- "is a<br>show()<br>close()<br>_record_for_restore()" --> overlay
    overlay -- "replay()" --> moverlay
    restart -- "replay()" --> moverlay
    moverlay -- "is a" --> proxy
    moverlay -- "disposed_handle()" --> handle
    moverlay -- "MaterialOverlayLayerComposer()" --> mcomposer
    mcomposer -- "is a" --> composer
    moverlay -- "MappingIntentResolver()<br>resolve()" --> resolver
    moverlay -- "aligned()" --> position
    moverlay -- "BasicDialogIntent<br>LoadingIntent" --> intents
    moverlay -- "MaterialTransitions" --> transitions
    mcomposer -- "resolve_material_transition_visual_spec()" --> visualspec
    protocols -- "WhileLoading" --> moverlay
    protocols -- "is a" --> oprotocols
    mcomposer -- "ColorRole.SCRIM" --> roles
    mwindow -- "MaterialOverlay()" --> moverlay

    classDef endpoint fill:none
    class overlay,proxy,oprotocols,handle,resolver,composer,position,mwindow,transitions,visualspec,roles,restart endpoint
```

| Module | Role |
| --- | --- |
| `material/overlay.py` | `MaterialOverlay`: the shortcuts, each a `show` with an MD3 transition and position, and the record of each entry a dialog, a side sheet or a bottom sheet shows from an intent; `WhileLoading`, the context manager; `MaterialOverlayProxy`, the shortcuts on a proxy |
| `material/overlay_visual_state.py` | `MaterialOverlayLayerComposer`: the scrim at the theme's `SCRIM` colour, faded with the transition; the content's fade, scale and slide with the transition |
| `material/intents.py` | `BasicDialogIntent` and `LoadingIntent`, the intents every `MaterialOverlay` resolves by default |
| `material/protocols.py` | `MaterialOverlayProtocol`, exported as `nv.OverlayProtocol`: what a ViewModel sees |
| `overlay/overlay.py` | `show`, `close`, and the record a shortcut writes for a reload (The Overlay) |
| `overlay/proxy.py` | forwards `close` to the overlay the proxy's widget resolves (The Overlay) |
| `overlay/protocols.py` | the core protocol (The Overlay) |
| `overlay/overlay_handle.py` | the handle a shortcut called through a proxy returns when its widget is unmounted (The Handle) |
| `overlay/intent_resolver.py` | turns an intent into its widget (The Overlay) |
| `overlay/layer_composer.py` | the protocol the composer implements (The Layer) |
| `overlay/overlay_position.py` | where a shortcut's content sits (The Layer) |
| `material/window.py` | `MaterialWindow`, whose default overlay is a `MaterialOverlay` ([APP_WINDOW.md](APP_WINDOW.md)) |
| `material/transition_spec.py` | `MaterialTransitions`, the MD3 transition specs ([MATERIAL_INTERACTION.md](MATERIAL_INTERACTION.md)) |
| `material/transition_visual_spec.py` | how the content fades, scales and slides for each transition ([MATERIAL_INTERACTION.md](MATERIAL_INTERACTION.md)) |
| `material/theme/color_role.py` | the colour roles ([STYLE_THEME.md](STYLE_THEME.md)) |
| `dev/restart.py` | shows a recorded entry again in the new process ([HOT_RELOAD.md](HOT_RELOAD.md)) |

### Promises

- The resolver returns only the widget. The shortcut decides the transition
  and the position, on a show and on a replay.
- Only an entry `dialog`, `side_sheet` or `bottom_sheet` showed from an
  intent is carried across a hot reload or a restart.
