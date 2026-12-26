---
name: nuiitivet-app
description: Build, edit, and review Nuiitivet (Python UI framework) code with the correct idioms. Its surface resembles Flutter/SwiftUI/Compose/Rx, so agents leak foreign patterns; this skill front-loads Nuiitivet's own idioms and ships a linter to catch leaks. Use whenever writing or reviewing Nuiitivet UI code. For running, hot-reloading, and debugging a Nuiitivet app, see the nuiitivet-debug skill.
---

# Building Nuiitivet Apps

Nuiitivet is a Python UI framework. Its surface *resembles* other frameworks but
its idioms are its own. The single biggest failure mode is writing valid Python
that follows Flutter / React / Rx / Compose habits instead of Nuiitivet's. This
skill front-loads the correct idioms and provides a linter to catch leaks.

## The 7 core rules

1. **One import root.** `import nuiitivet.material as nv` — every symbol (layout,
   state, widgets, styles, modifiers) is reached through `nv`. Do not import
   widgets from scattered submodules or invent `from nuiitivet.widgets import ...`.

2. **UI components subclass `nv.ComposableWidget` and define `build(self)`.**
   There is no `StatelessWidget` / `StatefulWidget`, no `createState`, no
   `initState`, no `build(self, context)` signature. Create `State`s in
   plain `__init__`.

3. **State lives in `nv.State`, and the UI binds to it — never push.** Assign
   `obs.value = x` and bound widgets update automatically. There is **no**
   `setState`, `useState`, or manual re-render. Do not `subscribe()` just to
   shove a value into a widget — pass the `State` straight into the widget.

4. **Size, spacing, and alignment are widget *parameters*, not wrapper widgets.**
   Write `nv.Text("Hi", padding=12, width=200)`. Do **not** wrap in `Padding`,
   `SizedBox`, or `EdgeInsets` — that Flutter nesting does not exist. (`Container`
   *does* exist as a plain layout box, but reach for it only when you need a
   distinct single-child box, not merely to add padding or a size.)

5. **Decoration and behavior attach via `.modifier(...)`, composed with `|`.**
   `nv.Button("OK").modifier(tooltip(nv.Tooltip("Submit")) | background("#2196F3"))`. Do not
   wrap a widget to decorate it. (See the **Modifier catalog** for the set.)

6. **`App` takes its main `Window`; the root is a factory, not an instance.**
   The entry point is `nv.App(nv.Window(content=...))` — every window keyword
   (`title`, `width`, `menu`, ...) lives on `nv.Window`; `nv.App` takes only the
   window plus `theme=`, `exit_policy=`, `on_exit=`, and `tray=`. There is no
   `App(content=...)` form.
   Pass a zero-arg callable or a `Widget` subclass as `content` **without
   calling it** — `Window(content=build_root)` or `Window(content=Counter)`,
   never `Window(content=build_root())` (which silently disables live
   development); pass arguments through a closure
   (`Window(content=lambda: Home(cfg))`). Put per-tree state and side effects in
   the factory / widget `__init__`, not `main()` (which runs **once**, never on
   reload). An object that must outlive a reload is the exception: a
   connection, or an object slow to make. Make it in `main()` and hand it to
   the screen with `content=lambda: Home(device)`; every reload builds the
   screen again around the same object.
   *How to run* under hot reload lives in the **nuiitivet-debug** skill.

7. **The one-line mental model:** Logic → UI is declarative (`State`
   binding); UI → logic is imperative (event handlers).

## A complete minimal app

```python
import nuiitivet.material as nv

class Counter(nv.ComposableWidget):
    def __init__(self) -> None:
        super().__init__()
        self.count = nv.State(0)              # per-tree state: created here

    def build(self) -> nv.Widget:
        return nv.Column(
            padding=16,
            children=[
                nv.Text(self.count.map(lambda n: f"Count: {n}")),
                nv.Button("increment", on_click=self._inc),
            ],
        )

    def _inc(self) -> None:
        self.count.value += 1

def build_root() -> nv.Widget:                     # <- the factory (rule 6)
    return Counter()

def main() -> None:
    nv.App(nv.Window(content=build_root, title="Counter")).run()   # pass build_root, NOT build_root()

if __name__ == "__main__":
    main()
```

## Widget catalog — reach for the right one

