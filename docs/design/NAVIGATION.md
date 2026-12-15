# Navigation

## The Navigator

A navigator shows the top screen of a stack the app pushes and pops. Each
screen moves in and out with its own transition.

### Structure

#### A window takes its root navigator

A window's root navigator, from the window's content to its top screen added
as its child.

```mermaid
flowchart LR
    window[the window]
    navigator["navigation/<br>navigator.py"]
    children[the children store]

    window -- "takes the content as the root navigator, or wraps the content in one" --> navigator
    window -- "has the top screen added before the mount" --> navigator
    navigator -- "adds the top screen as its child" --> children

    classDef endpoint fill:none
    class window,children endpoint
```

#### A widget finds its navigator

A lookup from a mounted widget to the navigator above it or the window's
root navigator.

```mermaid
flowchart LR
    code[the app's code]
    navigator["navigation/<br>navigator.py"]
    lookup[the context lookup]
    window[the window]

    code -- "resolves the navigator from a mounted widget" --> navigator
    navigator -- "finds a Navigator ancestor, or the window" --> lookup
    navigator -- "takes the window's root navigator" --> window

    classDef endpoint fill:none
    class code,lookup,window endpoint
```

#### A ViewModel reaches the navigator

A ViewModel's navigator, from its type to the navigator each call reaches.

```mermaid
flowchart LR
    code[the app's code]
    protocols["navigation/<br>protocols.py"]
    navigator["navigation/<br>navigator.py"]
    proxy["navigation/<br>proxy.py"]

    code -- "types the navigator a ViewModel takes" --> protocols
    code -- "asks for a stand-in made from a widget" --> navigator
    navigator -- "makes the stand-in" --> proxy
    code -- "calls the navigator through the stand-in" --> proxy
    proxy -- "forwards each call to the navigator it resolves" --> navigator

    classDef endpoint fill:none
    class code endpoint
```

#### A screen enters

A screen, from the code that gives it to its route on the stack.

```mermaid
flowchart LR
    code[the app's code]
    dsnav[the design system's navigator]
    navigator["navigation/<br>navigator.py"]
    route["navigation/<br>route.py"]
    kernel[the transition kernel]
    children[the children store]

    code -- "gives it screens, at its construction or as a push" --> navigator
    navigator -- "builds an intent's screen through the factory its type maps to" --> code
    navigator -- "asks for the transition of a screen given none" --> dsnav
    navigator -- "wraps each screen in a route with its transition" --> route
    navigator -- "stops a motion still running" --> kernel
    navigator -- "puts the route on the stack" --> kernel
    navigator -- "runs the enter motion of a pushed screen" --> kernel
    kernel -- "reports each step and the end of the motion" --> navigator
    navigator -- "adds the screen as its child" --> children

    classDef endpoint fill:none
    class code,dsnav,kernel,children endpoint
```

#### A screen is painted

The screens a frame shows, from the navigator to the composer that paints
them.

```mermaid
flowchart LR
    code[the app's code]
    dsnav[the design system's navigator]
    navigator["navigation/<br>navigator.py"]
    composer["navigation/<br>layer_composer.py"]
    base[the widget base]

    code & dsnav -- "give the navigator its composer" --> navigator
    navigator -- "asks for a frame as its screens change and move" --> base
    navigator -- "has the top screen painted, or a frame of the two screens in motion" --> composer

    classDef endpoint fill:none
    class code,dsnav,base endpoint
```

#### A screen leaves

The top screen, from a pop or a back action to the disposal of its route.

```mermaid
flowchart LR
    code[the app's code]
    window[the window]
    navigator["navigation/<br>navigator.py"]
    route["navigation/<br>route.py"]
    tasks[the framework's tasks]
    backhandlers[the back handlers]
    kernel[the transition kernel]
    children[the children store]

    code -- "pops the top screen" --> navigator
    window -- "asks for a pop for a back action" --> navigator
    navigator -- "runs a pop as a task" --> tasks
    tasks -- "runs the pop" --> navigator
    navigator -- "asks the top screen whether it lets the pop through" --> backhandlers
    navigator -- "takes the route off the stack, with its exit motion" --> kernel
    kernel -- "reports each step and the end of the motion" --> navigator
    kernel -- "disposes the route, which unmounts its screen" --> route
    navigator -- "removes the screen from its children" --> children

    classDef endpoint fill:none
    class code,window,tasks,backhandlers,kernel,children endpoint
```

#### The stack is asked about

The stack, as the window and the tests read it.

```mermaid
flowchart LR
    window[the window]
    harness[the test harness]
    navigator["navigation/<br>navigator.py"]

    window -- "asks whether a pop is possible, for a back key" --> navigator
    harness -- "reads the screens on the stack, and whether a navigation is in flight" --> navigator

    classDef endpoint fill:none
    class window,harness endpoint
```

#### A reload carries the stack

The screens pushed as intents, from the old navigator to the rebuilt one.

