# Text Editing

## Overview

A text input lets the user edit text with the keys, the pointer and the OS
input method. It hands the text to the app through a bound `State` and its
callbacks.

### Structure

#### A text input is built

A text input, from the app's code to the editable text inside it.

```mermaid
flowchart LR
    app[the app's code]
    plain["widgets/<br>text_field.py"]
    dstext[the design system's text inputs]
    editable["widgets/<br>editable_text.py"]
    filter["widgets/<br>input_filter.py"]

    app -- "builds a text input" --> plain & dstext
    app -- "composes the filters" --> filter
    plain & dstext -- "wrap an editable text" --> editable
    editable -- "makes a filter of a plain function" --> filter

    classDef endpoint fill:none
    class app,dstext endpoint
```

#### An OS window's input is hooked

The hooks the backend puts on each OS window's input.

```mermaid
flowchart LR
    backend[the backend]
    patches[the IME patches]
    textcmd["backends/pyglet/<br>text_commands_macos.py"]

    backend -- "hooks each OS window's input method" --> patches
    backend -- "installs the text commands" --> textcmd

    classDef endpoint fill:none
    class backend endpoint
```

#### A key or a composition edits the value

Keyboard input and the input method's text, from the OS to the next value
of the editable text that holds the focus.

```mermaid
flowchart LR
    os[the OS input method]
    patches[the IME patches]
    textcmd["backends/pyglet/<br>text_commands_macos.py"]
    backend[the backend]
    window[the window]
    nodes[the interaction nodes]
    editable["widgets/<br>editable_text.py"]
    editing["widgets/<br>text_editing.py"]
    lines["widgets/<br>text_lines.py"]
    filter["widgets/<br>input_filter.py"]
    clipboard[the clipboard]

    os -- "composes text" --> patches
    patches -- "the composition" --> backend
    os -- "the input method's text, where no patch takes it" --> backend
    backend -- "a text command its text view lacks" --> textcmd
    textcmd -- "the command, as a text motion" --> backend
    backend -- "keyboard input and compositions" --> window
    window -- "keyboard input and compositions, along the focused chain" --> nodes
    nodes -- "the focused editable text's keyboard input and compositions" --> editable
    editable -- "computes the next value" --> editing
    editable -- "moves the caret over the wrapped lines" --> lines
    editable -- "filters each insertion" --> filter
    editing -- "copies, cuts and pastes" --> clipboard

    classDef endpoint fill:none
    class os,backend,window,nodes,clipboard endpoint
```

#### A back action drops the draft

A back action, from the window to the editable text whose open draft it
drops.

```mermaid
flowchart LR
    window[the window]
    nodes[the interaction nodes]
    editable["widgets/<br>editable_text.py"]
    state[observable/]

    window -- "a back action, along the focused chain" --> nodes
    nodes -- "a back action, while a draft is open" --> editable
    editable -- "shows the bound State's text again" --> state

    classDef endpoint fill:none
    class window,nodes,state endpoint
```

#### A browser copies or pastes

A copy or a paste in a browser, between the page and the edits of the
editable text.

```mermaid
flowchart LR
    editing["widgets/<br>text_editing.py"]
    clipboard[the clipboard]
    backend[the backend]

    editing -- "copies, cuts and pastes" --> clipboard
    backend -- "hands over the browser's paste" --> clipboard
    clipboard -- "hands a copy to the browser" --> backend

    classDef endpoint fill:none
    class clipboard,backend endpoint
```

#### A press places the caret

A press or a drag on a text input, from its nodes to the caret and the
selection.

```mermaid
flowchart LR
    nodes[the interaction nodes]
    plain["widgets/<br>text_field.py"]
    dstext[the design system's text inputs]
    editable["widgets/<br>editable_text.py"]
    lines["widgets/<br>text_lines.py"]

    nodes -- "a press or a drag" --> editable
    plain & dstext -- "focus it, on a press of the decoration" --> editable
    editable -- "takes the focus, as from the pointer" --> nodes
    editable -- "finds the index under the pointer" --> lines

    classDef endpoint fill:none
    class nodes,dstext endpoint
```

#### The text reaches the app

The text, between an editable text and the app's code that owns it.