All widgets hang off `nv`. This is the working set; every symbol is importable as
`nv.<Name>`. When intent maps to a widget below, use it rather than inventing one.

**Layout & structure**

| Need | Widget | Canonical construction |
| --- | --- | --- |
| Vertical / horizontal stack | `Column` / `Row` | `nv.Column([a, b], gap=8, padding=12)` |
| Single-child layout box (sizing, padding, alignment) | `Container` | `nv.Container(child, width=200, padding=16)` |
| Overlapping layers | `Stack` | `nv.Stack([base, floating])` |
| A Stack child at a point, or at a position a State holds (a card the pointer drags, a node on a canvas, a corner label) | `StackItem` | `nv.Stack([nv.StackItem(card, offset=pos_obs)], width="wt", height="wt")`; a corner: `nv.StackItem(label, target_anchor="bottom-right", offset=(-16, -16))` |
| Wrapping / flowing children | `Flow` / `UniformFlow` | `nv.UniformFlow.builder(items, fn, columns=3)` |
| Switch the visible child by index (tabs, bottom-nav content, wizard steps); every page stays mounted | `Deck` | `nv.Deck(index=obs, children=[PageA(), PageB()])`; animated: `transition=nv.FadeIn()` |
| Build the one child for a State's value, or none (the panel of the selected item, a message only while there is one) | `Slot` | `nv.Slot(obs, lambda v: Panel(v) if v is not None else None)`; animated: `transition=nv.FadeIn()` |
| Scroll a region | `VerticalScrollable` / `HorizontalScrollable` | `nv.VerticalScrollable(nv.Column([...]))` |
| Override one child's cross-axis position | `CrossAligned` | `nv.CrossAligned(child, "center")` |
| Rule / separator | `HorizontalDivider` / `VerticalDivider` | `nv.HorizontalDivider()` |
| Dynamic list from data | `Column.builder` (also `Row`/`Stack`/`Flow`/`UniformFlow`) | `nv.Column.builder(items_obs, lambda item, i: nv.Text(item))` |
| Long list in a scrollable, rows built as they come into view | `Column.lazy` (also `Row`/`UniformFlow`) | `nv.VerticalScrollable(nv.Column.lazy(items, lambda item, i: nv.Text(item)))` |

Background, border, shadow, and clipping are **modifiers** (see the Modifier
catalog below), not a job for `Container` — its box is layout-only.

**Content & media**

| Need | Widget | Canonical construction |
| --- | --- | --- |
| Text (static or bound) | `Text` | `nv.Text("Hi")` / `nv.Text(obs)` |
| Icon glyph | `Icon` | `nv.Icon("home")` / `nv.Icon(nv.Symbols.home)`; filled: `nv.Icon("star", fill=1.0)` |
| Picture: PNG/JPEG bytes, or decoded pixels at their own size (camera frame, Pillow image) | `Image` | `nv.Image(png_bytes)`; decoded pixels: `nv.Image(obs)`, and on any thread `obs.value = nv.Raster.rgba(rgba, w, h)` |
| Pixels drawn by the app, crisp at device size | `RasterSurface` | `nv.RasterSurface.draw(obs, lambda value, w_px, h_px: rgba_bytes)`; a drawing that takes longer than a frame: `nv.RasterSurface.draw_in_thread(obs, fn)`, where `fn` reads only its arguments |
| matplotlib chart, live, in the theme's colors, taking the mouse (`mpl_connect` works); pan/zoom buttons call `nv.MatplotlibController(fig).pan()` etc. | `MatplotlibFigure` | `nv.MatplotlibFigure.plot(fig, obs, lambda fig, value: line.set_ydata(value))` |
| Progress / loading | `CircularProgressIndicator` / `LinearProgressIndicator` / `LoadingIndicator` | `nv.LinearProgressIndicator(value=obs)` |
| Status badge | `SmallBadge` / `LargeBadge` | `nv.SmallBadge()` |

**Actions**

