# Modifier

## The Modifier

A modifier adds a decoration, an input or a behaviour to any widget, with no
widget class written for it.

### Structure

#### A chain is applied

A chain of modifiers, from the code that writes it to the widget it returns.

```mermaid
flowchart LR
    code[the app's code]
    builders[the framework's widgets]
    widget[the widget]
    chain["widgeting/<br>modifier.py"]
    mods[the modifiers]
    postures[the posture modifiers]
    others[the other modifiers]

    code & builders -- "chain elements" --> chain
    code & builders -- "apply a modifier to a widget" --> widget
    builders -- "apply an element to a widget" --> mods & postures & others
    widget -- "hands itself to the chain or the element" --> chain & mods & postures & others
    chain -- "hands each element what the one before returned" --> mods & postures & others

    classDef endpoint fill:none
    class code,builders,widget,postures,others endpoint
```

#### A box is decorated

A decoration, from the modifier to the box that keeps it.

```mermaid
flowchart LR
    decorations[the decoration modifiers]
    box["widgets/<br>box.py"]

    decorations -- "decorate the widget's box, or a new one around it" --> box

    classDef endpoint fill:none
    class box endpoint
```

#### A widget takes input

An input or a cursor, from the modifier to the region the widget takes it
through.

```mermaid
flowchart LR
    inputs[the interaction modifiers]
    interaction["widgets/<br>interaction.py"]

    inputs -- "set up the region the widget is, or a new one around it" --> interaction

    classDef endpoint fill:none
    class interaction endpoint
```

#### A widget is moved or faded at paint

A run of transforms, from their values to where the widget's pixels land.

```mermaid
flowchart LR
    transform["modifiers/<br>transform.py"]
    state[the State]
    alignment["layout/<br>alignment.py"]
    reach[the paint reach]
    canvas[the canvas]

    transform -- "follows a State of each value" --> state
    transform -- "reads its origin in the nine points" --> alignment
    transform -- "reports its reach under the transform" --> reach
    transform -- "asks where its child paints" --> reach
    transform -- "moves and fades its child, the fade on a layer" --> canvas

    classDef endpoint fill:none
    class state,alignment,reach,canvas endpoint
```

#### A badge is laid over a widget

A badge, from the code that places it to its point on the widget.

```mermaid
flowchart LR
    code[the app's code]
    dsbadge[the design system's badge]
    stick["modifiers/<br>stick.py"]
    alignment["layout/<br>alignment.py"]
    measure["layout/<br>measure.py"]

    code -- "lays a badge over a widget" --> stick
    dsbadge -- "sets the anchors its spec gives" --> stick
    stick -- "reads both anchors in the nine points" --> alignment
    stick -- "measures the widget and the badge" --> measure

    classDef endpoint fill:none
    class code,dsbadge,alignment,measure endpoint
```

#### A subtree is skipped while it blocks

A subtree's condition, from its `State` to the walks that skip the subtree.

```mermaid
flowchart LR
    block["modifiers/<br>block_focus_traversal.py"]
    state[the State]
    walks[the walks that skip a blocker]

    block -- "follows its condition" --> state
    walks -- "skip the subtree while it blocks" --> block

    classDef endpoint fill:none
    class state,walks endpoint
```

#### A widget is hidden at once

A widget hidden with no transition, from the condition to the modifiers that
hide it.

```mermaid
flowchart LR
    visible["modifiers/<br>visible.py"]
    transform["modifiers/<br>transform.py"]
    block["modifiers/<br>block_focus_traversal.py"]
    postures[the posture modifiers]
    state[the State]

    visible -- "derives the opacity and the hidden State from the condition" --> state
    visible -- "fades the widget" --> transform
    visible -- "takes the widget out of the Tab sequence while hidden" --> block
    visible -- "lets a point through the widget while hidden" --> postures

    classDef endpoint fill:none
    class postures,state endpoint
```

#### A widget is hidden with a transition

A widget hidden with a transition, from the condition to its moved and faded
look.

```mermaid
flowchart LR
    visible["modifiers/<br>visible.py"]
    block["modifiers/<br>block_focus_traversal.py"]
    postures[the posture modifiers]
    state[the State]
    animation[the animation]
    reach[the paint reach]
    canvas[the canvas]

    visible -- "follows the condition, and derives the hidden State" --> state
    visible -- "takes the widget out of the Tab sequence while hidden" --> block
    visible -- "lets a point through the widget while hidden" --> postures
    visible -- "animates the transition's look" --> animation
    visible -- "reports its reach under the transition" --> reach
    visible -- "asks where its child paints" --> reach
    visible -- "moves and fades its child, the fade on a layer" --> canvas

    classDef endpoint fill:none
    class postures,state,animation,reach,canvas endpoint
```

