# Navigation

## Navigation

Navigation shows the top screen of a stack the app pushes and pops. Each
screen moves in and out with its own transition.

### Structure

The roles of navigation, and who reaches whom.

```mermaid
flowchart LR
    callers[the callers]
    window[the window]
    dev[the dev tools]
    dsnav[the design system's navigator]
    kernel[the transition kernel]
    back[the back handlers]
    rest[the rest of the framework]
    subgraph N[navigation]
        navigator[the navigator]
        standin[the stand-in]
    end

    navigator <--> standin

    callers --> N
    window --> N
    dev --> N
    N <--> dsnav
    N <--> kernel
    N --> back
    N <--> rest

    classDef endpoint fill:none
    class callers,window,dev,dsnav,kernel,back,rest endpoint
```

| Box | Role |
| --- | --- |
| the navigator | the widget that keeps a stack of screens, each in a route with the transition it moves with, and shows the top one: `navigation/navigator.py` and `navigation/route.py` |
| the stand-in | the navigator a ViewModel holds with no widget in hand, resolved again at each call: `navigation/proxy.py` |
| the callers | the app's code, which builds a navigator, finds it from a widget, pushes or pops a screen or asks for the stand-in, and gives it the factories of its intents and its composer |
| the window | the holder of a window's root navigator, which builds it, adds its top screen before the mount and asks it for a pop for a back action: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the dev tools | the code that reads the screens on the stack and whether a navigation is in flight, or carries the intents pushed across a reload or a restart: `testing/harness.py`, `dev/navigation_snapshot.py` and `dev/restart.py` ([TESTING.md](TESTING.md), [HOT_RELOAD.md](HOT_RELOAD.md)) |
| the design system's navigator | the `Navigator` subclass a design system adds, with its default transition and its composer ([MATERIAL.md](MATERIAL.md)) |
| the transition kernel | which routes enter, stay and exit, the motion of each, and the disposal of a route that leaves: `transition/stack.py`, `transition/engine.py` and `transition/spec.py` ([ANIMATION_SYSTEM.md](ANIMATION_SYSTEM.md)) |
| the back handlers | the root of the top screen, which answers `handle_back_event`: it may refuse a pop or hand the question to its child ([MODIFIER.md](MODIFIER.md), [BOX.md](BOX.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md)) |
| the rest of the framework | the framework's other code that navigation calls or that asks which screens it shows, such as `widgeting/widget_children.py`, `widgeting/context_lookup.py`, `widgeting/callbacks.py` and `widgeting/shown.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [APP_WINDOW.md](APP_WINDOW.md), [ERROR_HANDLING.md](ERROR_HANDLING.md), [SHOWN_WIDGETS.md](SHOWN_WIDGETS.md)) |

### Rules

- `navigation/` imports no design system's package and nothing from
  `overlay/`.
- Every path of the navigator that takes a route off its stack first asks
  the route's screen through `handle_back_event`.
