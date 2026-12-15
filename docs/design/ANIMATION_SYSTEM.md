# Animation System

## The Animation System

The animation system moves a widget's values toward their targets over time.
It also moves a screen or an overlay entry in and out.

### Structure

#### A value moves to its target

An animated value, from the code that aims it to the steps it publishes.

```mermaid
flowchart LR
    code[the app's code]
    widgets[the framework's widgets]
    animatable["animation/<br>animatable.py"]
    motion["animation/<br>motion.py"]
    converter["animation/<br>converter.py"]
    clock[the clock]
    state[the State]

    code & widgets -- "build the motion a value moves on" --> motion
    widgets -- "pick the converter of a value that is no float" --> converter
    code & widgets -- "aim a value at its target" --> animatable
    code & widgets -- "follow the value" --> animatable
    animatable -- "steps the value toward the target" --> motion
    animatable -- "turns the value into a vector and back" --> converter
    animatable -- "schedules the steps of the running values on one interval" --> clock
    animatable -- "publishes each step through a State" --> state

    classDef endpoint fill:none
    class code,widgets,clock,state endpoint
```

#### A transition is defined

A transition, from the code that builds it to the motion and the pattern it
carries, or to the empty spec.

```mermaid
flowchart LR
    code[the app's code]
    dstrans[the design system's transitions]
    definition["animation/<br>transition_definition.py"]
    pattern["animation/<br>transition_pattern.py"]
    motion["animation/<br>motion.py"]
    spec["transition/<br>spec.py"]

    code & dstrans -- "build a motion" --> motion
    code & dstrans -- "build a pattern" --> pattern
    code & dstrans -- "pair a motion with a pattern" --> definition
    definition -- "merges the patterns of two definitions joined" --> pattern
    code -- "switches an entry's motion off with the empty spec" --> spec

    classDef endpoint fill:none
    class code,dstrans endpoint
```

#### An entry moves in or out

A screen or an overlay entry, from its presentation stack to the end of its
motion.

```mermaid
flowchart LR
    stacks[the presentation stacks]
    stack["transition/<br>stack.py"]
    spec["transition/<br>spec.py"]
    definition["animation/<br>transition_definition.py"]
    engine["transition/<br>engine.py"]
    animatable["animation/<br>animatable.py"]
    motion["animation/<br>motion.py"]

    stacks -- "track each entry entering, active and exiting" --> stack
    stack -- "disposes each entry as its exit completes" --> stacks
    stacks -- "read the motion of a phase" --> spec
    spec -- "reads the motion of the definition held for the phase" --> definition
    stacks -- "run the enter or exit motion, or stop it" --> engine
    engine -- "reports each step and the end of the motion" --> stacks
    engine -- "aims a progress at the motion's end, or stops it" --> animatable
    engine -- "follows the progress" --> animatable
    engine -- "builds its default curve, for a spec with no motion" --> motion

    classDef endpoint fill:none
    class stacks endpoint
```

#### A frame takes its look from a pattern

The look of an entry or a widget in motion, from the progress of its motion
to the pattern that gives it.

```mermaid
flowchart LR
    overlay[the overlay]
    navigator[the navigator]
    dstrans[the design system's transitions]
    visible["modifiers/<br>visible.py"]
    state["transition/<br>state.py"]
    spec["transition/<br>spec.py"]
    pattern["animation/<br>transition_pattern.py"]

    overlay -- "keeps each entry's phase and progress" --> state
    overlay & navigator -- "have a frame painted" --> dstrans
    dstrans -- "follows an overlay entry's phase and progress" --> state
    dstrans -- "gives the empty spec no look" --> spec
    dstrans & visible -- "read the look at a progress from a definition's pattern" --> pattern

    classDef endpoint fill:none
    class overlay,navigator,dstrans,visible endpoint
```

#### A state report leaves the values out

A state report of a running app, from the dev bridge to the animated values
it skips.