| Need | Widget | Canonical construction |
| --- | --- | --- |
| Text/filled/tonal/outlined button | `Button` | `nv.Button("Save", icon="save", on_click=fn, style=nv.ButtonStyle.filled())` |
| Icon-only button | `IconButton` / `IconToggleButton` | `nv.IconButton(icon="edit", on_click=fn)` |
| Floating action button | `Fab` / `ExtendedFab` / `FabMenu` | `nv.Fab(icon="add", on_click=fn)` |
| Group of action buttons | `StandardButtonGroup` of `GroupButton` | `nv.StandardButtonGroup([nv.GroupButton("-1", on_click=dec), nv.GroupButton("+1", on_click=inc)])` |
| Group of toggle / segmented buttons | `ToggleButton` / `ConnectedButtonGroup` of `GroupToggleButton` / `SplitButton` | `nv.ConnectedButtonGroup([nv.GroupToggleButton("Day", selected=obs), nv.GroupToggleButton("Week")])` |

**Input & selection**

| Need | Widget | Canonical construction |
| --- | --- | --- |
| Text input | `TextField` | `nv.TextField(value=obs, label="Name")` |
| Restricted text input | `TextField` + `input_filter` | `nv.TextField(value=obs, input_filter=nv.digits_only() \| nv.max_length(4))` |
| Multi-line text input | `TextField` + `multiline` | `nv.TextField(value=obs, label="Notes", multiline=True)` |
| Text input for a value something else owns | `TextField.deferred` | `nv.TextField.deferred(device.gain.map(str), on_commit=device.apply_gain)` |
| Search input | `SearchBar` | `nv.SearchBar(obs, placeholder="Search", width=440)` |
| Search + suggestions below | `DockedSearchBar` | `nv.DockedSearchBar(obs, suggestions=matches, on_select=pick)` |
| Boolean toggle | `Checkbox` / `Switch` | `nv.Switch(checked=obs)` |
| Single choice | `RadioButton`, one `State` shared as `group`, in a layout with the radio group role | `nv.Column([nv.RadioButton("a", group=obs), nv.RadioButton("b", group=obs)]).modifier(nv.semantics(role=nv.SemanticsRole.RADIO_GROUP))` |
| Single choice in a form of text fields, the options in a menu | `DropdownField` + `DropdownOption` | `nv.DropdownField([nv.DropdownOption("Linear", "linear"), nv.DropdownOption("Step", "step")], value=obs, label="Rule")` |
| Numeric / range slider | `HorizontalSlider` / `HorizontalRangeSlider` (+ vertical/centered variants) | `nv.HorizontalSlider(value=obs)` |
| Slider for a value something else owns | `HorizontalSlider.deferred` (+ vertical/centered variants) | `nv.HorizontalSlider.deferred(device.gain.map(float), on_commit=device.apply_gain)` |
| Chips | `AssistChip` / `FilterChip` / `InputChip` / `SuggestionChip` | `nv.FilterChip("Tag", selected=obs)` |
| Pick one row of a list, or several | `ListGroup` + `SingleSelection` / `MultiSelection` | `nv.ListGroup([nv.ListItem("Chime", value="chime")], selection=nv.SingleSelection(obs))` |
| Pick the row a detail pane shows, highlighted with no radio button | `ListGroup` + `SingleSelection(control=None)` | `nv.ListGroup([nv.ListItem("Crop", value="crop", leading_icon="crop")], selection=nv.SingleSelection(obs, control=None))` |
| Date selection | `DockedDatePicker` | `nv.DockedDatePicker(value=text_obs, label="Arrival")` |
| Non-default date pattern | `DateFormat` | `nv.DateFormat("dd.mm.yyyy")` |

**Surfaces & navigation**

| Need | Widget | Canonical construction |
| --- | --- | --- |
| Content surface | `Card` | `nv.Card(child, ...)` |
| Rows of settings, contacts or files | `ListGroup` of `ListItem` | `nv.ListGroup([nv.ListItem("Wi-Fi", supporting_text="Home", leading_icon="wifi", on_click=fn)])` |
| Row that opens to show more rows (accordion) | `ExpandableListItem` in a `ListGroup` | `nv.ListGroup([nv.ExpandableListItem("More", [nv.ListItem("Bell"), nv.ListItem("Harp")], expanded=obs)])` |
| Long list of such rows in a scrollable | `ListGroup.lazy` | `nv.VerticalScrollable(nv.ListGroup.lazy(items, lambda item, i: nv.ListItem(item.name)))` |
| Left-hand app navigation | `NavigationRail` | `nv.NavigationRail([nv.RailItem("home", "Home"), ...], index=sel_obs)` |
| Toolbar | `HorizontalFloatingToolbar` / `VerticalFloatingToolbar` | `nv.HorizontalFloatingToolbar([...], fab=nv.Fab("edit"))` |
| Screen-to-screen navigation | `Navigator` | `nv.Navigator.of(self).push(DetailScreen())` |

