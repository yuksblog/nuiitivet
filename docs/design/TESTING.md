# Testing

## Testing

Testing lets an app's tests mount a widget or run a screen with no window on
screen, on the test's own thread. It reports what a test would otherwise pass
over: a callback that raised, a subscription left open, work the test never
waited for.

### Structure

The roles of testing, and who reaches whom.

```mermaid
flowchart LR
    tests[the tests]
    state[the module-level state]
    aio[the asyncio loop]
    app[the app under test]
    core[the interaction core]
    subgraph T[testing]
        plugin["testing/<br>plugin.py"]
        harnesses[the harnesses]
        clock["testing/<br>clock.py"]
        trackers[the trackers]
    end

    tests <--> T
    T --> state & aio & core & app
    core --> app
    plugin --> harnesses & clock & trackers
    harnesses --> clock & trackers

    classDef endpoint fill:none
    class tests,state,aio,app,core endpoint
```

| Box | Role |
| --- | --- |
| `testing/plugin.py` | the pytest plugin, which keeps each test, its clock and its harnesses apart from every other test |
| the harnesses | what a test reaches the app under test through, the host of a widget or a screen and the node a query returns: `testing/mount.py`, `testing/harness.py`, `testing/_support.py` and `testing/node.py` |
| `testing/clock.py` | `HarnessClock`, the clock that runs its callbacks only when a test or a harness pumps it, on the thread that pumps |
| the trackers | what records, during a test, the tasks the framework starts, the failures it contains and every subscription made, for a harness to wait on or report: `testing/_tasks.py`, `testing/_contained.py` and `testing/_leaks.py` |
| the tests | pytest and the app's own tests, the test functions and their fixtures |
| the module-level state | the framework's module-level hooks, switches, containers and registries that `testing/` installs its clock, its subscription tracker, its task observer and its error sink in, saves and restores, or clears, such as those of `observable/runtime.py`, `common/contained.py` and `rendering/skia/font.py` ([OBSERVABLE.md](OBSERVABLE.md), [ERROR_HANDLING.md](ERROR_HANDLING.md), [TYPOGRAPHY.md](TYPOGRAPHY.md)) |
| the asyncio loop | asyncio's event loop, which runs the tasks the framework starts |
| the app under test | the screen or the widget a test hands a harness, with the framework code that runs it: such as `material/app.py`, `runtime/window.py` and `widgeting/view_model.py` ([MATERIAL.md](MATERIAL.md), [APP_WINDOW.md](APP_WINDOW.md), [VIEW_MODEL.md](VIEW_MODEL.md)) |
| the interaction core | the verbs, the settle and the queries a harness shares with the dev bridge: `_interaction/action.py` and `_interaction/perception.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |

### Sequence

#### A test runs

One test, from the plugin's setup to its teardown.

```mermaid
sequenceDiagram
    participant T as the tests
    participant P as testing/<br>plugin.py
    participant H as the harnesses
    participant K as the trackers
    participant S as the module-level state

    T->>P: sets up the test
    P->>S: saves the hooks, the switches and the registries
    P->>S: clears the containers
    P->>K: starts tracking the subscriptions
    P->>K: starts recording the contained failures
    T->>P: builds a harness through a fixture
    P->>H: builds the harness
    T->>P: tears down the harness fixtures
    P->>H: closes each harness a fixture built
    H->>K: runs the leak check
    T->>P: tears down the test
    opt a harness was left open
        P->>H: closes each harness the test left open
        H->>K: runs the leak check
    end
    P->>K: stops tracking the subscriptions
    P->>K: stops recording the contained failures
    P->>S: clears the containers
    P->>S: restores the hooks, the switches and the registries
    opt a contained failure no harness claimed or excused
        P->>T: fails the test, or warns
    end
```

### Rules

- Only `testing/` writes `_task_observers` of `widgeting/callbacks.py`.
- Only `testing/` writes `_error_sinks` of `common/contained.py`.
- Each container a framework module keeps at module level, where a test can
  leave a widget, a window or a callback that a later test would reach, is
  cleared by `testing/plugin.py` at both ends of a test without
  `isolate=False`.
- Each hook or switch that a framework module keeps at module level and a
  test can set, the clock and the subscription tracker aside, is saved by
  `testing/plugin.py` before a test without `isolate=False`, and restored
  after every harness of the test has closed.
- Each registry that a module fills at import or at startup,
  `_FONT_REGISTRY` and `_EXTRA_CACHE_CLEARERS` of `rendering/skia/font.py`,
  `_functions` of `remote/function.py` and `_server_only` of
  `remote/scope.py`, is copied by `testing/plugin.py` before a test without
  `isolate=False`, and put back in place after every harness of the test has
  closed. An entry of `_EXTRA_CACHE_CLEARERS`, `_functions` or `_server_only`
  that a module registered while the test imported it stays while that
  module stays imported.
- `testing/plugin.py` starts tracking a test's subscriptions before the
  test's own fixtures run, and stops after every harness of the test has
  run its leak check.
- `testing/plugin.py` records every failure contained during a test, unless
  the test sets `callback_errors="off"`, and reports only those no harness
  claimed or excused, after every harness of the test has closed.
- A harness lays out the tree, dispatches input to it and finds a widget by
  key or label in it only through the interaction core.
- No module of `nuiitivet` outside `testing/` imports from `testing/`.
