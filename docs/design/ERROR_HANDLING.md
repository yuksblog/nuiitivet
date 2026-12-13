# Error Handling

## The Containment and the Log

Containment lets the app carry on past a handler, a hook or a callback that
raises. The log still hears of each distinct failure or fallback once.

### Structure

#### A handler runs

An app's event handler, from the code that hands it over to the call or the
task that runs it, and the dev tools that watch it.

```mermaid
flowchart LR
    callers[the handler callers]
    callbacks["widgeting/<br>callbacks.py"]
    code[the app's code]
    aio[the asyncio loop]
    observable[observable/]
    probe["common/<br>call_probe.py"]
    restart["dev/<br>restart.py"]

    callers -- "hand over an app's handler" --> callbacks
    callbacks -- "calls the handler" --> code
    callbacks -- "runs an async handler as a task" --> aio
    callbacks -- "runs an async handler outside the caller's batch" --> observable
    callbacks -- "times the handler in a dev session" --> probe
    restart -- "installs its handler task listener" --> callbacks
    callbacks -- "tells the listener of each async handler's task" --> restart

    classDef endpoint fill:none
    class callers,code,aio,observable,probe,restart endpoint
```

#### A failure is contained

An exception out of the app's code, from the site that catches it to the log
and the test that hear of it.

```mermaid
flowchart LR
    sites[the containment sites]
    callbacks["widgeting/<br>callbacks.py"]
    once["common/<br>logging_once.py"]
    code[the app's code]
    harness[the test harness]

    sites -- "call the app's hooks and callbacks" --> code
    callbacks -- "calls the handler" --> code
    sites & callbacks -- "log the failure once" --> once
    sites -- "report the failure" --> callbacks
    harness -- "adds and removes its error sink" --> callbacks
    callbacks -- "hands each report to the sinks" --> harness

    classDef endpoint fill:none
    class sites,code,harness endpoint
```

#### A record is logged once

A record, from the code that logs it to the standard library's logging, and
the code that sets or reads whether a seen key logs again.

```mermaid
flowchart LR
    logsites[the log sites]
    once["common/<br>logging_once.py"]
    logging[the standard library's logging]
    capture["dev/<br>runtime_capture.py"]
    slowcalls["dev/<br>slow_calls.py"]
    plugin["testing/<br>plugin.py"]

    logsites -- "log a failure or a fallback once per key" --> once
    once -- "emits the record" --> logging
    capture -- "turns the de-duplication off and on for a verbose log" --> once
    slowcalls -- "asks whether the de-duplication is off" --> once
    plugin -- "resets the de-duplication around each test" --> once

    classDef endpoint fill:none
    class logsites,logging,capture,slowcalls,plugin endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `widgeting/callbacks.py` | containment's own code: the run of an app's event handler, and the report of a contained failure to a test's sinks |
| `common/logging_once.py` | logs a record once per key its call site names, unless a dev session turns the de-duplication off |
| the handler callers | the code that hands an app's event handler over to run, such as `widgets/interaction.py`, `menubar/controller.py` and a design system's widgets ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md), [MENU_BAR.md](MENU_BAR.md), [MATERIAL.md](MATERIAL.md)) |
| the app's code | the app's own code: its event handlers, its lifecycle hooks and its callbacks |
| the asyncio loop | asyncio's event loop on the UI thread, where an async handler runs as a task ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md)) |
| `observable/` | the batch an async handler runs outside of: `observable/batching.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| `common/call_probe.py` | the slot a dev session's slow-call reporter sits in, `None` in production ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `dev/restart.py` | the restart carry, which keeps the value each `State` held before a running event handler's task wrote it ([HOT_RELOAD.md](HOT_RELOAD.md)) |
| the containment sites | the code of `widgeting/` that catches an exception out of the app's hooks and callbacks and carries on: `widgeting/widget_lifecycle.py`, `widgeting/widget_binding.py`, `widgeting/widget_builder.py`, `widgeting/view_model.py` and `widgeting/widget_size_change.py` ([WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [VIEW_MODEL.md](VIEW_MODEL.md), [GEOMETRY.md](GEOMETRY.md)) |
| the test harness | the code that raises a contained failure in the test that caused it: `testing/_support.py` and `testing/_contained.py` ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md)) |
| the log sites | the framework's code that logs a failure or a fallback it carries on past, such as `backends/pyglet/runner.py`, `observable/_notify.py` and `widgets/raster_surface.py` ([APP_WINDOW.md](APP_WINDOW.md), [OBSERVABLE.md](OBSERVABLE.md)) |
| the standard library's logging | the loggers named after each framework module, under `nuiitivet` |
| `dev/runtime_capture.py` | the dev bridge's capture of the runtime log, with its verbose switch ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `dev/slow_calls.py` | the dev bridge's report of a slow call ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| `testing/plugin.py` | the pytest plugin, which isolates each test ([CONCURRENCY_MODEL.md](CONCURRENCY_MODEL.md)) |

### Rules

- A containment site hands each exception it contains to
  `report_contained()`.
- A site that contains the app's code lets `UnschedulableAsyncWork` through.
- No module of the framework adds a handler to a logger.