#### A popup shows its entry

A popup, a tooltip or a context menu, from its open `State` to the overlay
entry it shows.

```mermaid
flowchart LR
    code[the app's code]
    popups[the popup modifiers]
    state[the State]
    overlay[the overlay]
    clock[the clock]

    code -- "opens and closes a popup" --> state
    popups -- "follow whether they are open" --> state
    popups -- "set whether they are open" --> state
    popups -- "keep their entry in step with whether they are open" --> overlay
    overlay -- "reads where the anchor is" --> popups
    popups -- "schedule their checks" --> clock

    classDef endpoint fill:none
    class code,state,overlay,clock endpoint
```

#### A tooltip or a context menu opens from input

The input that opens a tooltip or a context menu, from the widget it wraps
to the popup.

```mermaid
flowchart LR
    openers[the tooltip and the context menu]
    interaction["widgets/<br>interaction.py"]

    openers -- "listen on the widget for the input that opens them" --> interaction

    classDef endpoint fill:none
    class interaction endpoint
```

#### A back action asks a scope

A pop or a dismissal, from the navigator or the overlay to the app's answer.

```mermaid
flowchart LR
    askers[the back askers]
    handlers[the back handlers]
    willpop["modifiers/<br>will_pop.py"]
    code[the app's code]

    askers -- "ask a route's root or an entry's content before a back action" --> handlers & willpop
    handlers -- "hand the question to their child" --> willpop
    willpop -- "hands the question to its child first" --> handlers
    willpop -- "asks the app's callback" --> code

    classDef endpoint fill:none
    class askers,handlers,code endpoint
```

#### A callback runs at a mount or an unmount

A callback, from the modifier to the mount or the unmount that runs it.

