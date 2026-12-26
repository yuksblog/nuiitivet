# Text Editing

## Text Editing

Text editing lets the user edit the text of a text input with the keys, the
pointer and the OS input method, and hands the text to the app.

### Structure

The roles of text editing, and who reaches whom.

```mermaid
flowchart LR
    callers[the callers]
    window[the window]
    os[the OS input method]
    rest[the rest of the framework]
    subgraph T[text editing]
        inputs["widgets/<br>editable_text.py"]
        edits[the edits]
        ime["platform/<br>ime.py"]
        patches[the IME patches]
        textcmd["backends/pyglet/<br>text_commands_macos.py"]
    end

    inputs --> edits & ime
    patches --> ime

    callers <--> T
    window <--> T
    T --> os & rest

    classDef endpoint fill:none
    class callers,window,os,rest endpoint
```

| Box | Role |
| --- | --- |
| `widgets/editable_text.py` | `EditableText`, the widget with no design system through which the user edits a text with the keys, the pointer and the input method |
| the edits | `TextEditingValue`, a text with its selection and its composition, and the functions that keep no state an editor computes its next value with: the edits in `widgets/text_editing.py`, the lines at a width in `widgets/text_lines.py`, and the filters an insertion passes in `widgets/input_filter.py` |
| `platform/ime.py` | `IMEManager`, one per window, which holds the caret source and the window's place on the screen that the input method is placed by |
| the IME patches | the hooks on an OS window's input method, through which its composition reaches the window and, on Windows and an Intel Mac, its candidates open at the caret: `backends/pyglet/ime/windows.py`, `backends/pyglet/ime/linux.py` and `backends/pyglet/ime/macos.py`, and `backends/pyglet/ime/keys.py`, which tells the keys the input method took (Platforms) |
| `backends/pyglet/text_commands_macos.py` | on macOS, the hook that raises as text motions the text commands pyglet's text view drops |
| the callers | the code that builds a text input, subclasses `EditableText`, composes a text input's filters, or edits or lays out a text of its own with the edits, such as the app's code, `material/text_fields.py` and `dev/inline_field.py` ([MATERIAL.md](MATERIAL.md), [DEV_MODES.md](DEV_MODES.md)) |
| the window | the window and the backend that runs it, through which every input event enters, found from a widget through its lookup: `runtime/window.py` and `widgeting/context_lookup.py`, with `backends/pyglet/runner.py` over pyglet on the desktop and `backends/web/runner.py` in the browser ([APP_WINDOW.md](APP_WINDOW.md), [WEB_TARGET.md](WEB_TARGET.md)) |
| the OS input method | the OS's text input to a window, which composes text with its windows of candidates and, on macOS, sends a text view its text commands: IMM32 on Windows, the X input method on Linux, AppKit on macOS |
| the rest of the framework | the framework's other code that `EditableText` and the edits call, such as `widgets/interaction.py`, which hands a text input its focus, keys, text and pointer, `observable/value.py`, the bound `State`, and `platform/clipboard.py` ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md), [OBSERVABLE.md](OBSERVABLE.md), [TYPOGRAPHY.md](TYPOGRAPHY.md), [THEME.md](THEME.md), [ACCESSIBILITY.md](ACCESSIBILITY.md), [WIDGET_ARCHITECTURE.md](WIDGET_ARCHITECTURE.md), [RENDERING_PIPELINE.md](RENDERING_PIPELINE.md), [ERROR_HANDLING.md](ERROR_HANDLING.md)) |

### Platforms

| Role | Windows | Linux | macOS | Browser |
| --- | --- | --- | --- | --- |
| the IME patches | `backends/pyglet/ime/windows.py` | `backends/pyglet/ime/linux.py` | `backends/pyglet/ime/macos.py`, with `backends/pyglet/ime/keys.py` | none: the browser composes in the page's own input element ([WEB_TARGET.md](WEB_TARGET.md)) |
| `backends/pyglet/text_commands_macos.py` | none: pyglet raises the text motions | none: pyglet raises the text motions | `backends/pyglet/text_commands_macos.py` | none: `backends/web/runner.py` raises the text motions |

### Sequence

#### A key press confirms a composition

The key press that confirms a composition, and the commit it makes, in
either order.

```mermaid
sequenceDiagram
    participant P as the IME patches
    participant W as the window
    participant I as widgets/<br>editable_text.py

    alt the key press comes first, on Windows
        W->>I: the confirming key press, with the composition open
        P->>W: an empty composition, then the commit as text
        W->>I: the empty composition, then the text
    else the commit comes first, on macOS
        P->>W: the commit as text, then the confirming key press
        W->>I: the commit as text, into the open composition
    end
```

### Rules

- A widget that takes text is its window's caret source while it holds the
  focus. Only such a widget and the inline field a dev mode has open
  register a caret source with `IMEManager`.
- `widgets/editable_text.py` and `dev/inline_field.py` compute the user's
  edits through `widgets/text_editing.py` and `widgets/text_lines.py` only.
- `widgets/text_editing.py`, `widgets/text_lines.py` and
  `widgets/input_filter.py` import only `input/codes.py`, `common/` and one
  another.
- `widgets/editable_text.py` imports no design system's package.
- An input method's commit reaches the text input that holds the focus as
  one text event. It lands in an open composition only when the key press
  that confirmed it comes after it.
- On macOS, a key press that `backends/pyglet/ime/keys.py` says the input
  method took reaches neither the text input nor a shortcut, and neither
  does its release.
- The IME patches hold a `Window` by a weak reference.
- No method that `backends/pyglet/ime/macos.py` or
  `backends/pyglet/text_commands_macos.py` adds to pyglet's text view
  returns a struct, except `firstRectForCharacterRange:actualRange:` on an
  Intel Mac.
