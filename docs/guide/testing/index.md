# Testing

Installing `nuiitivet` adds a pytest plugin that every test of an app's suite
runs under. `nuiitivet.testing` runs a widget or a screen with no window.

## Which page

| You want to | Read |
| --- | --- |
| Test what a ViewModel does, with no widget | [Testing a ViewModel](view_models.md) |
| Test what one widget shows for the `State` it is given | [Testing a widget](widgets.md) |
| Click and type in a screen, and check what it shows or the screen it opens | [Testing a screen](screens.md) |
| Test a handler that awaits a dialog, or wait for a delay after an action | [Testing async flows](async.md) |
| Know what every test gets: a clean start, delayed work that waits, a raising callback that fails the test | [The pytest plugin](plugin.md) |
| Fire a `debounce`, or apply a worker thread's `State` write, in a test | [The pytest plugin](plugin.md#fire-delayed-work) |
| Change what the plugin does for one test, a file or the suite | [The pytest plugin](plugin.md#change-a-default) |
| Run tests under `unittest`, or without the nuiitivet plugin | [Testing without the pytest plugin](without_plugin.md) |
| Fix pytest's "fixture 'nuiitivet_app' not found" | [Testing without the pytest plugin](without_plugin.md#if-pytest-reports-fixture-nuiitivet_app-not-found) |
| Test the running app from outside its process, end to end | [The dev bridge](../coding_agent/dev_bridge.md) |

---

## Next Steps

- [Testing a ViewModel](view_models.md)
- [Guides](../index.md)