```mermaid
flowchart LR
    lifecycle["modifiers/<br>lifecycle.py"]
    wlife["widgeting/<br>widget_lifecycle.py"]
    code[the app's code]

    lifecycle -- "registers a callback for the mount or the unmount" --> wlife
    wlife -- "runs the callback after the widget's own hook" --> code

    classDef endpoint fill:none
    class wlife,code endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `widgeting/modifier.py` | `ModifierElement`, one step from a widget to a widget, and `Modifier`, the chain that runs its elements in order |
| the modifiers | the elements under `modifiers/` outside the posture modifiers and the other modifiers, each returning the widget it is given changed, or a new widget around it, such as `modifiers/background.py`, `modifiers/clickable.py` and `modifiers/popup.py` |
| the decoration modifiers | the modifiers that set a decoration on a widget's box, or wrap the widget in one: `modifiers/background.py`, `modifiers/border.py`, `modifiers/corner_radius.py`, `modifiers/shadow.py` and `modifiers/clip.py` |
| the interaction modifiers | the input a widget takes through its region, and the cursor it shows there: `modifiers/clickable.py`, `modifiers/hover.py`, `modifiers/focus.py`, `modifiers/pointer_input.py`, `modifiers/drop_target.py` and `modifiers/cursor.py` |
| `modifiers/transform.py` | `TransformBox`, a rotation, a scale, a translation and an opacity applied at paint, one box for a run of them |
| `modifiers/stick.py` | `StickBox`, a badge laid over the widget at a point of each |
| `modifiers/block_focus_traversal.py` | `BlockFocusTraversalBox`, a `FocusTraversalBlocker` that takes its subtree out of the Tab sequence while its condition holds |
| `modifiers/visible.py` | `visible`, which hides a widget in its place, at once or with a transition |
| the popup modifiers | the content shown on the overlay, anchored to the widget or to a point on it, while an open `State` is true: `modifiers/popup.py`, and `modifiers/tooltip.py` and `modifiers/context_menu.py`, each a `PopupBox` subclass |
| the tooltip and the context menu | the popups that open from the input on the widget they wrap: `modifiers/tooltip.py`, opened by a resting pointer, the keyboard focus or a held touch, and `modifiers/context_menu.py`, opened at the point of a secondary click |
| `modifiers/will_pop.py` | `WillPopScope`, which lets the app refuse a back action after the scopes inside it agree |
| `modifiers/lifecycle.py` | `on_mount` and `on_unmount`, a callback registered on the widget itself |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the framework's widgets | the framework's own widgets that decorate their parts with modifiers: a design system's widgets, `menubar/bar.py` and `dev/error_overlay.py` ([MATERIAL.md](MATERIAL.md), [MENU_BAR.md](MENU_BAR.md), [HOT_RELOAD.md](HOT_RELOAD.md)) |
| the widget | the widget, which hands itself to the modifier it is given: `widgeting/widget.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the other modifiers | the elements for shortcuts, assistive technology and size: `modifiers/key_shortcut.py`, `modifiers/semantics.py` and `modifiers/size_changed.py` ([KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md), [ACCESSIBILITY.md](ACCESSIBILITY.md), [GEOMETRY.md](GEOMETRY.md)) |
| `widgets/box.py` | `Box`, and `ModifierBox`, the `Box` a decoration modifier wraps a widget in ([BOX.md](BOX.md)) |
| `widgets/interaction.py` | the regions and the nodes a widget takes input through ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the State | the `State` a modifier follows or sets: `observable/value.py`, `observable/computed.py` and `observable/protocols.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| `layout/alignment.py` | the nine-point vocabulary an origin or an anchor is read in ([LAYOUT.md](LAYOUT.md)) |
| the paint reach | how far a widget paints past its rect, and the containers above told when it changes: `rendering/visual_bounds.py`, `widgeting/paint_reach.py` and `widgeting/widget_kernel.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the canvas | the Skia canvas, with the opacity layer a fade is drawn on: `rendering/skia/color.py` |
| the design system's badge | the badge that gives the anchors of its spec ([MATERIAL.md](MATERIAL.md)) |
| `layout/measure.py` | the measure of a widget's preferred size ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the walks that skip a blocker | the walks that skip a blocking subtree: `runtime/window.py` for Tab and the focus, `runtime/shortcut_dispatch.py` for a shortcut and `runtime/semantics_tree.py` for assistive technology ([APP_WINDOW.md](APP_WINDOW.md), [KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md), [ACCESSIBILITY.md](ACCESSIBILITY.md)) |
| the posture modifiers | the postures an app gives a subtree: `modifiers/passthrough_pointer.py`, which lets a point through the whole subtree, `modifiers/defer_pointer.py`, `modifiers/block_pointer.py` and `modifiers/absorb_pointer.py` ([HIT_TESTING.md](HIT_TESTING.md)) |
| the animation | the progress a transition runs on and the look its pattern gives it: `animation/animatable.py`, `animation/transition_definition.py` and `animation/transition_pattern.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| the overlay | the entries a window shows above its content, each placed by its position and ended through its handle: `overlay/overlay.py`, `overlay/overlay_position.py` and `overlay/overlay_handle.py` ([OVERLAY.md](OVERLAY.md)) |
| the clock | the installed clock every timer runs on: `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the back askers | the surfaces that ask before a pop or a dismissal: `navigation/navigator.py` and `overlay/overlay.py` ([NAVIGATION.md](NAVIGATION.md), [OVERLAY.md](OVERLAY.md)) |
| the back handlers | the other widgets that may refuse a back action or hand it to their child: `ModifierBox` in `widgets/box.py`, and `BuilderHostMixin`, the base of `ComposableWidget`, in `widgeting/widget_builder.py` ([BOX.md](BOX.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `widgeting/widget_lifecycle.py` | the mount and the unmount of a widget, with the callbacks registered on it ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |

### Sequence

#### A popup opens and closes

One popup, from its open `State` to the end of its entry.

```mermaid
sequenceDiagram
    participant S as the State
    participant P as the popup modifiers
    participant T as the clock
    participant O as the overlay

    S->>P: the open State turns true
    opt the anchor has no rect yet, or no overlay is found
        P->>T: retries the open each tick until it can show
    end
    P->>O: shows the content anchored to where the anchor is
    P->>T: polls the entry on a steady interval
    alt the open State turns false
        S->>P: the open State turns false
        P->>T: stops the retry and the poll
        P->>O: closes the entry
    else the overlay ends the entry
        T->>P: the poll finds the entry ended
        P->>T: stops the poll
        P->>S: sets the open State false
    else the popup unmounts
        P->>T: stops the retry and the poll
        P->>O: closes the entry
    end
```

#### An exit transition

A widget hidden by `visible` with a transition, from the condition to the
end of its fade.

```mermaid
sequenceDiagram
    participant S as the State
    participant H as the posture modifiers
    participant B as modifiers/<br>block_focus_traversal.py
    participant V as modifiers/<br>visible.py
    participant A as the animation
    participant C as the canvas

    par the condition turns false
        S->>H: the hidden State turns true
    and
        S->>B: the hidden State turns true
    and
        S->>V: the condition turns false
    end
    V->>A: aims the progress at hidden, on the exit motion
    loop each tick until the motion ends
        A->>V: the progress
        V->>A: reads the pattern's look at the progress
        V->>C: paints the child moved and faded, on a layer cut to its paint
    end
```

### Rules

- `modifiers/` imports no design system's package.
- No other subpackage that `modifiers/` imports imports it back.
- A `FocusNode`'s `_on_focus_change` is written by its constructor and by
  `TooltipBox` only.
