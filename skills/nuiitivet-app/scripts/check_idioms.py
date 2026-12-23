#!/usr/bin/env python3
"""check_idioms.py — warn about foreign-framework idioms in Nuiitivet code.

Nuiitivet borrows surface ideas from Flutter, React, Rx, and Compose, so leaked
idioms from those frameworks are almost always *valid Python* — a plain syntax
check won't catch them. This linter looks for high-confidence foreign signatures
that have no legitimate use in Nuiitivet, and points at the correct idiom.

It only WARNS. It never edits code. Fix each finding by hand using the pointer
and the skill's references/translation.md.

Deliberately NOT flagged (legitimate in Nuiitivet, would be noisy):
  - `.of(self)`           -> Navigator.of / Overlay.of are real APIs
  - `.subscribe(`         -> valid for side effects; only pushing into UI is bad
  - `Padding` / `SizedBox`-> flagged only via the Flutter constructor shapes below
  - `.cancel(`            -> too common; only the foreign cancellation type names hit

Usage:
  python check_idioms.py <file-or-dir> [<file-or-dir> ...]

Exit code: 0 if clean, 1 if any findings (so it can gate CI if desired).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

# Each rule: (compiled_regex, framework, why + the Nuiitivet fix)
RULES: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"\bStateless?Widget\b|\bStatefulWidget\b"), "Flutter",
     "Subclass nv.ComposableWidget and define build(self)."),
    (re.compile(r"\bcreateState\b|\binitState\b"), "Flutter",
     "No state lifecycle overrides; create States in __init__ and keep a provider "
     "there with nv.X.proxy(self), never nv.X.of(self). Put setup that needs the "
     "tree (async loading) in an on_mount() override."),
    (re.compile(r"\bonAppear\b|\bonDisappear\b|\bon_appear\b|\bon_disappear\b"), "SwiftUI",
     "No on_appear/on_disappear exists. SwiftUI's onAppear is tree insertion, which is "
     "on_mount()/on_unmount(). Nothing fires when a route merely gets covered: pause and "
     "resume from the caller side instead."),
    (re.compile(r"\bRouteAware\b|\bdidPushNext\b|\bdidPopNext\b"), "Flutter",
     "No route-visibility callbacks: a covered route stays mounted and nothing fires. "
     "Pause/resume from the code calling Navigator.of(self).push(...), or from the "
     "State behind a nv.Deck index."),
    (re.compile(r"\bLaunchedEffect\b|\bDisposableEffect\b|\brememberCoroutineScope\b"), "Jetpack Compose",
     "Run-once setup: override on_mount() (runs once per instance; a rebuild replaces the "
     "built subtree, not the host). From inside build(), use nv.on_mount(cb) plus a flag "
     "owned outside the rebuilt subtree."),
    (re.compile(r"\bdef\s+build\s*\(\s*self\s*,\s*context\b"), "Flutter",
     "build takes no context: `def build(self):`."),
    (re.compile(r"\bsetState\b"), "Flutter/React",
     "Assign to a State: `self.x.value = ...` — the UI rebinds itself."),
    (re.compile(r"\.run_thread\s*\(|\.run_task\s*\("), "Flet",
     "Work the browser cannot run on a thread goes in a @nv.worker function, or in a @nv.server "
     "function when it needs a server, awaited from the handler: `await fn(...)` on both targets."),
    (re.compile(r"\bProcessPoolExecutor\b|\bmultiprocessing\.(?:Process|Pool)\b"), "stdlib",
     "A process pool dies in the browser. Mark the function @nv.worker(process=True) on a module-level "
     "def, with parallel=N for up to N calls at once, and await it: `await fn(...)` on both targets."),
    (re.compile(r"\buseState\b|\buseEffect\b|\buseMemo\b|\buseRef\b|\buseCallback\b"), "React",
     "Use nv.State for state; derive with combine().compute() / map()."),
    (re.compile(r"\buseSelector\b|\buseDispatch\b|\bConsumerWidget\b|\bref\.watch\b"), "Redux/Riverpod",
     "Bind a State directly into the widget; no store/provider hooks."),
    (re.compile(r"\bEdgeInsets\b"), "Flutter",
     "Spacing is a parameter: `padding=12` on the widget."),
    (re.compile(r"\bSizedBox\s*\("), "Flutter",
     "Size is a parameter: `width=`, `height=` on the widget (or gap= for spacing)."),
    (re.compile(r"\bPadding\s*\(\s*padding\b"), "Flutter",
     "Padding is a parameter: `padding=` on the widget, not a wrapper."),
    (re.compile(r"\b(?:alignment|main_alignment|cross_alignment)\s*=\s*"
                r"[\"'](?:stretch|flex-start|flex-end|baseline|fill)[\"']"), "CSS flexbox",
     "alignment is positioning-only. For stretch/fill set the child's size "
     "(width=\"wt\"); use start/center/end, not flex-start/flex-end."),
    (re.compile(r"(?:width|height|length|size)\s*=\s*[\"'][0-9.]+%[\"']"), "CSS/removed spelling",
     "Percentage sizing does not exist: a size is fixed (a number), \"auto\", or a "
     "weight (\"wt\" / \"wt2\") that shares the leftover space. \"100%\" was never a "
     "fraction of the parent - write \"wt\"."),
    (re.compile(r"\b(?:Navigator|Overlay)\.root\s*\(\s*\)|\b(?:Navigator|Overlay)\.set_root\b"), "removed API",
     "Navigator.root() / Overlay.root() are gone: a process-global root cannot "
     "say which App it belongs to. Resolve from a mounted widget instead - "
     "nv.Navigator.of(self) / nv.Overlay.of(self) return the nearest enclosing one and "
     "fall back to the App's; add root=True to force the App's."),
    (re.compile(r"\bSizing\.flex\s*\("), "removed API",
     "Sizing.flex is gone. Write the string form: width=\"wt\" (or \"wt2\" for an "
     "uneven share); nv.Sizing.weight(n) exists but is not the idiom."),
    (re.compile(r"\bTextField\.multiline\s*\("), "removed API",
     "TextField.multiline is gone. Write nv.TextField(value=obs, multiline=True), "
     "with min_lines / max_lines beside it."),
    (re.compile(r"\bLayoutBuilder\s*\(|\bMediaQuery\b"), "Flutter",
     "Measure the widget itself: X.modifier(nv.on_size_changed(cb)) reports its "
     "nv.Size after layout. Use nv.Geometry(child, width=\"wt\") + "
     "nv.Geometry.proxy(self).size in __init__ only when a *subtree* must read an "
     "ancestor's box."),
    (re.compile(r"\bGeometryReader\b|\bBoxWithConstraints\b"), "SwiftUI/Compose",
     "Attach nv.on_size_changed(cb) to the filling widget you want measured; wrap "
     "in nv.Geometry only when descendants must read that box."),
    (re.compile(r"\bdef\s+set_layout_rect\b"), "layout-hook workaround",
     "Do not override layout to publish a size: nv.on_size_changed(cb) reports a "
     "widget's own measured size, and nv.Geometry publishes one to a subtree."),
    (re.compile(r"\bPositioned\s*\("), "Flutter",
     "Wrap the Stack child: nv.StackItem(child, offset=(x, y)), or offset=obs for a position "
     "that changes; a corner: target_anchor=\"bottom-right\"."),
    (re.compile(r"\bleft\s*=\s*-?\d[\d.]*\s*,\s*top\s*=\s*-?\d"), "Flet",
     "A Stack child takes no left/top: nv.StackItem(child, offset=(x, y)), or offset=obs for a "
     "position that changes."),
    (re.compile(r"\bListTile\s*\("), "Flutter",
     "nv.ListItem(label, supporting_text=..., leading_icon=..., on_click=fn) inside "
     "nv.ListGroup([...]); no ListTile. A selected row: the list holds it, "
     "selection=nv.SingleSelection(obs, control=None) on the nv.ListGroup. One row's icon colour: "
     "style=nv.ListItemStyle(leading_icon_color=...) on that nv.ListItem."),
    (re.compile(r"\bListItem\s*\([^()]*\b(?:(?:leading_|trailing_)?icon_?[cC]olou?r\s*="
                r"|(?:leading|trailing)_icon\s*=\s*(?:nv\.)?Icon\s*\()"),
     "Flutter",
     "nv.ListItem takes no icon colour and no nv.Icon: leading_icon=\"warning\", "
     "style=nv.ListItemStyle(leading_icon_color=nv.ColorRole.ERROR); a colour that changes: "
     "style=obs.map(lambda bad: nv.ListItemStyle(leading_icon_color=...) if bad else None)."),
    (re.compile(r"\bListItem\s*\([^)]*\bselected\s*="), "Compose",
     "nv.ListItem takes no selected: the list holds the selection. "
     "nv.ListGroup([nv.ListItem(label, value=v)], selection=nv.SingleSelection(obs, control=None)) "
     "highlights the chosen row with no radio button."),
    (re.compile(r"\bExpansionTile\s*\("), "Flutter",
     "nv.ExpandableListItem(label, [nv.ListItem(...)], expanded=obs) inside "
     "nv.ListGroup([...]); no ExpansionTile."),
    (re.compile(r"\bPopScope\b|\bonWillPop\b|\bBackHandler\s*\(|\bOnBackPressedCallback\b|\bwill_pop\s*\("),
     "Flutter/Compose/removed API",
     "Guard the screen with screen.modifier(nv.pop_guard(can_pop, on_pop_blocked=ask)): can_pop is a "
     "bool or State[bool], not a callback; on_pop_blocked opens the dialog, and Discard leaves with "
     "nv.Navigator.of(self).pop(force=True). will_pop is gone."),
    (re.compile(r"\bMaterialPageRoute\b"), "Flutter",
     "nv.Navigator.of(self).push(Screen()) or Intent-based routing; no MaterialPageRoute."),
    (re.compile(r"\bfull_?screen_?[dD]ialog\s*[:=]|\buse_?[pP]latform_?[dD]efault_?[wW]idth\s*="), "Flutter/Compose",
     "A window-filling modal is a dialog: nv.Overlay.of(self).dialog(content, backdrop=False, "
     "transition=...) with content sized width=\"wt\", height=\"wt\". From a ViewModel pass an "
     "intent: the dialog is awaited and stays open across a hot reload."),
    (re.compile(r"\bshowDialog\s*\("), "Flutter",
     "handle = nv.Overlay.of(self).dialog(nv.BasicDialog(...)); close with handle.close(v); result = await handle."),
    (re.compile(r"\bScaffoldMessenger\b"), "Flutter",
     "nv.Overlay.of(self).snackbar(\"...\")."),
    (re.compile(r"\bsetAnchorView\s*\(|\.snackbar\([^)]*\b(?:anchor\w*|margin)\s*="),
     "Android/Flutter",
     "snackbar() needs no anchor: it already sits above FABs and Material toolbars. Mark a bar "
     "of your own with .modifier(nv.overlay_obstacle()). Another place on purpose is "
     "snackbar(..., position=nv.OverlayPosition.aligned(\"top-center\", offset=(0, 24)))."),
    (re.compile(r"\b(?:from|import)\s+(?:plyer|win10toast|win11toast|notify2|desktop_notifier|pync)\b"),
     "external notification libs",
     "OS notifications are built in: nv.Desktop.notify(title, body) — fire-and-forget, "
     "never raises, safe from any thread. In-window feedback is "
     "nv.Overlay.of(self).snackbar(...)."),
    (re.compile(r"\bos\.startfile\s*\(|[\"']xdg-open[\"']|"
                r"\b(?:run|Popen|call|check_call|check_output)\(\s*[\[(]\s*[\"']open[\"']|"
                r"\bwebbrowser\.open\(.*\.as_uri\(\)"),
     "hand-rolled OS open",
     "Opening a path with the OS is built in: nv.Desktop.open(path) — a file in its "
     "default app, a folder in the file manager, on every OS; FileNotFoundError for a "
     "missing path."),
    (re.compile(r"\bfiledialog\b|\bask(?:openfilename|openfilenames|saveasfilename|directory)\s*\(|"
                r"\bQFileDialog\b|\bNS(?:Open|Save)Panel\b"),
     "foreign file-dialog toolkits",
     "Native dialogs are built in: path = await nv.FileDialog.open_file(file_types=[...]) "
     "— coroutine, call from an async handler. Cancel is None (open_files: []); also "
     "save_file / open_directory. nv.FileDialogError when the dialog cannot be shown."),
    (re.compile(r"\b(?:from|import)\s+(?:pystray|infi\.systray)\b|\bpystray\.Icon\b"),
     "external tray-icon libs",
     "The system tray is built in: nv.App(win, tray=nv.TrayIcon(icon=..., tooltip=..., "
     "menu=[nv.MenuEntry(...)])) — the menu reuses MenuEntry, and tray.installed "
     "(State[bool]) reports whether the icon actually shows. Resident app: "
     "exit_policy=nv.ExitPolicy.EXPLICIT + Window(close_action=tray.installed.map(...)) "
     "+ win.hide()/show(). Never import pystray directly."),
    (re.compile(r"\bCallbackAction\b|\bActions\s*\(\s*actions\b|\bfocusedSceneValue\b|\bFocusedValue\b|"
                r"\bRoutedCommand\b|\bCommandBinding\b"),
     "Flutter / SwiftUI / WPF command routing",
     "A menu entry names an intent, nv.MenuEntry(\"Save\", intent=Save()), and the screen "
     "handles it: .modifier(nv.on_intent(Save, self._save, enabled=...)); "
     "scope=nv.ShortcutScope.FOCUS when the focused pane decides."),
    (re.compile(r"\bpyglet\.options\.dpi_scaling\b|\bSetProcessDpiAwareness(?:Context)?\s*\(|\bQT_SCALE_FACTOR\b"),
     "overriding the OS display scaling",
     "The UI scale is built in: nv.App(win, ui_scale=1.0) draws one logical pixel per "
     "device pixel; None follows the OS. Change it while running with "
     "nv.App.of(self).ui_scale.value = 1.25. The runner owns pyglet's DPI options."),
    (re.compile(r"\bQFontDatabase\b|\baddApplicationFont\b|\btkinter\.font\b"),
     "foreign font loading",
     "Bundled fonts are built in: nv.Fonts.register(\"assets/fonts/X.ttf\", "
     "family_name=\"X\") once at startup, then font_family=\"X\" wherever a "
     "font_family is accepted. Default family: nv.Fonts.set_default_family(...)."),
    (re.compile(r"\bTextEditingController\b"), "Flutter",
     "No controller object: bind a State as the field's value, "
     "nv.TextField(value=obs). Set the text with obs.value = ..."),
    (re.compile(r"\bonEditingComplete\b"), "Flutter",
     "Finishing a value on blur is nv.TextField(on_focus_change=fn), called as "
     "(focused, source). on_submit is Enter only and never fires on blur."),
    (re.compile(r"\bonChanged\b"), "Flutter",
     "A text field's on_change also fires when code assigns the bound State; "
     "nv.TextField(on_user_edit=fn) reacts to the user's edits alone. A slider's "
     "on_change already reports the user only."),
    (re.compile(r"\bUpdateSourceTrigger\b|\beditingFinished\b|\bonEndEdit\b|\bIsItemDeactivatedAfterEdit\b"),
     "WPF/Qt/Unity/ImGui",
     "A field that hands its text over once the user is done is "
     "nv.TextField.deferred(source.map(str), on_commit=fn): Enter or blur commits, "
     "Escape drops the edit, and source is never written."),
    (re.compile(r"\bonChangeEnd\b|\bonValueChangeFinished\b|\bsliderReleased\b"),
     "Flutter/Compose/Qt",
     "A slider reports the end of a gesture with on_change_end=fn: once on release, "
     "once per arrow key. For a value something else owns, "
     "nv.HorizontalSlider.deferred(source.map(float), on_commit=fn) never writes source "
     "and calls on_commit once on release."),
    (re.compile(r"\bDropdownButton(?:FormField)?\b|\bDropdownMenu\s*\(|\bExposedDropdownMenuBox\b|"
                r"\bQComboBox\b|\bttk\.Combobox\b|\bOptionMenu\s*\("),
     "Flutter/Compose/Qt/Tk",
     "A field that picks one value from a menu is "
     "nv.DropdownField([nv.DropdownOption(label, value), ...], value=obs, label=...): "
     "it takes no typing, and a pick writes obs."),
    (re.compile(r"\bTextArea\s*\(|\bmaxLines\s*[:=]|\bsingleLine\s*="),
     "Flutter/Compose/HTML",
     "The text area is nv.TextField(value=obs, label=..., multiline=True), sized by "
     "min_lines / max_lines. Enter submits; Shift+Enter breaks the line."),
    (re.compile(r"\bshowSearch\s*\(|\bSearchDelegate\b|\bSearchAnchor\b"), "Flutter",
     "No full-screen search widget: put nv.SearchBar(obs, placeholder=...) in a screen "
     "you lay out yourself, or use nv.DockedSearchBar(obs, content=widget) for a "
     "dropdown. width names the box; the bar is inset inside it."),
    (re.compile(r"\bpushReplacement\b|\bpushNamed\b|\bpopUntil\b"), "Flutter",
     "No push_replacement / pop_until in Nuiitivet: push a widget or Intent with "
     "Navigator.of(self).push(...); go back with Navigator.of(self).pop()."),
    (re.compile(r"\brunApp\s*\(|\bMaterialApp\s*\("), "Flutter",
     "nv.App(nv.Window(content=build_root)).run() — pass a factory for hot reload."),
    (re.compile(r"\bBuildContext\b"), "Flutter",
     "No BuildContext type; context is passed where needed without annotation."),
    (re.compile(r"@Composable\b"), "Jetpack Compose",
     "Define a ComposableWidget subclass with build(self)."),
    (re.compile(r"\bcomputed\s*\(|\bobservable\s*\(\s*\)|\bmakeAutoObservable\b"), "MobX/Vue",
     "Derived state: a.combine(b).compute(lambda a, b: ...)."),
    (re.compile(r"\bCancellationTokenSource\b|\bCancellationToken\b|\bAbortController\b"), ".NET/JS",
     "No cancellation primitive of that shape. If the work is a function of a State's "
     "value, use source.switch_map(fn, initial=...) — it supersedes the previous run and hands "
     "fn an nv.CancelToken. Otherwise create a threading.Event per run, pass it to the worker, "
     "and check cancel.is_set() in its loop; a reused Event that gets clear()ed lets a "
     "superseded run resume."),
    # Foreign spellings of switch_map. The latest-wins operator exists under that
    # name, so the fix is a rename; the flattening operators below do not exist at
    # all, which is why they are named separately rather than pointed at it.
    (re.compile(r"\.(?:switchMap|flatMapLatest|switchLatest|collectLatest)\s*\("), "Rx/Kotlin",
     "Nuiitivet spells this switch_map(fn, initial=...) — fn takes (value, cancel) and initial "
     "is required and keyword-only."),
    (re.compile(r"\.(?:exhaustMap|concatMap|mergeMap|flatMap)\s*\("), "Rx",
     "Only the latest-wins variant exists: switch_map(fn, initial=...). There is no "
     "exhaust/concat/merge flattening — a derived State holds one value, not a queue of "
     "in-flight runs."),
    # switch_map's fn takes (value, cancel). A one-parameter lambda is the natural
    # thing to write coming from map(), and fails only once a run actually starts.
    (re.compile(r"\.switch_map\s*\(\s*lambda\s+[A-Za-z_]\w*\s*:"), "map habit",
     "switch_map's fn takes two arguments: (value, cancel). Write "
     "switch_map(lambda value, cancel: ..., initial=...) — the token is cooperative, so "
     "ignoring it is fine, but it is always passed."),
    # Three-state async wrapper types. Rejected deliberately: a wrapper in the
    # value position forces every downstream operator and binding to unwrap it.
    (re.compile(r"\bAsyncValue\b|\bRemoteData\b|\bAsyncSnapshot\b"), "Flutter/Elm",
     "No loading/error wrapper type around the value. switch_map returns a plain State; "
     "put failure in your own result type (SearchOutcome(items=..., error=...)) so one value "
     "carries both and downstream map/filter/combine need no unwrapping."),
    # Bare-statement subscribe on a debounce/throttle/filter chain. In Rx the stream
    # is owned by the source, so dropping the subscription handle is normal; here the
    # chain is owned by whoever holds it, so this silently never fires. Excludes
    # lines that assign the result, pass it to "bind(", or subscribe a method of
    # self (the widget or the ViewModel holds the chain).
    # The exclusion tests for an assignment *target* rather than for any "=" at
    # all: `filter` always carries `initial=`, so a bare "=" test would exempt
    # every filter chain — the one operator whose seed makes "=" unavoidable.
    # Both guards are anchored at "^" and swallow the indentation themselves: a
    # leading "^\s*" outside them would backtrack to a shorter run of spaces and
    # slip past a guard that had already matched.
    (re.compile(r"^(?![ \t]*[\w.\[\]'\"]+\s*=[^=])(?!.*\bbind\s*\()(?!.*\.subscribe\s*\(\s*self\.\w+\s*\)).*"
                r"\.(?:debounce|throttle|filter)\s*\([^()]*\)\s*\.\s*subscribe\s*\("), "Rx habit",
     "Hold what you derive: debounce/throttle/filter returns a new State that is "
     "collected unless something holds it, so this never fires. Name it (self.results = ...), "
     "subscribe a method (.subscribe(self._on_query): the widget or ViewModel holds the chain), "
     "or keep a lambda's Disposable: self.bind(source.debounce(0.3).subscribe(cb))."),
    # Matched on the read-modify-write of the *same* State inside the callback:
    # a legitimate subscriber writes a value, never the previous value of the one
    # it writes.
    (re.compile(r"\.subscribe\s*\(\s*lambda\b[^:]*:\s*[\w.]+\.set\s*\(\s*[\w.]+\.value\s*[-+*/]"), "Rx habit",
     "Accumulation is an operator: source.scan(lambda acc, value: ..., initial=...) -- the "
     "accumulator is the returned State's value, so there is no second State to seed "
     "and no Disposable to hold. initial is required and keyword-only."),
    # An event carried by a State. A compare that never matches turns off the
    # equality check and leaves the worker-side coalescing in place.
    (re.compile(r"\bcompare\s*=\s*lambda\s+\w+\s*,\s*\w+\s*:\s*False\b"), "event as State",
     "An event is an nv.Topic, not a State that always notifies: saved = nv.Topic[str](), "
     "self.saved.publish(title), store.saved.subscribe(self._on_saved). Every publish is "
     "delivered, from a worker thread too."),
    (re.compile(r"\bcompare\s*=\s*lambda\s+(\w+)\s*,\s*(\w+)\s*:\s*\1\s+is\s+\2\s*[,)]"), "identity by hand",
     "Identity comparison ships: compare=nv.same_object, on nv.State(...) and on map, "
     "State.compute and combine(...).compute alike."),
    (re.compile(r"\bChangeNotifier\b|\bonCleared\b|\bviewModelScope\b"), "Flutter/Android",
     "A ViewModel subclasses nv.ViewModel and is created in the widget's __init__. It has no "
     "dispose(): self.while_active(start) holds a callback on a service, where start returns "
     "what removes it, and an async start runs as a task cancelled at the stop."),
    # A ViewModel with no base class is never stopped: nothing ties it to its widget.
    (re.compile(r"^\s*class\s+\w*ViewModel\s*(?:\(\s*\))?\s*:"), "plain ViewModel",
     "Subclass nv.ViewModel: class XViewModel(nv.ViewModel). Created in the widget's __init__, "
     "it is active while the widget is mounted and releases what it listens to when the "
     "widget leaves."),
    (re.compile(r"\.bind\s*\(\s*self\.(?:\w*_)?(?:vm|view_model)\s*\)"), "ViewModel disposed by hand",
     "A nv.ViewModel is not bound and has no dispose(). Create it in the widget's __init__; "
     "self.while_active(start) in the ViewModel holds what it must release."),
    (re.compile(r"\bPublishSubject\b|\bEventEmitter\b|\bpyqtSignal\b"), "Rx/JS/Qt",
     "Events go through nv.Topic: saved = nv.Topic[str](), publish(value) to send, "
     "subscribe(self._on_saved) to receive. A method subscriber is held weakly and called "
     "while its widget is mounted, so a widget or a ViewModel disposes nothing."),
    # LINQ / Rx operator aliases. Neither exists: aliases for the same operation
    # were rejected outright, and `where` in particular now has a real counterpart
    # whose required seed is the whole point.
    (re.compile(r"\.(?:where|select)\s*\(\s*lambda\b"), "Rx/LINQ",
     "No where/select aliases. Filtering is .filter(pred, initial=...) — initial is required "
     "and keyword-only, because a filtered State has no value until something passes. "
     "Projection is .map(fn)."),
    (re.compile(r"\bIndexedStack\b|\bBottomNavigationBar\b"), "Flutter",
     "No IndexedStack / BottomNavigationBar: switch children with nv.Deck(index=obs, "
     "children=[...]); left-hand nav is nv.NavigationRail."),
    (re.compile(r"\bAnimatedSwitcher\b|\bAnimatedContent\b|\bCrossfade\s*\("), "Flutter/Compose",
     "The child built for a value, animated as it changes: nv.Slot(obs, lambda v: Panel(v) if v is not None "
     "else None, transition=nv.FadeIn()). Pages that keep their state: nv.Deck(index=obs, children=[...], "
     "transition=nv.FadeIn())."),
    (re.compile(r"(?:\bapp|\))\._?main_window\b"), "Toga",
     "No app.main_window: inside the tree, nv.Window.of(self) is the window the widget "
     "is in; outside it, keep the window you pass in: win = nv.Window(content=build_root), "
     "app = nv.App(win), then win.show()."),
    (re.compile(r"lambda\s+(\w+)\s*:\s*\[\s*\1\s*\]\s+if\b[^\n]*\belse\s+\[\s*\]"), "Nuiitivet",
     "A list of zero or one item fed to X.builder: build the one child with nv.Slot(obs, "
     "lambda v: Panel(v) if v is not None else None)."),
]


# The same dead chain as the RULES entry above, split across two lines:
#
#     debounced = self.raw_count.debounce(0.5)     # local, not stored on self
#     debounced.subscribe(cb)                      # Disposable discarded too
#
# Neither half is damning alone, so both are needed. The scoping to __init__ /
# on_mount is load-bearing: a local holds the chain for the rest of the call, so
# the shape is correct in a function that uses it before returning, and a bug
# only where the chain must outlive the call -- which a setup method guarantees.
_SETUP_DEF = re.compile(r"^([ \t]*)def\s+(?:__init__|on_mount)\s*\(")
_LOCAL_WRAPPER = re.compile(r"^[ \t]+([A-Za-z_]\w*)\s*=\s*[^=].*\.(?:debounce|throttle|filter)\s*\(")
_DISCARDED_SUBSCRIBE = r"^[ \t]*{name}\s*\.\s*subscribe\s*\("
# A method of self: the widget or the ViewModel holds the subscription, and the chain with it.
_METHOD_SUBSCRIBE = re.compile(r"\.subscribe\s*\(\s*self\.\w+\s*\)")

_DEAD_CHAIN_FIX = (
    "Hold what you derive: this local debounce/throttle/filter State is collected when the "
    "setup method returns, and the discarded Disposable does not hold it either, so it "
    "never fires. Subscribe a method (debounced.subscribe(self._on_value): the widget or "
    "ViewModel holds the chain), or store one of them: self._sub = "
    "source.debounce(0.5).subscribe(cb)."
)


def _indent_of(line: str) -> int:
    return len(line) - len(line.lstrip())


# A call after ``content=`` passes the *returned instance* as the window root;
# lambda / functools.partial are factories, so they pass.
_INSTANCE_ROOT = re.compile(
    r"\bWindow\(\s*content\s*=\s*(?!lambda\b|(?:functools\.)?partial\b)"
    r"[A-Za-z_][\w.]*\s*\("
)
_RENDER_TO_PNG = re.compile(r"\.render_to_png\s*\(")
_INSTANCE_ROOT_FIX = (
    "A widget instance as Window content makes hot reload inert: every rebuild "
    "returns the same object, so edits never reach that window. Pass a factory: "
    "Window(content=CounterApp) or Window(content=lambda: CounterApp(cfg))."
)


def find_instance_roots(text: str) -> list[tuple[int, str]]:
    """``(lineno, source)`` for ``Window(content=<call>())`` instance roots.

    A window handed straight to ``render_to_png`` (within the next few lines)
    never hot reloads, so an instance root there is fine and is skipped.
    """
    lines = [strip_comment(raw) for raw in text.splitlines()]
    findings = []
    for index, line in enumerate(lines):
        if not _INSTANCE_ROOT.search(line):
            continue
        if any(_RENDER_TO_PNG.search(follow) for follow in lines[index:index + 4]):
            continue
        findings.append((index + 1, text.splitlines()[index].strip()))
    return findings


def find_dead_chains(text: str) -> list[tuple[int, str]]:
    """``(lineno, source)`` for setup-local wrapper chains whose Disposable is dropped."""
    lines = [strip_comment(raw) for raw in text.splitlines()]
    findings = []
    body_indent: int | None = None

    for index, line in enumerate(lines):
        setup = _SETUP_DEF.match(line)
        if setup:
            body_indent = len(setup.group(1))
            continue
        if body_indent is None or not line.strip():
            continue
        if _indent_of(line) <= body_indent:
            body_indent = None  # dedented out of the setup method
            continue

        candidate = _LOCAL_WRAPPER.match(line)
        if not candidate:
            continue
        subscribe = re.compile(_DISCARDED_SUBSCRIBE.format(name=re.escape(candidate.group(1))))
        for follow_index in range(index + 1, len(lines)):
            follow = lines[follow_index]
            if follow.strip() and _indent_of(follow) <= body_indent:
                break  # left the setup method without ever holding it
            held = _METHOD_SUBSCRIBE.search(follow) is not None
            if subscribe.match(follow) and "=" not in follow and "bind(" not in follow and not held:
                findings.append((follow_index + 1, text.splitlines()[follow_index].strip()))
                break
    return findings


# An `on_mount` override on a ComposableWidget that never calls `super()`.
#
# The base implementation is what runs `build()`, so skipping it mounts a widget
# with no children: a blank screen, no exception, nothing in the log. The
# references send authors into that override for run-once setup. Scoped to
# ComposableWidget subclasses
# because `Widget.on_mount` is a no-op: omitting `super()` there costs nothing.
_COMPOSABLE_CLASS = re.compile(r"^([ \t]*)class\s+\w+\s*\([^)]*\bComposableWidget\b")
_ON_MOUNT_DEF = re.compile(r"^([ \t]*)def\s+on_mount\s*\(")
_SUPER_ON_MOUNT = re.compile(r"\bsuper\s*\(\s*\)\s*\.\s*on_mount\s*\(")

_MISSING_SUPER_FIX = (
    "Call super().on_mount() in the override. The base implementation is what runs build(), "
    "so without it the widget mounts with no children -- a blank screen. A debug build raises "
    "on it at mount time; under python -O it stays silent. "
    "Place it before your setup, or after it if build() reads what the setup produces."
)


# `self.bind(...subscribe(self.method))` in `__init__`. The widget holds a
# subscription of its own method; bind() ends it at the first unmount, and
# __init__ never runs again to make it. In on_mount the same line is harmless:
# the next mount makes it again.
_INIT_DEF = re.compile(r"^([ \t]*)def\s+__init__\s*\(")
_BOUND_METHOD_SUBSCRIBE = re.compile(r"\bself\.bind\s*\(.*\.subscribe\s*\(\s*self\.\w+\s*\)")

_BOUND_METHOD_FIX = (
    "A method of the widget needs no bind(): the widget holds it and calls it while mounted. "
    "Drop the bind(): self.items.subscribe(self._on_items). A bind() in __init__ ends it at "
    "the first unmount, and a re-mounted widget stops following."
)


def find_bound_methods_in_init(text: str) -> list[tuple[int, str]]:
    """``(lineno, source)`` for ``self.bind(...subscribe(self.method))`` inside ``__init__``."""
    lines = [strip_comment(raw) for raw in text.splitlines()]
    findings = []
    body_indent: int | None = None
    for index, line in enumerate(lines):
        init = _INIT_DEF.match(line)
        if init:
            body_indent = len(init.group(1))
            continue
        if body_indent is None or not line.strip():
            continue
        if _indent_of(line) <= body_indent:
            body_indent = None
            continue
        if _BOUND_METHOD_SUBSCRIBE.search(line):
            findings.append((index + 1, text.splitlines()[index].strip()))
    return findings


def find_missing_super_on_mount(text: str) -> list[tuple[int, str]]:
    """``(lineno, source)`` for ComposableWidget ``on_mount`` overrides missing ``super()``."""
    raw_lines = text.splitlines()
    lines = [strip_comment(raw) for raw in raw_lines]
    findings = []
    class_indent: int | None = None

    for index, line in enumerate(lines):
        klass = _COMPOSABLE_CLASS.match(line)
        if klass:
            class_indent = len(klass.group(1))
            continue
        if class_indent is None or not line.strip():
            continue
        if _indent_of(line) <= class_indent:
            class_indent = None  # dedented out of the class body
            continue

        method = _ON_MOUNT_DEF.match(line)
        if not method:
            continue
        body_indent = len(method.group(1))
        for follow in lines[index + 1:]:
            if follow.strip() and _indent_of(follow) <= body_indent:
                break  # end of the override, no super() seen
            if _SUPER_ON_MOUNT.search(follow):
                break
        else:
            findings.append((index + 1, raw_lines[index].strip()))
            continue
        if not _SUPER_ON_MOUNT.search(follow):
            findings.append((index + 1, raw_lines[index].strip()))
    return findings


# Cleanup at exit written around `app.run()`. Under `python -m nuiitivet.dev run`
# run() hands the app over and returns at once, so the `finally:` runs at startup
# while the window stays open. `atexit` waits for every non-daemon thread first.
_TRY = re.compile(r"^([ \t]*)try\s*:")
_FINALLY = re.compile(r"^([ \t]*)finally\s*:")
_APP_RUN = re.compile(r"(?<!asyncio)(?<!subprocess)\.run\s*\(")
_ATEXIT = re.compile(r"\batexit\.register\b")

_CLEANUP_AT_EXIT_FIX = (
    "Release at exit in nv.App(win, on_exit=release): it runs once when the app's loop ends, "
    "under python -m nuiitivet.dev run too, where run() returns at once and code after it runs "
    "at startup. atexit runs only after every non-daemon thread has ended."
)


def find_cleanup_at_exit(text: str) -> list[tuple[int, str]]:
    """``(lineno, source)`` for a ``finally:`` after ``app.run()``, and for ``atexit.register``."""
    raw_lines = text.splitlines()
    lines = [strip_comment(raw) for raw in raw_lines]
    findings = []
    try_indent: int | None = None
    ran = False
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        if _ATEXIT.search(line):
            findings.append((index + 1, raw_lines[index].strip()))
        if try_indent is not None and _indent_of(line) <= try_indent:
            closing = _FINALLY.match(line)
            if closing and len(closing.group(1)) == try_indent and ran:
                findings.append((index + 1, raw_lines[index].strip()))
            if not (closing or line.strip().startswith(("except", "else"))):
                try_indent = None
            ran = False if closing else ran
        opening = _TRY.match(line)
        if opening:
            try_indent = len(opening.group(1))
            ran = False
        elif try_indent is not None and _indent_of(line) > try_indent and _APP_RUN.search(line):
            ran = True
    return findings


def iter_py_files(targets: list[str]):
    for t in targets:
        p = Path(t)
        if p.is_dir():
            yield from p.rglob("*.py")
        elif p.suffix == ".py":
            yield p


def strip_comment(line: str) -> str:
    """Crudely drop trailing line comments to cut false positives.

    Not string-aware; acceptable because our tokens rarely appear in strings and
    this only reduces noise, never suppresses a real code hit outside comments.
    """
    in_s = None
    for i, ch in enumerate(line):
        if in_s:
            if ch == in_s:
                in_s = None
        elif ch in "\"'":
            in_s = ch
        elif ch == "#":
            return line[:i]
    return line


def main(argv: list[str]) -> int:
    # Scanned lines (and this file's pointers) may contain non-ASCII; force UTF-8
    # so output never dies on a Windows cp932 / other narrow console.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(encoding="utf-8", errors="replace")

    targets = argv[1:]
    if not targets:
        print(__doc__)
        return 0

    findings = 0
    for path in iter_py_files(targets):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for lineno, raw in enumerate(text.splitlines(), 1):
            line = strip_comment(raw)
            if not line.strip():
                continue
            for pattern, framework, fix in RULES:
                if pattern.search(line):
                    findings += 1
                    print(f"{path}:{lineno}: [{framework}] {raw.strip()}")
                    print(f"    -> {fix}")

        for lineno, source in find_dead_chains(text):
            findings += 1
            print(f"{path}:{lineno}: [Rx habit] {source}")
            print(f"    -> {_DEAD_CHAIN_FIX}")

        for lineno, source in find_cleanup_at_exit(text):
            findings += 1
            print(f"{path}:{lineno}: [cleanup at exit] {source}")
            print(f"    -> {_CLEANUP_AT_EXIT_FIX}")

        for lineno, source in find_bound_methods_in_init(text):
            findings += 1
            print(f"{path}:{lineno}: [bind of a held method] {source}")
            print(f"    -> {_BOUND_METHOD_FIX}")

        for lineno, source in find_missing_super_on_mount(text):
            findings += 1
            print(f"{path}:{lineno}: [lifecycle] {source}")
            print(f"    -> {_MISSING_SUPER_FIX}")

        for lineno, source in find_instance_roots(text):
            findings += 1
            print(f"{path}:{lineno}: [nuiitivet (instance root)] {source}")
            print(f"    -> {_INSTANCE_ROOT_FIX}")

    if findings:
        print(f"\n{findings} foreign-idiom warning(s). See "
              "skills/nuiitivet-app/references/translation.md")
        return 1
    print("No foreign-framework idioms detected.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