```mermaid
flowchart LR
    dev[the dev runner]
    code[the app's code]
    navigator["navigation/<br>navigator.py"]
    route["navigation/<br>route.py"]
    kernel[the transition kernel]
    children[the children store]

    dev -- "carries the intents pushed across a reload or a restart" --> navigator
    navigator -- "builds each intent's screen through the factory its type's name maps to" --> code
    navigator -- "wraps each screen in a route with its transition" --> route
    navigator -- "puts each route on the stack, with no motion" --> kernel
    navigator -- "adds each screen as its child" --> children

    classDef endpoint fill:none
    class dev,code,kernel,children endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `navigation/navigator.py` | `Navigator`, the widget that keeps a stack of screens and shows the top one |
| `navigation/route.py` | `Route`, one screen on the stack with the transition it moves with, which unmounts the screen at its disposal |
| `navigation/layer_composer.py` | `NavigationLayerComposer`, the contract a design system paints a screen or a frame of a motion to, with the facts of the frame it gets |
| `navigation/proxy.py` | `NavigatorProxy`, the stand-in `Navigator.proxy` makes from a widget, a `ContextProxy` subclass |
| `navigation/protocols.py` | `NavigatorProtocol`, the surface a ViewModel is typed against, which a navigator and its stand-in keep |
| the app's code | the app's own code: its widgets, its handlers, its ViewModels and the factories of its intents |
| the window | the holder of a window's root navigator, which asks it for a pop for a back action: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the context lookup | the walk up from a widget behind `Navigator.of`: `widgeting/context_lookup.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the design system's navigator | the `Navigator` subclass a design system adds, with its default transition and its composer: [MATERIAL.md](MATERIAL.md) |
| the transition kernel | which routes enter, stay and exit, and the motion of each: `transition/stack.py`, `transition/engine.py` and `transition/spec.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| the children store | a widget's children, each linked and mounted as it joins and unmounted and unlinked as it leaves: `widgeting/widget_children.py` and `widgeting/children_store.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the framework's tasks | where the framework's tasks are born: `widgeting/callbacks.py` ([ERROR_HANDLING.md](ERROR_HANDLING.md)) |
| the back handlers | the root of the top screen, which may refuse a pop or hand the question to its child: `modifiers/will_pop.py`, `widgets/box.py` and `widgeting/widget_builder.py` ([MODIFIER.md](MODIFIER.md), [BOX.md](BOX.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the widget base | the base every widget shares, which asks the window for a frame: `widgeting/widget.py` and `widgeting/widget_kernel.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the test harness | the app a test drives, which names the screens on the root stack: `testing/harness.py` ([TESTING.md](TESTING.md)) |
| the dev runner | the runner of an app under hot reload, which carries the intents pushed: `dev/navigation_snapshot.py` and `dev/restart.py` ([HOT_RELOAD.md](HOT_RELOAD.md)) |

### Sequence

#### A push brings a screen in

One push, from the app's call to the new screen on top of the stack.

```mermaid
sequenceDiagram
    participant C as the app's code
    participant D as the design system's navigator
    participant N as navigation/<br>navigator.py
    participant R as navigation/<br>route.py
    participant K as the transition kernel
    participant X as the children store

    C->>N: pushes a screen or an intent
    opt a motion still runs
        N->>K: stops the motion
        opt it is a pop's exit motion
            N->>K: marks the route the pop was taking off active again
        end
    end
    opt the screen beneath is not yet its child
        N->>X: adds the screen beneath as its child
    end
    opt an intent
        N->>C: builds the intent's screen through the factory its type maps to
    end
    opt no transition given
        N->>D: asks for the transition of a screen given none
    end
    N->>R: wraps the screen in a route with its transition
    N->>K: puts the route on the stack, active
    N->>X: adds the screen as its child
    opt a screen lies beneath, the route's transition moves and the navigator is mounted
        N->>K: starts the enter motion
        K->>N: the enter motion ends
    end
```

#### A pop takes the top screen off

One pop, from its request to the removal of its screen.

```mermaid
sequenceDiagram
    participant C as the app's code
    participant W as the window
    participant T as the framework's tasks
    participant N as navigation/<br>navigator.py
    participant S as the back handlers
    participant K as the transition kernel
    participant R as navigation/<br>route.py
    participant X as the children store

    alt a pop
        C->>N: pops the top screen
        N->>T: runs the pop as a task
        T->>N: runs the pop
    else a back action
        W->>N: asks for a pop
    end
    N->>S: asks the top screen whether it lets the pop through
    alt the screen refuses
        S->>N: refuses, and the pop stops
    else the screen lets it through
        S->>N: lets it through
        N->>K: marks the route exiting
        opt the route's transition moves, the navigator is mounted and no other pop waits
            N->>K: starts the exit motion
            K->>N: the exit motion ends
        end
        N->>K: completes the exit
        K->>R: disposes the route, which unmounts its screen
        N->>X: removes the screen from its children
    end
```

### Rules

- `navigation/` imports no design system's package and nothing from
  `overlay/`.
- A route leaves `Navigator._stack` only after `_pop_once` asked its screen.