**Overlays** — shown over the window's content

| Need | Widget | Canonical construction |
| --- | --- | --- |
| Contextual menu | `Menu` / `MenuItem` / `SubMenuItem` | `nv.Menu([nv.MenuItem("Save", on_click=fn)])` |
| Sheets | `BottomSheet` / `SideSheet` / `StandardSideSheet` | `nv.Overlay.of(self).bottom_sheet(...)` |
| Dialog | `BasicDialog` via `Overlay` | `await nv.Overlay.of(self).dialog(nv.BasicDialog(...))` |
| Transient message | `Snackbar` via `Overlay` | `nv.Overlay.of(self).snackbar("Saved")` |
| Tooltip | `Tooltip` / `RichTooltip` (or the `tooltip` modifier) | `x.modifier(tooltip(Tooltip("...")))` |

**Desktop integration** — outside the widget tree

| Need | Widget | Canonical construction |
| --- | --- | --- |
| Secondary / modal window | `Window` | `nv.Window(content=lambda: Palette(state), title="Palette").open()` |
| Application menu bar | `MenuBar` / `MenuEntry` | `nv.Window(..., menu=nv.MenuBar([nv.MenuEntry("File", submenu=[...])]))` |
| Menu entry that acts on the open screen | `MenuEntry(intent=...)` + `on_intent` | `nv.MenuEntry("Save", intent=Save())`, handled by `editor.modifier(nv.on_intent(Save, self._save))` |
| Dock / taskbar icon, favicon | `App(icon=...)` | `nv.App(win, icon="assets/app.png")` |
| System tray icon / resident app | `TrayIcon` | `nv.App(win, tray=nv.TrayIcon(icon="tray.png", menu=[...]))` |
| Native open / save / folder dialog | `FileDialog` | `path = await nv.FileDialog.open_file(file_types=["txt", "md"])` |
| OS desktop notification | `Desktop.notify` | `nv.Desktop.notify("Import done", "1,000 rows written")` |
| Open a file / folder with the OS | `Desktop.open` | `nv.Desktop.open(export_dir)` |
| Bundled / custom font | `Fonts` | `nv.Fonts.register("assets/fonts/X.ttf", family_name="X")` |

A row names what to reach for. How an input or a desktop row behaves is in
[references/inputs.md](references/inputs.md) and
[references/desktop.md](references/desktop.md).

## Modifier catalog — decorate & attach behavior

Attach with `.modifier(...)`, composed with `|` in a single call (rule 5). Sizing
and spacing stay widget *parameters*, not modifiers.

**Decoration**

| Need | Modifier | Example |
| --- | --- | --- |
| Background fill | `background` | `background("#2196F3")` |
| Rounded corners | `corner_radius` | `corner_radius(12)` |
| Clip children to the shape | `clip` | `clip()` |
| Border / outline | `border` | `border("#888", 1)` |
| Drop shadow | `shadows` | `shadows(Shadow("#0003", blur_radius=16))` |
| MD3 elevation shadow | `shadows` | `shadows(elevation_shadows(2))` |
| Opacity | `opacity` | `opacity(0.5)` |
| Show / hide conditionally | `visible` | `visible(is_open)` |

**Interaction**

| Need | Modifier | Example |
| --- | --- | --- |
| Tap / click on any widget | `clickable` | `clickable(on_click)` |
| Focus + key handling | `focusable` | `focusable(on_key=handler)` |
| Hover handling | `hoverable` | `hoverable(on_hover)` |
| Mouse cursor shape while hovered | `cursor` | `cursor(MouseCursor.RESIZE_LEFT_RIGHT)`; `cursor(shape_state)` when the shape changes |
| Tooltip on hover, on a disabled widget too: apply it to the widget itself, never to a wrapper. Tab opens it only on a widget that takes focus itself, such as a button | `tooltip` | `tooltip(Tooltip("Submit"))` |
| Screen-reader label for a control with no words (an icon button, a bare checkbox) | `semantics` | `semantics(label="Close")` |
| Receive OS file drops | `drop_target` | `drop_target(on_drop)` |
| React to this widget's own measured size (adaptive placement, responsive reflow) | `on_size_changed` | `on_size_changed(self._on_size)` |
| Keep Escape and `Navigator.pop()` from leaving a screen or a dialog while it holds unsaved work | `pop_guard` | `pop_guard(self.unchanged, on_pop_blocked=self._ask_to_discard)`; leave with `nv.Navigator.of(self).pop(force=True)` |