```mermaid
flowchart LR
    app[the app's code]
    state[observable/]
    plain["widgets/<br>text_field.py"]
    dstext[the design system's text inputs]
    editable["widgets/<br>editable_text.py"]

    editable -- "writes the text back to the bound State, unless it only shows it" --> state
    state -- "a change of the bound State" --> editable
    app -- "writes the text" --> state
    app -- "reads and assigns the text" --> plain & dstext
    plain & dstext -- "read and assign the text" --> editable
    editable -- "reports each change" --> plain & dstext
    plain & dstext -- "hand the changes on" --> app
    editable -- "reports what the user did" --> app

    classDef endpoint fill:none
    class app,state,dstext endpoint
```

#### An editable text is drawn

The text of an editable text, from its lines to the colours and the
typeface it is drawn in.

```mermaid
flowchart LR
    plain["widgets/<br>text_field.py"]
    dstext[the design system's text inputs]
    editable["widgets/<br>editable_text.py"]
    lines["widgets/<br>text_lines.py"]
    fontpath[the font path]
    theme[the theme]

    plain & dstext -- "set its colours" --> editable
    dstext -- "a multi-line field sizes itself by its lines" --> editable
    dstext -- "name it for assistive technology" --> editable
    editable -- "lays its text out in lines" --> lines
    editable -- "measures and draws its text in a typeface" --> fontpath
    editable -- "resolves its colours" --> theme

    classDef endpoint fill:none
    class dstext,fontpath,theme endpoint
```

#### A dev mode edits its text

The text of a dev mode, from the input it takes to its lines.

```mermaid
flowchart LR
    backend[the backend]
    devmodes[the dev modes]
    editing["widgets/<br>text_editing.py"]
    lines["widgets/<br>text_lines.py"]

    backend -- "the input a dev mode takes first" --> devmodes
    devmodes -- "compute the inline field's next value" --> editing
    devmodes -- "lay the inline field's text out in lines" --> lines

    classDef endpoint fill:none
    class backend,devmodes endpoint
```

#### The caret is registered

The caret, from the editable text that holds the focus to the readers that
place the input method at it.

```mermaid
flowchart LR
    editable["widgets/<br>editable_text.py"]
    devmodes[the dev modes]
    lookup[the context lookup]
    lines["widgets/<br>text_lines.py"]
    ime["platform/<br>ime.py"]
    backend[the backend]

    editable -- "finds its window" --> lookup
    editable -- "is the caret source while it holds the focus" --> ime
    devmodes -- "make the inline field the caret source while it is open" --> ime
    ime -- "asks for the caret at each read" --> editable
    ime -- "asks for the caret at each read" --> devmodes
    editable -- "finds the caret's line and x" --> lines
    backend -- "reads the caret, to place its input element" --> ime

    classDef endpoint fill:none
    class devmodes,lookup,backend endpoint
```

#### The window loses the OS focus

A composition, settled in the editable text when its window loses the OS
focus.

