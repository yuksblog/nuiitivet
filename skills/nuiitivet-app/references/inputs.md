# Text & date input

An input widget takes a `State` as its value and writes the user's edit
back into it. What the text *means* — a number, a date, a query — is derived
from that `State`, never stored beside it.

## Bind the value

```python
self.query = nv.State("")
nv.TextField(value=self.query, label="Name")
nv.TextField(value=self.notes, label="Notes", multiline=True)  # the text area
```

`nv.TextField(value=self.query)`, `nv.Switch(checked=self.on)` and
`nv.HorizontalSlider(value=self.level)` all write the edit straight back. There is
no separate opt-in, and no `on_change` is needed to keep the `State` in sync.
Use `on_change` only for a *side effect* of the change; anything you can derive
(`query.debounce(0.3).switch_map(...)`) belongs on the `State`. `on_change` also
fires when code assigns the `State`. To react only to the user's edits, such as
in a field a slider also writes, use `on_user_edit`. Unlike `on_change`, it also
fires on IME text the user has not confirmed yet.

A read-only source — anything from `.map(...)`, `.compute(...)`, `combine(...)` —
has no setter. A `TextField` can only display it; add `disabled=True` so it does
not look editable. A `Checkbox`, `Switch`, `RadioButton` group or single-value
slider given one writes nothing: it calls `on_toggle` / `on_select` /
`on_change` with the requested value and moves only when the owner changes the
source.

A value that something else owns (a device, a model, a file) is edited with
`nv.TextField.deferred(source.map(str), on_commit=apply)`. It shows `source`,
never writes it, and calls `on_commit` once, on Enter or blur. Escape drops the
edit. The slider counterpart is
`nv.HorizontalSlider.deferred(source.map(float), on_commit=apply)`: the handle
follows the pointer, and `on_commit` runs once, on release. Do not build the
draft yourself as a second `State` kept in step with `subscribe`; `deferred` is
that widget.

A slider's `on_change` fires on every move. `on_change_end=fn` runs once on
release and once per arrow key, on every slider; do not find the end of a drag
with `throttle`.

## Act on Enter, and on blur

`on_submit` means **Enter only** — every press, including a repeat on an unchanged
value, and never on blur. Blur-time work (validating, saving an inline edit,
finishing a half-typed value) goes to `on_focus_change(focused, source)`, the
same signature as `nv.focusable()`. `Enter` submits in
`nv.TextField(multiline=True)` too; `Shift+Enter` breaks the line.

## Restrict what can be typed

```python
nv.TextField(value=self.pin, input_filter=nv.digits_only() | nv.max_length(4))
```

## Get a typed value from the text

```python
self.amount = self.text.map(to_int)                                 # invalid text -> None
self.amount = self.text.filter(is_int, initial="0").map(to_int)     # holds the last valid one
```

Never bind a widget to the typed value and mirror the text back — the widget
writes into the text, and the field ends up reformatting itself under the
user's cursor.

## Show a search bar

```python
nv.SearchBar(self.query, placeholder="Search", width=440)
```

`width` names the **box**; the bar is inset 24dp inside it (12dp while focused).

```python
nv.DockedSearchBar(self.query, placeholder="Search", suggestions=self.matches,
                   on_select=self.pick, on_submit=self.search, width=440)
```

- `suggestions`: a list of strings, or a `State` of one. Down/Up move an
  active suggestion while the focus stays in the bar; Enter or a click calls
  `on_select` with it.
- Or `content` in place of `suggestions`: a live widget bound to your
  `State`s (results, a spinner), not a rebuild callback. The arrows do not
  reach it.
- It opens on focus, on a tap on the bar, and on typing. It closes on Enter
  (`close_on_enter=False` keeps it up), on Escape, and on blur — never on a tap
  on the bar itself. Pass `is_open` to drive it yourself.
- `on_submit` is Enter only: clicking away never searches.

## Take a date

```python
nv.DockedDatePicker(value=self.arrival_text, label="Arrival")
self.arrival = self.arrival_text.map(nv.parse_date)
```

`value` is the field's **text**; the date is derived from it. The widget flags
nothing: pass `is_error` / `supporting_text` derived from the same text.
`min_date` / `max_date` scope the calendar only.

For a pattern other than the default, use one `nv.DateFormat` for the widget and
for the app, so parse, render and hint text cannot disagree:

```python
fmt = nv.DateFormat("dd.mm.yyyy")
nv.DockedDatePicker(value=self.arrival_text, date_format=fmt)
self.arrival = self.arrival_text.map(fmt.parse)
```

Tokens are `yyyy`, `yy`, `mm`, `dd`, lowercase; everything else is a literal
(`"yyyy年mm月dd日"` works).