```mermaid
flowchart LR
    bridge[the dev bridge]
    animatable["animation/<br>animatable.py"]

    bridge -- "leaves the animated values out, unless asked for them" --> animatable

    classDef endpoint fill:none
    class bridge endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `animation/animatable.py` | `Animatable`, a value that moves toward its target on a motion and publishes each step |
| `animation/motion.py` | `Motion`, which advances a vector toward its target by a tick's time, on a curve or a spring |
| `animation/converter.py` | `VectorConverter`, which turns a value into a vector of floats and back |
| `animation/transition_definition.py` | `TransitionDefinition`, a motion paired with a pattern |
| `animation/transition_pattern.py` | `TransitionPattern`, which gives the look at a progress as `TransitionVisuals`: an opacity, a scale and a translation |
| `transition/spec.py` | `TransitionSpec`, the transition an entry moves with, the empty spec among them, whose motion the core reads and whose look a design system resolves |
| `transition/engine.py` | `TransitionEngine`, which runs one entry's motion as a progress and reports its steps and its end |
| `transition/stack.py` | `StackRuntime`, the entries of a presentation stack, each entering, active, exiting or disposed |
| `transition/state.py` | `TransitionState`, an overlay entry's phase and progress as `State`s |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the framework's widgets | the framework's own widgets and modifiers that run an animated value, such as `layout/collapsible.py`, `modifiers/visible.py` and a design system's widgets ([LAYOUT.md](LAYOUT.md), [MODIFIER.md](MODIFIER.md), [MATERIAL.md](MATERIAL.md)) |
| the clock | the installed clock every timer runs on: `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the State | the `State` an animated value publishes its steps through, and the one its `map` derives: `observable/value.py` and `observable/computed.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the design system's transitions | the specs a design system's screens and entries move with, and the composers that paint a frame of one: [MATERIAL.md](MATERIAL.md) |
| the presentation stacks | the widgets that keep a stack of entries moving in and out: `navigation/navigator.py`, `navigation/route.py` and `overlay/overlay.py` ([NAVIGATION.md](NAVIGATION.md), [OVERLAY.md](OVERLAY.md)) |
| the overlay | the entries a window shows above its content, each with the phase and the progress of its motion, and the contract its composer paints to: `overlay/overlay.py` and `overlay/layer_composer.py` ([OVERLAY.md](OVERLAY.md)) |
| the navigator | the widget that keeps a stack of screens, and the contract its composer paints a frame of a motion to: `navigation/navigator.py` and `navigation/layer_composer.py` ([NAVIGATION.md](NAVIGATION.md)) |
| `modifiers/visible.py` | `visible`, the modifier that hides a widget, with a transition when it is given one ([MODIFIER.md](MODIFIER.md)) |
| the dev bridge | the state report of a running app: `_interaction/perception.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |

### Sequence

One motion of an entry, from the start its presentation stack asks for to
its end.

```mermaid
sequenceDiagram
    participant P as the presentation stacks
    participant K as transition/<br>stack.py
    participant S as transition/<br>spec.py
    participant E as transition/<br>engine.py
    participant A as animation/<br>animatable.py
    participant C as the clock

    P->>K: puts the entry on the stack, or marks it exiting
    alt the stack runs a motion, never for the empty spec
        P->>S: reads the motion of the phase
        P->>E: runs the motion
        E->>A: makes a progress at the start, on the motion
        E->>A: aims the progress at the end
        A->>C: schedules the steps, unless other values run
        loop each tick until the motion ends
            C->>A: ticks the running values
            A->>E: publishes the step
            E->>P: reports the step
        end
        A->>E: publishes the exact end
        E->>P: reports the end
        alt an exit
            P->>K: completes the exit
            K->>P: disposes the entry
        else an enter still marked entering
            P->>K: marks the entry active
        end
        A->>C: unschedules the steps, unless other values run
    else no motion
        alt an exit
            P->>K: completes the exit
            K->>P: disposes the entry
        else an enter still marked entering
            P->>K: marks the entry active
        end
    end
```

### Rules

- `animation/` imports from the framework only `observable/`.
- `transition/` imports from the framework only `animation/` and
  `observable/`.
- `transition/` reads a definition's motion and never its pattern.