```mermaid
flowchart LR
    backend[the backend]
    window[the window]
    nodes[the interaction nodes]
    editable["widgets/<br>editable_text.py"]
    editing["widgets/<br>text_editing.py"]

    backend -- "the OS focus left the window" --> window
    window -- "commits the composition along the focused chain" --> nodes
    nodes -- "commits the composition" --> editable
    editable -- "ends the composition, its text kept" --> editing

    classDef endpoint fill:none
    class backend,window,nodes endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `widgets/editable_text.py` | `EditableText`, the editable text: the one widget that edits a value from the keys, the pointer and the input method, and hands its text to the app |
| `widgets/text_editing.py` | `TextEditingValue`, the text, the selection and the composition of an editable text; the edits, each a function from one value to the next |
| `widgets/text_lines.py` | the lines of a text at a width, and the caret's line and x in them |
| `widgets/input_filter.py` | `InputFilter`, a rule over an insertion, and the built-in filters it is composed from |
| `platform/ime.py` | `IMEManager`, one window's caret source and screen position, which the input method is placed by |
| `widgets/text_field.py` | `TextFieldBase`, a text input with no design system |
| `backends/pyglet/text_commands_macos.py` | on macOS, the text commands pyglet drops, raised as text motions |
| the IME patches | the hooks on an OS window's input method, which turn a composition into events (Platforms): `backends/pyglet/ime/windows.py`, `backends/pyglet/ime/linux.py` and `backends/pyglet/ime/macos.py` |
| the app's code | the app's own code: its widgets, its handlers and its ViewModels |
| the design system's text inputs | the fields and search bars a design system builds around an editable text, which name it, and grow with its lines where they take several ([MATERIAL.md](MATERIAL.md)) |
| the interaction nodes | the nodes a widget takes input through, the focused `FocusNode`, a `DraggableNode` and a host's click among them: `widgets/interaction.py` ([INTERACTION_ARCHITECTURE.md](INTERACTION_ARCHITECTURE.md)) |
| the OS input method | the OS's composition of text, with its windows of candidates |
| the backend | the loop that delivers the OS events: `backends/pyglet/runner.py` and pyglet on the desktop, `backends/web/runner.py` and its page's `host.mjs` in the browser ([APP_WINDOW.md](APP_WINDOW.md), [WEB_TARGET.md](WEB_TARGET.md)) |
| the window | the entry of every input event, which hands keyboard input to the focused chain and commits a composition when the OS focus leaves: `runtime/window.py` ([APP_WINDOW.md](APP_WINDOW.md)) |
| the dev modes | the dev modes that take an input event before the app, and the field they open over the glass: `dev/comment_mode.py`, `dev/layout_edit_mode.py` and `dev/inline_field.py` ([DEV_MODES.md](DEV_MODES.md)) |
| the clipboard | the system clipboard, the browser's among them: `platform/clipboard.py` |
| `observable/` | the bound `State`: `observable/value.py` ([OBSERVABLE.md](OBSERVABLE.md)) |
| the font path | the typeface of a family, and the measures and the shaped blob of a string: `rendering/skia/font.py` ([TYPOGRAPHY.md](TYPOGRAPHY.md)) |
| the theme | the colour an editable text names, resolved in its theme: `theme/theme.py` and `theme/resolver.py` ([THEME.md](THEME.md)) |
| the context lookup | the walk up from a widget to its window: `widgeting/context_lookup.py` ([APP_WINDOW.md](APP_WINDOW.md)) |

### Platforms

| Role | Windows | Linux | macOS | Browser |
| --- | --- | --- | --- | --- |
| The IME patches | The Windows IME Patch | `backends/pyglet/ime/linux.py` | The macOS IME Patch | none: the backend composes in its own input element ([WEB_TARGET.md](WEB_TARGET.md)) |

### Sequence

#### An Enter confirms a composition

The key press that confirms a composition, and the commit it makes, in
either order.

```mermaid
sequenceDiagram
    participant OS as the OS input method
    participant P as the IME patches
    participant B as the backend
    participant W as the window
    participant N as the interaction nodes
    participant E as widgets/<br>editable_text.py

    alt the key press comes first, on Windows
        B->>W: the confirming key press
        W->>N: the key, along the focused chain
        N->>E: the key, with the composition open
        OS->>P: the commit
        P->>B: an empty composition, then the commit as text
        B->>W: the composition, then the text
        W->>N: the composition, then the text, along the focused chain
        N->>E: the text, with no composition open
    else the commit comes first, on macOS
        OS->>B: commits the text
        B->>W: the text
        W->>N: the text, along the focused chain
        N->>E: the text, into the open composition
        B->>W: the Enter press
        W->>N: the Enter, along the focused chain
        N->>E: the Enter, which follows a commit
    end
```

#### A composition settles before the conversation drops

A window's loss of the OS focus, from the backend to the editable text and
the OS's conversation.

```mermaid
sequenceDiagram
    participant B as the backend
    participant W as the window
    participant N as the interaction nodes
    participant E as widgets/<br>editable_text.py
    participant V as widgets/<br>text_editing.py
    participant P as the IME patches

    B->>W: the OS focus left the window
    W->>N: commits the composition along the focused chain
    N->>E: commits the composition
    E->>V: ends the composition, its text kept
    opt on Windows and macOS
        B->>P: drops the OS conversation
        opt the input method echoes the drop
            P->>B: an empty composition
            B->>W: the composition
            W->>N: the composition, along the focused chain
            N->>E: an empty composition, which finds none open
        end
    end
