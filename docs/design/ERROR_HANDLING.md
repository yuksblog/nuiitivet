# Error Handling

## Error Handling

An exception out of the app's code never stops the app. Each distinct
failure is logged once. Under a test harness, the failure also fails the
test.

### Structure

The roles that keep a failure of the app's code from stopping the app, and
who reaches whom.

```mermaid
flowchart LR
    callers[the callers]
    code[the app's code]
    harness[the test harness]
    dev[the dev session]
    aio[the asyncio loop]
    logging[Python's logging]
    subgraph C[error handling]
        callbacks["widgeting/<br>callbacks.py"]
        contained["common/<br>contained.py"]
        once["common/<br>logging_once.py"]
    end

    callers <--> C
    callers --> code
    harness --> callers & C
    dev <--> C
    C --> code & aio & logging
    callbacks --> contained & once
    contained --> once

    classDef endpoint fill:none
    class callers,code,harness,dev,aio,logging endpoint
```

| Box | Role |
| --- | --- |
| `widgeting/callbacks.py` | the one place the framework starts an app's handler, its failure contained, or a task, each seen by a test harness |
| `common/contained.py` | the report of a contained failure to the sinks a test harness adds |
| `common/logging_once.py` | the log of a failure or a fallback once per key, unless a dev session turns the de-duplication off |
| the callers | the framework's code that runs the app's code or holds the batch it writes in, calling a handler, a hook or a callback or starting a task, such as `widgets/interaction.py`, `observable/` and `backends/pyglet/event_loop.py` ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md), [OBSERVABLE.md](OBSERVABLE.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md)) |
| the app's code | the app's own handlers, hooks and callbacks, and the widgets it defines |
| the test harness | the harness of a test, which drives the callers, adds the sinks and the task observers and resets them between tests: `testing/_support.py`, `testing/_contained.py`, `testing/_tasks.py` and `testing/plugin.py` ([TESTING.md](TESTING.md)) |
| the dev session | the dev session's capture of the runtime log, its report of a slow call, its probe of a call into the app's code and its record of what a running handler wrote: `dev/runtime_capture.py`, `dev/slow_calls.py`, `dev/restart.py` and `common/call_probe.py` ([DEV_BRIDGE.md](DEV_BRIDGE.md), [HOT_RELOAD.md](HOT_RELOAD.md)) |
| the asyncio loop | the event loop on the UI thread, or a test's own loop, that runs every task the framework starts |
| Python's logging | the standard library's loggers, one per framework module under `nuiitivet` |

### Rules

- A caller that contains an exception out of the app's code catches
  `Exception`, never `BaseException`.
- A caller that contains an exception out of the app's code logs it through
  `exception_once_per_exc()`.
- A caller that catches an exception out of the app's code hands it to
  `report_contained()`, unless it re-raises it in a task `spawn_task()`
  started while a test harness observes.
- No `except` between the test harness and `spawn_task()` stops
  `UnschedulableAsyncWork`.
