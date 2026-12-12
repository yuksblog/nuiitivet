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
    others[the other modifiers]

    code -- "chains elements" --> chain
    code & builders -- "apply a modifier to a widget" --> widget
    widget -- "hands itself to the chain or the element" --> chain & mods & others
    chain -- "hands each element what the one before returned" --> mods & others

    classDef endpoint fill:none
    class code,builders,widget,others endpoint
```

#### A modifier is applied

A decoration, a handler, a transform or a badge, from the modifier to what
it changes.

```mermaid
flowchart LR
    boxmods[the box modifiers]
    inputs[the input modifiers]
    transform["modifiers/<br>transform.py"]
    stick["modifiers/<br>stick.py"]
    dsbadge[the design system's badge]
    box[the box]
    interaction["widgets/<br>interaction.py"]
    observable[observable/]
    alignment["layout/<br>alignment.py"]
    overflow[the overflow]
    measure[the measure]

    boxmods -- "decorate the box the widget is, or a new one around it" --> box
    inputs -- "join the region the widget is, or a new one around it" --> interaction
    transform -- "follows a State of each value" --> observable
    transform -- "reads its origin in the nine points" --> alignment
    transform -- "fades its child on a layer" --> overflow
    transform -- "reports where its pixels land" --> overflow
    dsbadge -- "places a badge for its spec" --> stick
    stick -- "reads both anchors in the nine points" --> alignment
    stick -- "measures the badge" --> measure

    classDef endpoint fill:none
    class dsbadge,box,interaction,observable,alignment,overflow,measure endpoint
```

#### A widget is hidden

A widget hidden in its place, at once or with a transition, from the
condition to its look and its input.

```mermaid
flowchart LR
    visible["modifiers/<br>visible.py"]
    transform["modifiers/<br>transform.py"]
    block["modifiers/<br>block_focus_traversal.py"]
    hitpart[the hit-participation modifiers]
    readers[the focus readers]
    kernel[the animation kernel]
    observable[observable/]
    overflow[the overflow]

    visible -- "follows the condition" --> observable
    visible -- "fades the widget, without a transition" --> transform
    visible -- "lets clicks through while hidden" --> hitpart
    visible -- "takes the widget out of Tab while hidden" --> block
    block -- "follows its condition" --> observable
    readers -- "skip the subtree while it blocks" --> block
    visible -- "animates the transition's look" --> kernel
    visible -- "fades and moves the widget, with a transition" --> overflow

    classDef endpoint fill:none
    class hitpart,readers,kernel,observable,overflow endpoint
```

#### A popup shows content anchored to a widget

A popup, a tooltip or a context menu, from what opens it to the overlay
entry it shows.

```mermaid
flowchart LR
    code[the app's code]
    dstoolbar[the design system's toolbar]
    popup["modifiers/<br>popup.py"]
    tooltip["modifiers/<br>tooltip.py"]
    ctxmenu["modifiers/<br>context_menu.py"]
    interaction["widgets/<br>interaction.py"]
    observable[observable/]
    overlay[the overlay]
    clock[the clock]
    measure[the measure]

    code -- "hands it the State that opens it" --> popup
    popup -- "follows whether it is open" --> observable
    popup -- "shows and closes its entry" --> overlay
    overlay -- "reads the widget's painted rect" --> popup
    popup -- "polls each tick for its open and its end" --> clock
    popup -- "measures as the widget" --> measure
    tooltip -- "listens for hover, press and focus on the widget" --> interaction
    tooltip -- "times its show and its hide" --> clock
    dstoolbar -- "styles the button inside a tooltip" --> tooltip
    ctxmenu -- "listens for a secondary click on the widget" --> interaction
    overlay -- "reads the click point" --> ctxmenu

    classDef endpoint fill:none
    class code,dstoolbar,interaction,observable,overlay,clock,measure endpoint
```

#### A back action asks a scope

A pop or a dismissal, from the navigator or the overlay to the app's answer.

```mermaid
flowchart LR
    navigator[the navigator]
    overlay[the overlay]
    forwarders[the back forwarders]
    willpop["modifiers/<br>will_pop.py"]
    code[the app's code]

    navigator -- "asks a route's root before a pop" --> forwarders & willpop
    overlay -- "asks an entry's content before a dismissal" --> forwarders & willpop
    forwarders -- "hand the question to their child" --> willpop
    willpop -- "hands the question to its child first" --> forwarders
    willpop -- "asks the app's callback" --> code

    classDef endpoint fill:none
    class navigator,overlay,forwarders,code endpoint
```

#### A callback runs at a mount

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
| the modifiers | the elements drawn on this page, a module per modifier, each changing the widget in place, merging into a wrapper of its own kind, or wrapping the widget in a new one: `modifiers/background.py`, `modifiers/block_focus_traversal.py`, `modifiers/border.py`, `modifiers/clickable.py`, `modifiers/clip.py`, `modifiers/context_menu.py`, `modifiers/corner_radius.py`, `modifiers/cursor.py`, `modifiers/drop_target.py`, `modifiers/focus.py`, `modifiers/hover.py`, `modifiers/lifecycle.py`, `modifiers/pointer_input.py`, `modifiers/popup.py`, `modifiers/shadow.py`, `modifiers/stick.py`, `modifiers/tooltip.py`, `modifiers/transform.py`, `modifiers/visible.py` and `modifiers/will_pop.py` |
| the other modifiers | the elements drawn on other pages, for hit testing, shortcuts, assistive technology and size: `modifiers/absorb_pointer.py`, `modifiers/block_pointer.py`, `modifiers/defer_pointer.py`, `modifiers/passthrough_pointer.py`, `modifiers/key_shortcut.py`, `modifiers/semantics.py` and `modifiers/size_changed.py` ([HIT_TESTING.md](HIT_TESTING.md), [KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md), [ACCESSIBILITY.md](ACCESSIBILITY.md), [GEOMETRY.md](GEOMETRY.md)) |
| the box modifiers | the decorations a box paints: `modifiers/background.py`, `modifiers/border.py`, `modifiers/corner_radius.py`, `modifiers/shadow.py` and `modifiers/clip.py` |
| the input modifiers | the handlers a widget takes input through: `modifiers/clickable.py`, `modifiers/hover.py`, `modifiers/focus.py`, `modifiers/pointer_input.py`, `modifiers/drop_target.py` and `modifiers/cursor.py` |
| `modifiers/transform.py` | `TransformBox`, a rotation, a scale, a translation and an opacity applied at paint, one box for a run of them |
| `modifiers/stick.py` | `StickBox`, a badge laid over the widget at a point of each |
| `modifiers/visible.py` | `visible`, which hides a widget in its place, at once or with a transition |
| `modifiers/block_focus_traversal.py` | `BlockFocusTraversalBox`, a `FocusTraversalBlocker` that takes its subtree out of the Tab sequence while its condition holds |
| `modifiers/popup.py` | `PopupBox`, content shown on the overlay, anchored to the widget, while its open `State` is true |
| `modifiers/tooltip.py` | `TooltipBox`, a `PopupBox` opened by a resting pointer, the keyboard focus or a held touch |
| `modifiers/context_menu.py` | `ContextMenuBox`, a `PopupBox` opened at the point of a secondary click |
| `modifiers/will_pop.py` | `WillPopScope`, which lets the app refuse a back action after the scopes inside it agree |
| `modifiers/lifecycle.py` | `on_mount` and `on_unmount`, a callback registered on the widget itself |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the framework's widgets | the framework's own widgets that decorate their parts with modifiers: a design system's widgets, `menubar/bar.py` and `dev/error_overlay.py` ([MATERIAL.md](MATERIAL.md), [MENU_BAR.md](MENU_BAR.md), [HOT_RELOAD.md](HOT_RELOAD.md)) |
| the widget | the method that hands a widget to the modifier it is given: `Widget.modifier` in `widgeting/widget.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the design system's badge | the badge that places itself on a widget for its spec ([MATERIAL.md](MATERIAL.md)) |
| the design system's toolbar | the toolbar that styles the buttons among its children ([MATERIAL.md](MATERIAL.md)) |
| the box | the box that paints a background, a border, corners and shadows around one aligned child, and the one a modifier made: `Box` and `ModifierBox` in `widgets/box.py` ([BOX_MODEL.md](BOX_MODEL.md)) |
| `widgets/interaction.py` | the regions and the nodes a widget takes input through ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| `observable/` | the `State` a modifier follows ([OBSERVABLE.md](OBSERVABLE.md)) |
| `layout/alignment.py` | the nine-point vocabulary an origin or an anchor is read in ([LAYOUT.md](LAYOUT.md)) |
| the overflow | how far a widget paints past its rect, and the opacity layer cut to it: `rendering/visual_bounds.py`, `widgeting/paint_reach.py` and `rendering/skia/color.py` ([BOX_MODEL.md](BOX_MODEL.md)) |
| the measure | the preferred size of a widget: `layout/measure.py` ([RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the hit-participation modifiers | the click-through posture of a subtree: `modifiers/passthrough_pointer.py` and `widgeting/hit_participation.py` ([HIT_TESTING.md](HIT_TESTING.md)) |
| the focus readers | the walks that skip a blocking subtree: `runtime/window.py` for Tab and the focus, `runtime/shortcut_dispatch.py` for a shortcut and `runtime/semantics_tree.py` for assistive technology ([APP_WINDOW.md](APP_WINDOW.md), [KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md), [ACCESSIBILITY.md](ACCESSIBILITY.md)) |
| the animation kernel | the motion a progress runs on and the look a pattern gives it: `animation/animatable.py`, `animation/transition_definition.py` and `animation/transition_pattern.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| the overlay | the entries a window shows above its content, each placed by its position, ended through its handle, and asked before a dismissal: `overlay/overlay.py`, `overlay/overlay_position.py` and `overlay/overlay_handle.py` ([OVERLAY.md](OVERLAY.md)) |
| the clock | the installed clock every timer runs on: `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the navigator | the routes of a window, which asks the top route before a pop: `navigation/navigator.py` ([NAVIGATION.md](NAVIGATION.md)) |
| the back forwarders | the wrappers that hand a back action to their child: `ModifierBox` in `widgets/box.py`, and `BuilderHostMixin`, the base of `ComposableWidget`, in `widgeting/widget_builder.py` ([BOX_MODEL.md](BOX_MODEL.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| `widgeting/widget_lifecycle.py` | the mount and the unmount of a widget, with the callbacks registered on it ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |

### Sequence

#### A popup opens and closes

One popup, from its open `State` to the end of its entry.

```mermaid
sequenceDiagram
    participant C as the app's code
    participant P as modifiers/<br>popup.py
    participant T as the clock
    participant O as the overlay

    C->>P: sets the open State true
    opt the popup cannot show yet
        P->>T: retries an open each tick until it can show
    end
    P->>O: shows the content anchored to the widget's painted rect
    P->>T: polls the entry's handle each tick
    alt the code closes the popup
        C->>P: sets the open State false
        P->>O: closes the entry
    else the overlay ends the entry
        T->>P: the poll finds the handle done
        P->>C: sets the open State false
    else the popup unmounts
        P->>O: closes the entry
    end
    P->>T: stops the retry and the poll
```

#### An exit transition

A widget hidden by `visible` with a transition, from the condition to the
end of its fade.

```mermaid
sequenceDiagram
    participant S as observable/
    participant H as the hit-participation modifiers
    participant B as modifiers/<br>block_focus_traversal.py
    participant V as modifiers/<br>visible.py
    participant A as the animation kernel
    participant L as the overflow

    par the condition turns false
        S->>H: the hidden State turns true, and the subtree lets clicks through
    and
        S->>B: the hidden State turns true, and the subtree leaves the Tab sequence
    and
        S->>V: the condition turns false
    end
    V->>A: aims the progress at hidden, on the exit motion
    loop each tick until the motion ends
        A->>V: the progress
        V->>A: reads the pattern's look at the progress
        V->>L: paints the child faded and moved, on a layer cut to its paint
    end
```

### Rules

- `modifiers/` imports no design system's package.
- No package that `modifiers/` imports imports `modifiers/` back.
- A `TooltipBox`'s one child is the widget `tooltip` was applied to, when
  that widget takes input itself.
- A `FocusNode`'s `_on_focus_change` is written by its constructor and by
  `TooltipBox` only.
