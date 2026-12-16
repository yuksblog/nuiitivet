# Error Handling

## Containment

An exception out of the app's handler, hook or callback never stops the app:
the framework logs it once and carries on. Under a test, what the framework
reports fails the test instead.

### Structure

#### A handler raises

An exception out of an app's handler, from the code that hands the handler
over to the log.

```mermaid
flowchart LR
    callers[the handler callers]
    callbacks["widgeting/<br>callbacks.py"]
    code[the app's code]
    once["common/<br>logging_once.py"]

    callers -- "hand over an app's handler" --> callbacks
    callbacks -- "calls the handler" --> code
    callbacks -- "logs each distinct failure once" --> once

    classDef endpoint fill:none
    class callers,code endpoint
```

#### An async handler raises

An exception out of an async handler, from the code that hands the handler
over to the log, by way of the handler's task.

```mermaid
flowchart LR
    callers[the handler callers]
    callbacks["widgeting/<br>callbacks.py"]
    code[the app's code]
    aio[the asyncio loop]
    once["common/<br>logging_once.py"]

    callers -- "hand over an app's handler" --> callbacks
    callbacks -- "calls the handler" --> code
    callbacks -- "runs the coroutine it returned as a task" --> aio
    aio -- "steps the handler's coroutine" --> code
    callbacks -- "logs each distinct failure once, in the task" --> once

    classDef endpoint fill:none
    class callers,code,aio endpoint
```

#### A hook or a callback raises

An exception out of the app's hook or callback that the framework calls
itself, from the site that catches it to the log and the report.

```mermaid
flowchart LR
    sites[the containment sites]
    code[the app's code]
    once["common/<br>logging_once.py"]
    report["common/<br>contained.py"]

    sites -- "call the app's hooks and callbacks directly" --> code
    sites -- "log the failure once" --> once
    sites -- "report the failure" --> report

    classDef endpoint fill:none
    class sites,code endpoint
```

#### A test hears of the failure

A contained failure under a test, from the report to the test that caused
it.

```mermaid
flowchart LR
    support[the harness's sink and registry]
    plugin["testing/<br>plugin.py"]
    sites[the containment sites]
    callbacks["widgeting/<br>callbacks.py"]
    report["common/<br>contained.py"]
    aio[the asyncio loop]
    tests[the app's tests]

    support -- "adds and removes its error sink" --> report
    support -- "adds and removes its task observer" --> callbacks
    plugin -- "drops what a test left observing or pending" --> callbacks & report
    plugin -- "marks each test's start" --> report
    sites -- "report the failure" --> report
    callbacks -- "reports a handler's failure" --> report
    report -- "hands each report to the sinks" --> support
    callbacks -- "reports each task it creates" --> support
    callbacks -- "lets an async handler's failure end its task" --> aio
    aio -- "reports the task's end, with its failure" --> support
    support -- "raises the failure at a settle, a wait or the close" --> tests

    classDef endpoint fill:none
    class support,plugin,sites,aio,tests endpoint
```

#### An async handler finds no loop under a test

An async handler handed over in a test with no running loop, from the code
that hands it over to the test's action.

```mermaid
flowchart LR
    callers[the handler callers]
    callbacks["widgeting/<br>callbacks.py"]
    tests[the app's tests]

    callers -- "hand over an app's async handler" --> callbacks
    callbacks -- "refuses async work while a harness observes and no loop runs" --> callers
    callers -- "let the refusal through to the test's action" --> tests

    classDef endpoint fill:none
    class callers,tests endpoint
```

#### A failure is logged once

A record of a failure or a fallback, from the code that carries on past it to
the standard library's logging.

```mermaid
flowchart LR
    logsites[the log sites]
    once["common/<br>logging_once.py"]
    logging[the standard library's logging]

    logsites -- "log a failure or a fallback once per key" --> once
    once -- "emits the record" --> logging

    classDef endpoint fill:none
    class logsites,logging endpoint
```

#### The de-duplication is switched

The de-duplication, from the code that switches, reads or resets it.

```mermaid
flowchart LR
    capture["dev/<br>runtime_capture.py"]
    once["common/<br>logging_once.py"]
    slowcalls["dev/<br>slow_calls.py"]
    plugin["testing/<br>plugin.py"]

    capture -- "turns the de-duplication off for a verbose log, and on again" --> once
    slowcalls -- "asks whether the de-duplication is on" --> once
    plugin -- "resets the de-duplication around each test" --> once

    classDef endpoint fill:none
    class capture,slowcalls,plugin endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `widgeting/callbacks.py` | containment's own code: the call of an app's handler, an async one as a task |
| `common/contained.py` | the report of a contained failure to the sinks a test's harness adds |
| `common/logging_once.py` | the log of a failure or a fallback once per key its site names, unless a dev session turns the de-duplication off |
| the handler callers | the code that hands an app's handler over to run, such as `widgets/interaction.py`, `menubar/controller.py` and a design system's widgets ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md), [MENU_BAR.md](MENU_BAR.md), [MATERIAL.md](MATERIAL.md)) |
| the app's code | the app's own code: its handlers, its hooks and its callbacks |
| the asyncio loop | asyncio's event loop on the UI thread, or a test's own loop, where an async handler runs as a task ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md)) |
| the containment sites | the code that calls the app's hooks and callbacks itself and catches what they raise, such as `widgeting/widget_builder.py`, `observable/_notify.py` and `layout/for_each.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [OBSERVABLE.md](OBSERVABLE.md), [LAYOUT.md](LAYOUT.md)) |
| the harness's sink and registry | the harness of a test, with the error sink and the task registry it installs: `testing/_support.py`, `testing/_contained.py` and `testing/_tasks.py` ([TESTING.md](TESTING.md)) |
| the app's tests | the app's own tests: the test functions and their fixtures |
| the log sites | the framework's code that logs a failure or a fallback it carries on past, such as `backends/pyglet/runner.py`, `runtime/app_events.py` and `layout/layout_engine.py` ([APP_WINDOW.md](APP_WINDOW.md), [INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the standard library's logging | the loggers named after each framework module, under `nuiitivet` |
| `dev/runtime_capture.py` | the dev bridge's capture of the runtime log, with its verbose switch ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `dev/slow_calls.py` | the dev bridge's report of a slow call ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `testing/plugin.py` | the pytest plugin, which isolates each test ([TESTING.md](TESTING.md)) |

### Rules

- A containment site hands each exception it catches out of the app's code to
  `report_contained()`.
- A containment site logs each exception it catches out of the app's code
  through `exception_once_per_exc()`.
- Work that can outlive the test that started it, such as a thread the
  framework starts, hands `report_contained()` the `boundary()` it started
  under, so its failure cannot fail a later test.
- Any code that catches an exception out of the app's code, the containment
  sites and the handler callers among it, lets `UnschedulableAsyncWork`
  through.
- No module of the framework adds a handler to a logger.
