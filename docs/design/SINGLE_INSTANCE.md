# Single Instance

## Single Instance

The single instance keeps one running process of an app per user session.
A later launch hands its arguments to that process and exits.

### Structure

The roles of the single instance, and who reaches whom.

```mermaid
flowchart LR
    app[the app]
    clock[the clock]
    os[the platform]
    subgraph S[the single instance]
        si["platform/<br>single_instance.py"]
        bridges[the bridges]
    end

    si --> bridges

    app --> S
    S --> clock & os

    classDef endpoint fill:none
    class app,clock,os endpoint
```

| Box | Role |
| --- | --- |
| `platform/single_instance.py` | the one path between the app and the bridges: the lock a launch takes, what a later launch sends, and each launch or reopen event handed to the app on the UI thread |
| the bridges | the lock and the channel as each OS provides them, and the reopen event of macOS: `platform/single_instance_posix.py`, `platform/single_instance_win32.py` and `platform/single_instance_cocoa.py` |
| the app | the app, which takes the lock, and the desktop runner, which has the app hand on later launches while its loop runs and release the lock when it ends: `runtime/app.py` and `backends/pyglet/runner.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the clock | the clock the backend installs, on which a later launch or a reopen event reaches the UI thread: `observable/runtime.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the platform | what the bridges reach the OS through: `flock` and Unix domain sockets, Win32 through ctypes, and the application delegate of AppKit through pyglet's `cocoapy` |

### Platforms

| Role | Windows | Linux | macOS | Browser |
| --- | --- | --- | --- | --- |
| the bridges | `platform/single_instance_win32.py` | `platform/single_instance_posix.py` | `platform/single_instance_posix.py` and `platform/single_instance_cocoa.py` | none: `App.request_single_instance_lock` takes no lock |

### Rules

- A desktop backend has the app hand on later launches and reopen events
  once its loop starts. It has the app release the lock once the loop ends.
- `platform/single_instance_posix.py`, `platform/single_instance_win32.py`
  and `platform/single_instance_cocoa.py` are imported only on the
  platforms they serve.
- The bridges import nothing from `runtime/`.
