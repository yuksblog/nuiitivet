# Patterns and Recipes

## ViewModel Pattern

Keep source state and derived state in a ViewModel, and keep rendering logic in the View.

This pattern makes responsibilities clear:

- The ViewModel owns state transitions and business logic.
- The View only renders and forwards user actions.
- Derived values (such as counts and flags) are centralized and reusable.

As a result, code becomes easier to test, reason about, and maintain.

```python
import nuiitivet.material as nv

class TodoViewModel:
    items = nv.State([])
    selected_item = nv.State(None)

    def __init__(self):
        self.item_count = self.items.map(lambda items: len(items))
        self.has_items = self.item_count.map(lambda count: count > 0)

    def add_item(self, text: str):
        with nv.batch():
            current = self.items.value
            self.items.value = current + [{"text": text, "done": False}]
```

In this structure, the View does not mutate low-level state directly.
It only invokes ViewModel methods, while rendering uses `State`-derived values.

```python
import nuiitivet.material as nv

class TodoView:
    def __init__(self, vm: TodoViewModel):
        self.vm = vm

    def build(self):
        return nv.Column(
            children=[
                nv.Text(self.vm.item_count.map(lambda c: f"Items: {c}")),
                nv.Button(
                    text="Add",
                    on_click=lambda: self.vm.add_item("New item")
                , style=nv.ButtonStyle.filled()),
            ]
        )
```

### Giving a ViewModel the navigator, the overlay, the window or the app

A ViewModel that shows a snackbar, pushes a screen or closes the window needs
the object that does it. The View makes a stand-in with `proxy(self)` in its
`__init__` and passes it to the ViewModel's constructor.

```python
class TodoViewModel:
    def __init__(self, overlay: nv.OverlayProtocol):
        self._overlay = overlay
        ...

    async def sync(self):
        await asyncio.sleep(1.0)                  # stand-in for the upload
        self._overlay.snackbar("Synced")


class TodoView(nv.ComposableWidget):
    def __init__(self):
        super().__init__()
        self.vm = TodoViewModel(overlay=nv.Overlay.proxy(self))

    def build(self):
        return nv.Button("Sync", on_click=self.vm.sync, style=nv.ButtonStyle.outlined())
```

`nv.Overlay.of(self)` raises `RuntimeError` in `__init__`: the View is not in
the tree yet. `proxy` takes the same arguments as `of`. Each of the four
objects has one, and a protocol to annotate the parameter with.

| The ViewModel | The View passes | Annotated as |
| --- | --- | --- |
| pushes or pops a screen | `nv.Navigator.proxy(self)` | `nv.NavigatorProtocol` |
| shows a dialog, a snackbar or a sheet | `nv.Overlay.proxy(self)` | `nv.OverlayProtocol` |
| closes, hides or resizes the window | `nv.Window.proxy(self)` | `nv.WindowProtocol` |
| exits the app or changes the theme | `nv.App.proxy(self)` | `nv.AppProtocol` |

A stand-in has the methods of its protocol. For any other, such as the
overlay's `show()`, call `nv.Overlay.of(self)` in the View's event handler.

What a call does depends on where the View is at that moment.

| The View | Navigator, Overlay | Window, App |
| --- | --- | --- |
| is not mounted yet | raises `RuntimeError` | raises `RuntimeError` |
| is mounted, on top or under a pushed screen | works | works |
| has left the tree | nothing happens | reaches the window and the app the View was in |

