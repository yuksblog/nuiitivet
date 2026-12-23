# Translating foreign-framework habits into Nuiitivet

This is the core reference. Nuiitivet borrows *surface* ideas from Flutter,
SwiftUI, Jetpack Compose, React, and Rx — so the wrong version below is almost
always valid Python, which is exactly why it slips in. When you feel the reflex
to write the left column, write the right column instead.

## Table of contents

- [Imports & entry point](#imports--entry-point)
- [Component definition](#component-definition)
- [State & reactivity](#state--reactivity)
- [Text & date input](#text--date-input)
- [Layout, sizing & spacing](#layout-sizing--spacing)
- [Decoration & behavior (modifiers)](#decoration--behavior-modifiers)
- [Navigation & dialogs](#navigation--dialogs)
- [Desktop integration](#desktop-integration)

## Imports & entry point

| Tempted to write (foreign) | In Nuiitivet write |
| --- | --- |
| `from nuiitivet.widgets import Column, Text` (scattered imports) | `import nuiitivet.material as nv`, then `nv.Column`, `nv.Text` — one import root |
| `runApp(MyApp())` (Flutter) | `nv.App(nv.Window(content=build_root)).run()` — pass a **factory** for hot reload |
| `MaterialApp(home=...)` (Flutter) | `nv.App(nv.Window(content=...))`; theming via `nv.App(win, theme=nv.ThemeFactory...)` |
| `try: app.run()` then `finally: release()`, or `atexit.register(release)` — cleanup at exit | `nv.App(win, on_exit=release)`: it runs once when the app's loop ends, under `python -m nuiitivet.dev run` too. There `run()` returns at once, so code after it runs at startup. `atexit` runs only after every non-daemon thread has ended |
| `nv.Window(content=CounterApp())` — a widget **instance** as the root | `nv.Window(content=CounterApp)`, or `nv.Window(content=lambda: CounterApp(cfg))` when the constructor takes arguments — a **factory**. An instance root makes hot reload inert: every rebuild returns the same object, so edits never reach that window |

```python
# Correct — a root factory keeps hot reload working (don't call it)
import nuiitivet.material as nv

def build_root() -> nv.Widget:
    return CounterApp()

def main() -> None:
    nv.App(nv.Window(content=build_root, title="Counter")).run()
```

```python
# WRONG — instance root: hot reload can never change this window's tree
nv.App(nv.Window(content=CounterApp(), title="Counter")).run()
```

## Component definition

| Tempted to write (foreign) | In Nuiitivet write |
| --- | --- |
| `class X(StatelessWidget)` / `StatefulWidget` (Flutter) | `class X(nv.ComposableWidget)` |
| `createState()` / `initState()` / `dispose()` lifecycle overrides | Plain `__init__` to create `State`s and to keep a provider (`nv.Overlay.proxy(self)`, never `nv.Overlay.of(self)` there); override `on_mount()` for setup that needs the tree (async loading) |
| a subscription made in `initState()` / `componentDidMount` and removed in `dispose()` / a `useEffect` cleanup, or `self.bind(state.subscribe(self.method))` | `state.subscribe(self.method)` in `__init__`: the widget holds it and calls it while mounted, so nothing is removed by hand. `self.bind()` around it in `__init__` ends it at the first unmount, and a re-mounted widget stops following |
| `onAppear` / `onDisappear` (SwiftUI) | `on_mount()` / `on_unmount()` — SwiftUI's `onAppear` fires on *tree insertion*, which is exactly `on_mount`, despite the name |
| `RouteAware` / `didPushNext` / `didPopNext` (Flutter) | No equivalent exists: a covered route stays mounted and nothing fires. Pause/resume from the side causing it — the code calling `push()`, or the `State` behind a `nv.Deck` index |
| `LaunchedEffect(Unit)` / `DisposableEffect` (Compose) | An `on_mount()` override runs once per instance; from inside `build()` use `nv.on_mount(cb)` plus a flag owned outside the rebuilt subtree |
| `def build(self, context):` (Flutter signature) | `def build(self):` |
| `@Composable def X()` (Compose) | a `ComposableWidget` subclass with `build(self)` |
| React function component returning JSX | `build(self)` returning a widget tree |

```python
# Correct
class CounterApp(nv.ComposableWidget):
    def __init__(self):
        super().__init__()
        self.count = nv.State(0)

    def build(self):
        return nv.Column([
            nv.Text(self.count.map(str)),
            nv.Button("Add", on_click=self.inc),
        ])

    def inc(self):
        self.count.value += 1
```

## State & reactivity

The deepest source of leaks. Nuiitivet state lives in `nv.State`; the UI **binds** to
it. You never write code that pushes a value into a widget.

| Tempted to write (foreign) | In Nuiitivet write |
| --- | --- |
| `self.setState(() => count++)` (Flutter) | `self.count.value += 1` |
| `const [count, setCount] = useState(0)` (React) | `self.count = nv.State(0)` |
| `useEffect(...)`, `useMemo(...)`, `useRef(...)` | derive with `combine().compute()` / `map()`; hold refs as plain attributes |
| `count.subscribe(lambda v: label.set_text(v))` (Rx habit) | pass the `State` in directly: `nv.Text(self.count)` |
| `derived = computed(() => a + b)` (MobX/Vue) | `self.total = self.a.combine(self.b).compute(lambda a, b: a + b)` |
| manual `.subscribe()` to trigger a re-render | not needed — binding regenerates the affected region automatically |
| `source.debounce(0.3).subscribe(cb)` as a bare statement (Rx habit: the source owns the subscription, so dropping the handle is normal) | hold what you derive — name it, subscribe a method (`source.debounce(0.3).subscribe(self._on_query)`: the widget or ViewModel holds the chain), or keep a lambda's `Disposable` with `self.bind(...)`. Held by nothing, it is collected and never fires |
| `scan` written by hand: an empty `nv.State(0)` plus `shaped.subscribe(lambda _: self.count.set(self.count.value + 1))` (Rx habit, where the accumulator has to live outside the stream) | `self.count = shaped.scan(lambda n, _: n + 1, initial=0)` — the accumulator **is** the returned `State`'s value, so there is no second `State` to seed and no `Disposable` to hold. `initial` is required and keyword-only |
| an event carried by a `State`: `nv.State(0, compare=lambda a, b: False)`, or a counter bumped to say "it happened"; `PublishSubject` (Rx), `EventEmitter` (JS), `pyqtSignal` (Qt) | `saved = nv.Topic[str]()`, `self.saved.publish(title)`, `store.saved.subscribe(self._on_saved)`. Every publish is delivered, equal values and a worker's burst included; a method subscriber is held weakly, so a ViewModel disposes nothing |
| `compare=lambda a, b: a is b` for a numpy array or a DataFrame, or a mutable `State` fed by `subscribe` because `map` seemed to take no `compare` | `compare=nv.same_object`, on `nv.State(...)` and on every derivation: `self.frame_index.map(make_frame, compare=nv.same_object)`. Without it `==` returns an array: the `State` warns and compares every element |
| `source.where(lambda v: ...)` / `source.select(lambda v: ...)` (Rx/LINQ) | `source.filter(pred, initial=...)` and `source.map(fn)`. `initial` is required and keyword-only: a filtered `State` has no value of its own until something passes, and the caller decides what the UI shows meanwhile |
| `ChangeNotifier` with `dispose()` (Flutter), `ViewModel.onCleared()` / `viewModelScope` (Android), a plain `class XViewModel:` with a `dispose()` the widget passes to `self.bind(self.vm)` | `class XViewModel(nv.ViewModel)`, created in the widget's `__init__`. No `dispose()`: `self.while_active(start)` for a callback on a service, where `start` returns what removes it. A method subscribed to a `State` or a `Topic` is paused while the widget is not mounted |
| hop back to the UI thread before writing state (`runOnUiThread`, `DispatchQueue.main`, a hand-rolled queue) | assign `self.x.value` from the worker directly — cross-thread writes are marshalled |
| `CancellationToken` / `CancellationTokenSource` (.NET), `AbortController` (JS), `Job.cancel()` (Kotlin), `takeUntil(cancel$)` (Rx) | for work derived from a `State`'s value, `switch_map` supersedes the previous run for you and hands `fn` a `nv.CancelToken`. A `@nv.worker` or `@nv.server` function takes a `cancel: nv.CancelToken = nv.CancelToken()` parameter, set when the awaiting task is cancelled. Otherwise there is no cancellation API: one `threading.Event` per run, passed to the worker, checked with `cancel.is_set()` |
| `page.run_thread(fn)` (Flet), a Web Worker driven by hand (JS) | `@nv.worker` on a module-level `def` in a module the browser gets, called with `await fn(...)`: a thread on the desktop, the page's Web Worker in the browser, the same screen code on both |
| `ProcessPoolExecutor`, `multiprocessing.Process` / `Pool` for CPU-bound work; a `Semaphore` around thread work | `@nv.worker(process=True)` on the module-level `def` for a child process on the desktop, `parallel=N` for up to N calls at once (threads, or processes with `process=True`; N Web Workers in the browser), awaited with `await fn(...)`. `multiprocessing` itself dies in the browser |
| `fetch("/api/...")` from the UI to your own endpoint (JS), a Streamlit/Dash callback that is the server | `@nv.server` on a module-level `def`, called with `await fn(...)`: a thread on the desktop, an HTTP call in the browser, the same screen code on both. No route, no serializer: the types come from the annotations. `nv.server_only()` at the top of the module when it imports what Pyodide lacks or holds a key: then the browser gets a stub instead |
| `switchMap` / `flatMapLatest` (Rx), `collectLatest` (Kotlin), a `useEffect` that aborts the previous fetch | `source.switch_map(fn, initial=...)` — same name, same semantics. `fn` takes `(value, cancel)`, runs off the UI thread, and must **return** failure as a value rather than raising; there is no `.error` channel |
| `.map(fetch)` / `.map(search_api)` — an async call inside a `map` (Rx habit, where `map` is on a stream) | `switch_map(fn, initial=...)`. A `map`/`compute` function is **synchronous** and runs on the triggering thread — the UI thread for a `debounce` chain — so I/O in it freezes the window, and two in-flight calls have no ordering guarantee |
| `State<AsyncValue<T>>` / `Resource<T>` / `RemoteData` wrappers around loading + error (Flutter/Compose/Elm) | keep the value position plain and put failure in your own result type: `SearchOutcome(items=..., error=...)`. A wrapper type forces every downstream `map`/`filter`/`combine` and every binding to unwrap it |

Note: `State.subscribe()` **does** exist and is legitimate for side effects
(logging, calling a service). It is *only* an anti-pattern when used to manually
push a value into the UI — that is what binding is for.

```python
# Correct: derived + async, both bound straight into the UI
self.total   = self.a.combine(self.b).compute(lambda a, b: a + b)   # derived, synchronous
self.outcome = self.query.debounce(0.3).switch_map(self._search, initial=SearchOutcome())
# ... in build(): nv.Text(self.total), and bind self.outcome.map(lambda o: o.items) to a list
```

See [state.md](state.md) for the full API and the ViewModel pattern.

## Text & date input

| Tempted to write (foreign) | In Nuiitivet write |
| --- | --- |
| `TextEditingController()` + `controller:` (Flutter), a `ref` on an input (React) | bind a `State` as the field's value: `self.query = nv.State("")` then `nv.TextField(value=self.query)`. Edits are written back into it, and you set the text by assigning `self.query.value` — there is no controller object and no `.text` property to read |
| `onEditingComplete` (Flutter), a `FocusNode` listener, an `onBlur` handler (JS) to finish a value | `on_focus_change(focused, source)` on the field — the same signature as `nv.focusable()`. Branch on `focused`; it can arrive more than once as `True` when the input source changes, and once as `False` |
| `onChanged` on a text field (Flutter) or the `input` event (JS) expected to skip a write by code | `on_change` also fires when code assigns the bound `State`. Pass `on_user_edit=fn` to react to the user's edits alone |
| `UpdateSourceTrigger=LostFocus` (WPF), `TextField(value:format:)` (SwiftUI), `editingFinished` (Qt), `onEndEdit` (Unity), a draft `State` kept in step with the source by `subscribe` | `nv.TextField.deferred(source.map(str), on_commit=apply)`: shows `source`, never writes it, calls `on_commit` once on Enter or blur; Escape drops the edit |
| `onChangeEnd` (Flutter), `onValueChangeFinished` (Compose), `sliderReleased` (Qt), a `throttle` whose last delivery stands for the end of a drag | `on_change_end=fn` on any slider: once on release, once per arrow key. For a value something else owns, `nv.HorizontalSlider.deferred(source.map(float), on_commit=apply)`: shows `source`, never writes it, calls `on_commit` once on release |
| `onSubmitted` expected to fire when the field loses focus | it does not. `on_submit` is **Enter only**, every press including a repeat on an unchanged value. Blur-time work goes to `on_focus_change` |
| `TextField(maxLines: null)` (Flutter), `singleLine = false` (Compose), `TextArea` | `nv.TextField(value=obs, label="Notes", multiline=True)`; `min_lines` / `max_lines` size it. `Enter` submits through `on_submit`; `Shift+Enter` breaks the line |
| `DropdownButton` / `DropdownMenu` (Flutter), `ExposedDropdownMenuBox` (Compose), `QComboBox` (Qt), `ttk.Combobox` / `OptionMenu` (Tk) | `nv.DropdownField([nv.DropdownOption("Linear", Rule.LINEAR)], value=obs, label="Rule")`: the field shows the chosen option's label and takes no typing; a pick writes `obs` |

See [inputs.md](inputs.md) for input filters, typed values, search bars and
date pickers.

## Layout, sizing & spacing

Nuiitivet's signature difference: **size / alignment / spacing are parameters of
a widget, not widgets in their own right.** This kills Flutter's nesting hell.

| Tempted to write (foreign) | In Nuiitivet write |
| --- | --- |
| `Padding(padding: EdgeInsets.all(12), child: X)` | `X(..., padding=12)` |
| `SizedBox(width: 200, child: X)` | `X(..., width=200)` |
| `Container(alignment: center, child: X)` | `X(..., alignment="center")` |
| `EdgeInsets.symmetric(...)` / `EdgeInsets.only(...)` | `padding=...` (number or per-side tuple) |
| `Column(children: [SizedBox(height: 20), ...])` for gaps | `nv.Column([...], gap=20)` |
| `cross_alignment="stretch"` / `align-items: stretch` (CSS) | alignment is positioning only: use `start`/`center`/`end`; to fill, size the child (`width="wt"`) |
| `main_alignment="flex-start"` / `"flex-end"` (CSS) | `"start"` / `"end"` |
| `alignment="baseline"` / `"fill"` (CSS) | not supported — position with `start`/`center`/`end`, size with `width`/`height` |
| `.map((e) => Widget(e)).toList()` for dynamic lists | `nv.Column.builder(items, lambda item, i: ...)` |
| `ListView.builder(itemBuilder: ...)` | `nv.Column.builder(...)` / `Row.builder` / `Flow.builder` |
| `Positioned(left: x, top: y, child: X)` (Flutter) / `left=x, top=y` on a Stack child (Flet) | `nv.StackItem(X, offset=(x, y))`, or `offset=obs` for a position that changes; a corner: `nv.StackItem(X, target_anchor="bottom-right")` |
| `nv.Stack.builder(sel.map(lambda v: [v] if v is not None else []), ...)`: a list of zero or one item | `nv.Slot(sel, lambda v: Panel(v) if v is not None else None)` |
| `AnimatedSwitcher(child: ...)` (Flutter) / `AnimatedContent` / `Crossfade` (Compose) | `nv.Slot(obs, builder, transition=nv.FadeIn())`; pages that keep their state: `nv.Deck(index=obs, children=[...], transition=nv.FadeIn())` |
| `ExpansionTile(title: ..., children: [...])` (Flutter) | `nv.ExpandableListItem("More", [nv.ListItem("Bell")], expanded=obs)` inside `nv.ListGroup([...])` |
| `ListTile(leading: ..., title: ..., subtitle: ..., trailing: ...)` (Flutter) | `nv.ListItem("Wi-Fi", supporting_text="Home", leading_icon="wifi", trailing_icon="chevron_right", on_click=fn)` inside `nv.ListGroup([...])` |
| `ListTile(iconColor: ...)` / `ListTile(leading: Icon(..., color: ...))` (Flutter) for one row's icon colour | `nv.ListItem("Mask", leading_icon="warning", style=nv.ListItemStyle(leading_icon_color=nv.ColorRole.ERROR))`; no `icon_color=`, and no `nv.Icon` in `leading_icon` or `trailing_icon`. A colour that changes: `style=bad.map(lambda b: nv.ListItemStyle(leading_icon_color=nv.ColorRole.ERROR) if b else None)` |
| `ListTile(selected: ...)` (Flutter) / `ListItem(selected = ...)` (Compose) for the row a detail pane shows | no `selected` on `nv.ListItem`: the list holds it, `nv.ListGroup([nv.ListItem("Crop", value="crop")], selection=nv.SingleSelection(obs, control=None))` |
| `LayoutBuilder(builder: (ctx, constraints) => ...)` (Flutter) | `X.modifier(nv.on_size_changed(self._on_size))` on the widget being measured |
| `MediaQuery.of(context).size` (Flutter) | `nv.Geometry.proxy(self).size` in `__init__`, bound — the root provider tracks the window |
| `GeometryReader { geo in ... }` (SwiftUI) | `nv.on_size_changed` on the region; `nv.Geometry(Panel(), width="wt")` only if a *subtree* must read it |
| `BoxWithConstraints { maxWidth ... }` (Compose) | same — measure the filling widget with `nv.on_size_changed` |
| overriding `set_layout_rect` to publish a size | never needed: `nv.on_size_changed` reports it, `Geometry` publishes it to a subtree |

```python
# Correct
nv.Text("Hello", padding=12, width=200)              # not Padding(SizedBox(Text))
nv.Column([a, b, c], gap=20, padding=20)             # gap, not spacer widgets
nv.Column.builder(self.items, lambda item, i: nv.Text(item))   # reactive list from a State
```

See [layout.md](layout.md) for sizing, dynamic lists, grids, and adaptive layout
with `on_size_changed`.

## Decoration & behavior (modifiers)

| Tempted to write (foreign) | In Nuiitivet write |
| --- | --- |
| wrap `GestureDetector(onTap:, child: Button())` | `Button("OK").modifier(clickable(...))` |
| wrap `DecoratedBox(decoration:, child:)` | `X.modifier(background(...) \| corner_radius(...))` |
| `Tooltip(message:, child: X)` as a wrapper reflex | `X.modifier(tooltip(Tooltip("...")))` (tooltip is a modifier here) |
| `Semantics(label:, child: X)`, `contentDescription = "..."`, `aria-label` | `X.modifier(semantics(label="..."))`; a standard control with text needs none, an icon button or a bare checkbox does |
| `.modifier(a).modifier(b)` (re-wrapping) | compose in one call: `.modifier(a \| b \| c)` |
| Compose `Modifier.padding().background()` chain | `.modifier(...)` for decoration/behavior; padding is a widget **parameter** |

The set of modifiers is the **Modifier catalog** in `SKILL.md`. There is **no**
`radius` — the corner-rounding modifier is `corner_radius`.

```python
# Correct
nv.Button("OK").modifier(
    tooltip(nv.Tooltip("Submit")) | clickable(on_click) | background("#2196F3")
)
```

## Navigation & dialogs

Reach `Navigator` / `Overlay` through an instance resolved from a mounted widget:
`nv.Navigator.of(self)` / `nv.Overlay.of(self)`. Each returns the nearest enclosing
one, falling back to the app's; add `root=True` to force the app's. They are **not**
static `nv.Navigator.push(...)` calls, and there is no `.root()` accessor. In
`__init__`, where `of` raises, write `nv.Navigator.proxy(self)` /
`nv.Overlay.proxy(self)`.

| Tempted to write (foreign) | In Nuiitivet write |
| --- | --- |
| `Navigator.of(context).push(MaterialPageRoute(builder: ...))` | `nv.Navigator.of(self).push(CartScreen())`, or Intent-based routing |
| `Navigator.pop(context)` | `nv.Navigator.of(self).pop()` |
| `PopScope(canPop:, onPopInvokedWithResult:)` / `WillPopScope(onWillPop:)` (Flutter), `BackHandler(enabled) { }` (Compose), `OnBackPressedCallback` (Android) | `screen.modifier(nv.pop_guard(self.unchanged, on_pop_blocked=self._ask_to_discard))`: `can_pop` is a `bool` or `State[bool]` read at Escape and at `pop()`, never a callback returning a `bool`. `on_pop_blocked` opens the dialog; Discard leaves with `nv.Navigator.of(self).pop(force=True)` |
| `showDialog(context:, builder:)` returning a Future | `await nv.Overlay.of(self).dialog(nv.BasicDialog(...))` |
| a window-filling modal: `MaterialPageRoute(fullscreenDialog: true)` (Flutter), `DialogProperties(usePlatformDefaultWidth = false)` (Compose) | `nv.Overlay.of(self).dialog(content, backdrop=False, transition=...)` with `content` sized `width="wt", height="wt"`. From a ViewModel pass an intent: the dialog is awaited and stays open across a hot reload |
| close a dialog with a result | `handle.close(value)` on the handle `dialog()` returned, or `self.overlay_handle.close(value)` in an `nv.OverlayAware` dialog (not `Navigator.pop(value)`) |
| `ScaffoldMessenger.of(context).showSnackBar(...)` | `nv.Overlay.of(self).snackbar("Saved")` |
| a snackbar kept off a bar by the caller: Android's `setAnchorView(fab)`, or a `snackbar(..., anchor=...)` / `margin=` | `nv.Overlay.of(self).snackbar("Saved")` alone: it already sits above FABs and Material toolbars. Mark a bar of your own with `.modifier(nv.overlay_obstacle())`. Another place on purpose is `snackbar("Saved", position=nv.OverlayPosition.aligned("top-center", offset=(0, 24)))` |
| `showSearch(context:, delegate: SearchDelegate())` (Flutter) — a full-screen search route | There is **no full-screen search widget**. Put `nv.SearchBar(...)` in a screen you lay out yourself, and push that screen like any other; or use `nv.DockedSearchBar(..., content=...)` for a dropdown. The bar animates its own 24dp → 12dp inset either way |
| routing tables of string paths only | Intent-based `nv.Navigator.intents(initial=..., routes={Intent: lambda i: Screen()})` |

```python
# Correct
handle: nv.OverlayHandle[bool]
handle = nv.Overlay.of(self).dialog(
    nv.BasicDialog(title="Confirm", message="Sure?",
                   actions=[nv.Button("Yes", on_click=lambda: handle.close(True))]))
result = await handle          # OverlayResult; read result.value
nv.Navigator.of(self).push(CartScreen())
```

See [navigation.md](navigation.md) for Intent-based routing, nested navigation,
and the ViewModel-friendly navigator/overlay injection patterns.

## Desktop integration

| Tempted to write (foreign) | In Nuiitivet write |
| --- | --- |
| `app.main_window` (Toga), or the private `app._main_window` | `nv.Window.of(self)` inside the tree: the window the widget is in. Outside it, keep the window you pass in: `win = nv.Window(content=build_root)`, `app = nv.App(win)`, then `win.show()`. `nv.App` has no `main_window` |
| `plyer.notification.notify(...)` / `win10toast` / `notify2` / `desktop_notifier` (external OS-notification libs) | `nv.Desktop.notify("Import done", "1,000 rows written")` — built in, fire-and-forget (never blocks, never raises), safe from any thread. For feedback *inside* the window use `nv.Overlay.of(self).snackbar(...)` instead |
| `os.startfile(path)` / `subprocess.run(["open", path])` / `xdg-open` / `webbrowser.open(path.as_uri())` | `nv.Desktop.open(path)` — a file in its default app, a folder in the file manager, on every OS |
| `tkinter.filedialog.askopenfilename()` / `file_picker` (Flutter) / `NSOpenPanel` / a hand-rolled path `TextField` | `path = await nv.FileDialog.open_file(file_types=["txt"])` — coroutine, call from an `async` handler. Cancel is `None` (`open_files`: `[]`); also `save_file(default_name=...)` / `open_directory()`; `nv.FileDialogError` when the dialog cannot be shown (Linux without `zenity`/`kdialog`). Never import tkinter: its mainloop cannot coexist with the pyglet-owned event loop |
| `pystray.Icon(...).run()` / `run_detached()` / `infi.systray` (external tray-icon libs) | `nv.App(win, tray=nv.TrayIcon(icon=..., tooltip=..., menu=[nv.MenuEntry(...)]))` — built in; the menu reuses `MenuEntry` and `tray.installed` (`State[bool]`) reports whether the icon actually shows. Never import pystray directly: on macOS it fights the pyglet-owned loop, and `nv.TrayIcon` talks to each platform's tray itself. Close-to-tray is `close_action=tray.installed.map(...)` on the `Window`, plus `exit_policy=nv.ExitPolicy.EXPLICIT` |
| `Actions(actions: {SaveIntent: CallbackAction(...)})` (Flutter) / `.focusedSceneValue(...)` + `@FocusedValue` (SwiftUI) / `RoutedCommand` + `CommandBinding` (WPF) | `nv.MenuEntry("Save", intent=Save())` in the menu, `.modifier(nv.on_intent(Save, self._save, enabled=...))` on the screen; `scope=nv.ShortcutScope.FOCUS` when the focused pane decides |
| `QFontDatabase.addApplicationFont(...)` (Qt) / `pubspec.yaml` font assets (Flutter) / `tkinter.font.Font(...)` | `nv.Fonts.register("assets/fonts/NotoSansJP.ttf", family_name="NotoSansJP")` once at startup, before any widget renders; then `font_family="NotoSansJP"` wherever a `font_family` is accepted. App-wide default: `nv.Fonts.set_default_family("Hiragino Sans")` |
| `pyglet.options.dpi_scaling = ...` / `SetProcessDpiAwareness(...)` / `QT_SCALE_FACTOR` (overriding the OS display scaling) | `nv.App(win, ui_scale=1.0)` — device pixels per logical pixel in every window; `None` follows the OS. Change it while running with `nv.App.of(self).ui_scale.value = 1.25`. The runner owns pyglet's DPI options and resets them |

See [desktop.md](desktop.md) for windows, the menu bar, the tray and file drops.