**Pointer participation**
which widget catches a click when layers overlap (default is `auto`; each takes `bool` / `State[bool]`)

| Need | Modifier | Example |
| --- | --- | --- |
| Transparent overlay must not steal clicks; children still work | `defer_pointer` | `defer_pointer()` |
| Composite acts as one non-interactive slab (children absorbed) | `absorb_pointer` | `absorb_pointer(disabled)` |
| Scrim / blocker: catch everywhere, block what's behind | `block_pointer` | `block_pointer(is_modal)` |
| Whole subtree is click-through (passes to what's behind) | `passthrough_pointer` | `passthrough_pointer(hidden)` |

**Transform**

| Need | Modifier | Example |
| --- | --- | --- |
| Move by an offset | `translate` | `translate((4, 0))` |
| Rotate | `rotate` | `rotate(90)` |
| Scale | `scale` | `scale(1.2)` |

## Workflow

1. **Read the matching reference first** — if the task touches state, layout,
   navigation, text or date input, or the desktop shell, read the topical
   reference below before writing.
2. **Write the code** following the core rules and the reference idioms.
3. **Confirm exact signatures by introspection, not memory.** A catalog row's
   canonical construction names the callable you are about to call. Ask the
   installed package about that callable — `nv.Column(...)` is
   `nv.Column.__init__`, `nv.Column.builder(...)` is `nv.Column.builder`:

   ```
   python -c "import inspect, nuiitivet.material as nv; f = nv.Column.builder; print(inspect.signature(f)); print(inspect.getdoc(f))"
   ```

   To choose between the ways of constructing a widget, read the class itself:
   `inspect.getdoc(nv.Column)`.
4. **Run the linter as the final step** and resolve every finding. The bundled
   `scripts/check_idioms.py` sits next to this `SKILL.md`; invoke it by its path
   in *your* install:

   ```
   python .claude/skills/nuiitivet-app/scripts/check_idioms.py <files-or-dirs>
   ```

   It reports foreign-framework patterns (warnings only — it does not edit code)
   and points at the correct Nuiitivet idiom. Fix each one by hand.

To **run, hot-reload, and debug** the app, switch to the **nuiitivet-debug**
skill — it owns the edit → see → act → verify loop.

To **open the same app in a browser**: `python -m nuiitivet.web run app.py`.
`python -m nuiitivet.web build app.py -o dist` writes `dist/site` for any file
server, `@nv.worker` functions included, and `dist/server` for the `@nv.server` functions;
`python -m nuiitivet.web serve dist` serves both. Everything in the entry
script's directory goes to the browser, so the app lives in a directory of its
own. What the browser lacks is listed at the end of references/desktop.md.

## References — read the one matching the task

These files are **self-contained** — everything needed to write correct
day-to-day nuiitivet code is here, offline.

- **Any confusion about "how would another framework do this?"** →
  [references/translation.md](references/translation.md) — the core
  "tempted to write X → in Nuiitivet write Y" table. Read this first when unsure.
- **State, reactivity, derived/async values** →
  [references/state.md](references/state.md) — `State`, `combine`/`compute`,
  `map`/`debounce`/`filter`/`scan`, `switch_map` for async work, background threads and
  cancellation, `@nv.worker` / `@nv.server` for work that also runs in a browser,
  `Topic` for events, ViewModel pattern.
- **Layout, sizing, spacing, dynamic lists, modifiers** →
  [references/layout.md](references/layout.md).
- **Navigation, dialogs, snackbars, overlays** →
  [references/navigation.md](references/navigation.md) — Navigator, Intent-based
  routing, Overlay.
- **Text fields, search bars, date pickers** →
  [references/inputs.md](references/inputs.md) — binding the value, Enter versus
  blur, input filters, typed values.
- **Windows, the menu bar, the tray, file dialogs, notifications, fonts, and
  what of these a browser has** → [references/desktop.md](references/desktop.md).