Press Back while `sync()` is uploading, and no snackbar appears over the
previous screen. `await overlay.dialog(...)` returns at once with `value`
`None` and the reason
[`DISPOSED`](../overlay/primitives.md#overlayhandle-and-overlayresult).
`can_pop()` returns `False`.

## Derived State Composition

Use derived state composition when one value should be computed from other `State`s.
This keeps calculation logic in one place and avoids duplicating the same formula across multiple views.
It also makes changes safer because you only update the derivation once.

```python
import nuiitivet.material as nv

class ShoppingCart:
    items = nv.State([])
    tax_rate = nv.State(0.1)

    def __init__(self):
        self.subtotal = self.items.map(
            lambda items: sum(item["price"] * item["qty"] for item in items)
        )
        self.total = nv.combine(self.subtotal, self.tax_rate).compute(
            lambda sub, rate: sub * (1 + rate)
        )
```

## Typed Values from Text Input

A text field's value is a string; your application's value usually is not.
Bind the text and derive the value from it — do not keep a `State[int]`
and write the text back into it. Two `State`s holding the same thing have to
be kept in step, and the field ends up reformatting itself under the user's
cursor.

```python
import nuiitivet.material as nv


def to_int(text: str) -> int | None:
    try:
        return int(text)
    except ValueError:
        return None


class OrderForm:
    def __init__(self):
        self.qty_text = nv.State("1")      # the field writes into this
        self.qty = self.qty_text.map(to_int)    # the rest of the app reads this
```

Deriving never touches the text: `"007"` stays `"007"` in the field while `qty`
reads `7`.

### What text that will not convert becomes

`map()` converts every value the text takes, so text it cannot read becomes
`None` — something the rest of the app can act on:

```python
nv.Button("Order", disabled=self.qty.map(lambda n: n is None))
```

`filter()` instead passes only the values its predicate accepts, so one it
refuses leaves the previous result standing — including an empty field. Reach
for it when the value drives something that is worse blank than stale:

```python
self.results = self.query.filter(lambda q: len(q) >= 3, initial="").map(search)
```

See [Practical Controls](practical_controls.md) for both operators. The
predicate reads the text as it is, so a natural-looking `str.isdigit` refuses a
pasted `" 12 "` that `int()` would have read.

### Wiring the error state

Derive one `str | None` — `None` meaning nothing is wrong — and read both
`is_error` and `supporting_text` off it. Deriving each from the text separately
writes the same judgement twice, and the two can drift apart.

```python
import nuiitivet.material as nv


def arrival_error(text: str) -> str | None:
    if not text:
        return None
    arrival = nv.parse_date(text)
    if arrival is None:
        return "Invalid date"
    if arrival in BOOKED:        # a valid date can still be unacceptable
        return "Already booked"
    return None


class Booking:
    def __init__(self):
        self.arrival_text = nv.State("")
        self.arrival = self.arrival_text.map(nv.parse_date)
        self.error = self.arrival_text.map(arrival_error)

    def build(self):
        return nv.DockedDatePicker(
            value=self.arrival_text,
            supporting_text=self.error,
            is_error=self.error.map(lambda e: e is not None),
        )
```

`is_error` is separate from the message because it does something different: it
recolors the whole field. A field can be flagged without a message, and carry a
message without being flagged.

### Keeping unwanted text out

`input_filter` decides what may land in the field at all, before any of the
above. It runs on paste as well as typing, so `nv.digits_only()` turns a pasted
`"1,234"` into `"1234"` in the field itself:

```python
nv.TextField(value=self.qty_text, input_filter=nv.digits_only())
nv.TextField(value=self.pin,      input_filter=nv.digits_only() | nv.max_length(4))
nv.TextField(value=self.rate_text, input_filter=nv.matching(r"[0-9]*\.?[0-9]*"))
nv.TextField(value=self.code,     input_filter=lambda s: s.upper())
```

| Filter | Effect |
| --- | --- |
| `nv.digits_only()` | keeps ASCII digits, drops everything else |
| `nv.allow(pattern)` | keeps the characters matching `pattern` |
| `nv.deny(pattern)` | drops the characters matching `pattern` |
| `nv.max_length(n)` | truncates to `n` characters |
| `nv.matching(pattern)` | rejects the keystroke unless the whole text matches |

Combine them with `|`. `matching` is the odd one out: it judges the text as a
whole and rejects the keystroke outright, which is how "at most one decimal
point" is expressed.

A filter says what is *typeable*, not what is *valid*: `"1."` has to be
typeable or the decimal point could never be entered. Whether a finished value
is acceptable stays with the derivation above.

### Finishing the value when the user leaves

A half-typed value — `"1."` for a rate — is fine while the user is in the field
and wrong once they have left it. That work goes in
`on_focus_change(focused, source)`, not in `on_submit`, which fires on `Enter`
only and never on focus loss:

```python
class OrderForm:
    def __init__(self):
        self.rate_text = nv.State("")

    def finish_rate(self, focused: bool, source: nv.FocusSource) -> None:
        if focused:
            return
        self.rate_text.value = f"{float(self.rate_text.value or 0):.2f}"


nv.TextField(
    value=form.rate_text,
    input_filter=nv.matching(r"[0-9]*\.?[0-9]*"),
    on_focus_change=form.finish_rate,
)
```

It can fire more than once with `focused=True`, so branch on `focused` rather
than counting calls. Writing the text back is safe here and nowhere else: the
user has left, so nothing reformats under their cursor.

### Editing a value something else owns

A device, a model or a file can own the value instead of your app. Handing it
every keystroke would send a half-typed `"1."` to the device. Show the owner's
value with `TextField.deferred`, and apply the text in `on_commit`:

```python
class Device:
    def __init__(self):
        self.exposure = nv.State(100)

    def apply_exposure(self, text: str) -> None:
        try:
            self.exposure.value = round(int(text) / 10) * 10
        except ValueError:
            pass                       # rejected: the value stays


device = Device()
nv.TextField.deferred(device.exposure.map(str), on_commit=device.apply_exposure)
```

`on_commit` runs when the user presses `Enter` or leaves the field. The field
then shows the device's value again: `1005` turns into `1000`, and rejected
text gives way to the old value. `Escape` drops the edit. An edit still open
when the field leaves the screen is dropped too. A key shortcut, such as a
save on `Ctrl+S`, reads the value from before an edit that is still open. The
full example is
`samples/design-system/material_widgets/text_field_deferred.py`.

A form saved by a button does not need it. Its fields write into your own
`State`s, and the button hands them over.

### Binding a derived value by mistake

A derived `State` has no setter, so binding one as a field's `value` gives a
display-only field:

```python
nv.TextField(value=self.qty.map(str))   # renders, but cannot be typed into
```

Bind the `State` you created, and derive from it — never the other way round.
A value that something else owns is the exception: edit it with
`TextField.deferred`.

## Disabling a Control While Its Handler Runs

An async handler is scheduled and returns immediately, so the button stays
live while the work runs. Holding a busy flag by hand takes a `try/finally`,
and the `finally` is the part that is silently wrong when omitted — a handler
that raises leaves the control disabled forever:

```python
async def save(self) -> None:
    self.busy.value = True
    try:
        await api.save(...)
    finally:
        self.busy.value = False
```

`while_value()` says the same thing in one line: the value is set on entry and
the previous one comes back on exit, also when the block raises.

```python
import nuiitivet.material as nv

class EditorViewModel:
    def __init__(self):
        self.busy = nv.State(False)

    async def save(self) -> None:
        async with self.busy.while_value(True):
            await api.save(...)
```

```python
nv.Button("Save", on_click=vm.save, disabled=vm.busy)
```

Any value can be held this way, not just a `bool` —
`async with self.mode.while_value(Mode.PREVIEW): ...` — and plain `with` works
for a sync block.

---

## Next Steps

- [State Management Overview](index.md)
- [Concurrency: choosing a tool](../concurrency.md)