```

### Rules

- A widget that takes text is its window's caret source while it holds the
  focus. Only such a widget and the inline field a dev mode has open
  register one.
- `widgets/editable_text.py` and `dev/inline_field.py` compute the user's
  edits through `widgets/text_editing.py` and `widgets/text_lines.py` only.
- `widgets/text_editing.py`, `widgets/text_lines.py` and
  `widgets/input_filter.py` import only `input/codes.py`, `common/` and one
  another.
- An IME commit reaches the editable text as one text event. It lands in an
  open composition only when the key press that confirmed it comes after it.
- A window that loses the OS focus has its focused editable text end the
  composition before the IME patches drop the OS conversation.

## The Windows IME Patch

On Windows the IME patch keeps a composition from the OS's own box, so the
editable text draws it. It places the input method's windows at the caret.

### Structure

#### An IME message is handled

An IME message, from the OS to the backend's events and the input method's
windows.

```mermaid
flowchart LR
    os[the OS input method]
    patch["backends/pyglet/ime/<br>windows.py"]
    backend[the backend]
    window[the window]
    ime["platform/<br>ime.py"]

    os -- "the composition messages" --> patch
    patch -- "whether an editable text is the caret source" --> ime
    patch -- "reads the caret" --> ime
    patch -- "reads the window's scale" --> window
    patch -- "places the input method's windows at the caret" --> os
    patch -- "the composition, and a commit as text" --> backend
    patch -- "hands on the messages it does not keep" --> backend

    classDef endpoint fill:none
    class os,backend,window,ime endpoint
```

#### The conversation drops

The OS's composition, dropped when the window loses the OS focus.

```mermaid
flowchart LR
    backend[the backend]
    patch["backends/pyglet/ime/<br>windows.py"]
    os[the OS input method]

    backend -- "drops the OS conversation" --> patch
    patch -- "cancels the composition" --> os

    classDef endpoint fill:none
    class backend,os endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `backends/pyglet/ime/windows.py` | the IMM32 hook on the OS window's procedure, which keeps a composition from the OS while an editable text is the caret source |
| `platform/ime.py` | `IMEManager` (Overview) |
| the OS input method | the OS's composition of text (Overview) |
| the backend | the loop that delivers the OS events (Overview) |
| the window | the entry of every input event, and the scale it draws at (Overview) |

## The macOS IME Patch

On macOS the IME patch takes the input method's marked text from pyglet's
text view. On an Intel Mac it answers where the caret is on the screen.

### Structure

#### The OS asks where the caret is

A question from the OS input method on an Intel Mac, to the caret's place on
the screen.

```mermaid
flowchart LR
    os[the OS input method]
    patch["backends/pyglet/ime/<br>macos.py"]
    backend[the backend]
    window[the window]
    ime["platform/<br>ime.py"]

    os -- "asks where the caret is" --> patch
    backend -- "publishes the window's screen position each frame" --> ime
    patch -- "reads the caret and the window's screen position" --> ime
    patch -- "reads the window's scale" --> window

    classDef endpoint fill:none
    class os,backend,window,ime endpoint
```

#### The conversation drops

The OS's marked text, dropped when the window loses the OS focus.

```mermaid
flowchart LR
    backend[the backend]
    patch["backends/pyglet/ime/<br>macos.py"]
    os[the OS input method]

    backend -- "drops the OS conversation" --> patch
    patch -- "discards the marked text" --> os

    classDef endpoint fill:none
    class backend,os endpoint
```

#### The participants

| Module | Role |
| --- | --- |
| `backends/pyglet/ime/macos.py` | the methods added to pyglet's text view through the Objective-C runtime, through which the OS input method talks to the window |
| `platform/ime.py` | `IMEManager` (Overview) |
| the OS input method | the OS's composition of text (Overview) |
| the backend | the loop that delivers the OS events (Overview) |
| the window | the entry of every input event, and the scale it draws at (Overview) |

### Rules

- No method the patch adds to pyglet's text view returns a struct, except
  `firstRectForCharacterRange:actualRange:` on an Intel Mac.
