# Animation System

## Animation System

The animation system moves a value toward its target over time. It moves a
screen or an overlay entry in and out.

### Structure

The roles of the animation system, and who reaches whom.

```mermaid
flowchart LR
    callers[the callers]
    stacks[the presentation stacks]
    observable[observable/]
    subgraph A[the animation system]
        values[the animated values]
        engine["transition/<br>engine.py"]
        stack["transition/<br>stack.py"]
        spec["transition/<br>spec.py"]
        state["transition/<br>state.py"]
    end

    engine --> values

    callers --> A
    stacks <--> A
    A --> observable

    classDef endpoint fill:none
    class callers,stacks,observable endpoint
```

| Box | Role |
| --- | --- |
| the animated values | a value that moves toward its target on a curve or a spring, as a vector of floats, one published step per tick: `animation/animatable.py`, `animation/motion.py` and `animation/converter.py` |
| `transition/engine.py` | `TransitionEngine`, which runs a presentation stack's motion as a progress and reports each step and the end |
| `transition/stack.py` | `StackRuntime`, the entries of a presentation stack, each entering, active or exiting until it is disposed |
| `transition/spec.py` | `TransitionSpec`, the transition an entry moves with, the empty spec among them, whose motion for a phase the presentation stacks read and whose look a design system resolves |
| `transition/state.py` | `TransitionState`, the phase and the progress of an overlay entry's motion, as `State`s |
| the callers | the code that builds a motion, runs an animated value or names the empty spec, such as the app's code, `modifiers/visible.py` and `material/buttons.py` ([MODIFIER.md](MODIFIER.md), [MATERIAL.md](MATERIAL.md)) |
| the presentation stacks | the widgets that keep a stack of entries moving in and out, and the entries the stack disposes: `navigation/navigator.py`, `navigation/route.py` and `overlay/overlay.py` ([NAVIGATION.md](NAVIGATION.md), [OVERLAY.md](OVERLAY.md)) |
| `observable/` | the `State`s an animated value publishes each step through and an overlay entry's phase and progress are kept in, and the installed clock an animated value steps on: `observable/value.py`, `observable/combine.py` and `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |

### Rules

- `animation/` imports from the framework only `observable/`.
- `transition/` imports from the framework only `animation/` and
  `observable/`.
- `transition/` reads the `motion` of a `TransitionDefinition` and never
  its `pattern`.
