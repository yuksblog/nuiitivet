# Source jump

A click on a widget in the running app **opens the code that built it**, in
VS Code or the editor you choose.

## Open a widget's code

Run the app under `python -m nuiitivet.dev run`. The sample is
`samples/coding_agent/source_jump.py`. Hold `Ctrl+Shift` (`Cmd+Shift` on
macOS). The widget under the cursor gets **rose** brackets and a caption
naming its file and line. Inside comment mode and layout edit mode, the
click opens the code instead of marking or selecting.

What a click opens depends on where the widget was built.

### A widget built directly

"Settings" is built in the root factory itself.

```python
def build_root() -> nv.Widget:
    return nv.Column(
        padding=24,
        gap=16,
        children=[
            nv.Text("Settings"),  # built directly
            card("Profile"),  # built in a helper
        ],
    )
```

Click, and the editor opens at that line. A caption then says what happened:
`opening source_jump.py:26`, or why nothing did. It clears on the next pointer
move.

### A widget built in a helper

A helper is a function of yours that returns a widget. "Profile" is built in
`card`, a helper the root factory calls.

```python
def card(title: str) -> nv.Widget:
    return nv.Card(nv.Text(title), padding=16)
```

"Profile" has two lines you may want. One is the line in the helper that
builds it. The other is the line that calls the helper with this card's
title. A widget built in the `build` of your own widget has the same pair:
the line in `build`, and the line that makes your widget.

The caption names the helper's line and counts the other:
`source_jump.py:18  +1`. Click, and a list of both lines opens. Click a row
to open it.

The caption and the list name only lines in files under your app's
directory, the one whose saves reload. A helper in a folder outside it has no
line there. Click a widget it built, and the editor opens the line in your
app that calls the helper.

## Use an editor other than VS Code

With a portable VS Code, or a fork that answers to `vscode://`, the caption
says `VS Code was not found`. Pass `--editor vscode`, and the jump opens it.

For another editor, pass a URL template to `--editor`. Write `{file}` where
the path goes and `{line}` where the line number goes:

```bash
# Cursor
python -m nuiitivet.dev run app.py --editor "cursor://file{file}:{line}:1"
# PyCharm
python -m nuiitivet.dev run app.py \
  --editor "jetbrains://pycharm/navigate/reference?project=NAME&path={file}:{line}"
```

`NAME` is your PyCharm project's name.

When you launch with F5, add `"--editor"` and its value to `args` in
`launch.json`, before any `"--"`.

With a template that lacks `{file}`, `{line}` or a scheme, the app does not
start, and the terminal says what is missing.

## Next Steps

- [The skills](skills.md) — what each skill does for you.
- [With a coding agent](index.md) — the section overview.
