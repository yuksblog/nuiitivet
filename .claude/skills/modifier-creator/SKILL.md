---
name: modifier-creator
description: Create or update a modifier in src/nuiitivet/modifiers/: what it changes or wraps, the contracts every modifier, wrapper and input modifier keeps, registration, docstrings, the checklist.
---

# Create / Update Modifier

Creating a new modifier, or updating one, in `src/nuiitivet/modifiers/`.

## Workflow

### 1. Plan the Modifier

- **Purpose**: decorate a widget, give it input, wrap it in a behaviour, or
  run app code at a point of its life
- **Changed or wrapped**: which widgets it changes in place, and what it
  wraps every other widget in
- **API review**: present the function's name, its parameters and what it
  returns to the user, and wait for approval

### 2. Implementation

Every modifier:

- A `ModifierElement` whose `apply` returns the widget it is given, changed
  in place, or a new widget around it; a public function in
  `modifiers/<name>.py` builds it
- It names no design system: a core modifier takes core types only, as
  `tooltip()` takes a `Widget`
- A fact every widget can carry, such as what assistive technology reads,
  widens the modifier's value (`label: str | list[str]`), never a widget
  parameter
- An app's handler is called through `invoke_event_handler()`

A wrapper it builds is a widget, and keeps the widget-creator lines too:

- The wrapper inherits `DerivedMetadataMixin` (`widgeting/widget_kernel.py`),
  so it answers the sizing and the alignment overrides of the widget it wraps,
  its first child, at the time it is asked. It copies none of them, and never
  takes the widget's padding. One that gives the widget its whole rect inherits
  `UnpaddedWrapperMixin`, which holds no padding; one that keeps a padding lays
  the widget out in `content_rect()`
- A widget that is already the wrapper of its kind is reused, not wrapped
  again: a decoration on a `Box`, an input on an `InteractionRegion`, a
  transform on a `TransformBox`. A hit posture is the exception: each one
  wraps again, so the postures nest
- A wrapper that acts only while its widget is shown asks `is_shown(self)`
  (`widgeting/shown.py`), or `stays_shown(self)` for what ends as an exit
  transition starts, and inherits `WorksWhileShown` to hear of a change;
  `visible()` may stand on either side of it
- A wrapper that takes the pointer or the focus in any way but through an
  `InteractionRegion` asks `takes_input(self)` (`widgeting/shown.py`) first
- A one-child wrapper measures, lays out, hit-tests and reports
  `paint_outsets()` as its child
- A listener the wrapper puts on its child is removed at unmount and put
  back at mount

An input modifier:

- It takes its region from `ensure_interaction_region(widget)` and returns
  it
- It reuses the region's node of its kind and replaces the handlers it gave
  that node; applying it again never stacks them
- A node the host built keeps its own handlers: the modifier adds its own
  beside them through the node's `add_*` methods, takes them off at unmount
  and puts them back at mount, never writing the node's private fields
- A cursor goes through `follow_mouse_cursor()`, never a write to
  `mouse_cursor`
- It holds no subscription: a `State` it is handed is followed by the region
  or the node while mounted
- A modifier that reaches an existing host's `FocusNode` looks at the host
  itself when it is any `InteractionHostMixin`, so the host stays one Tab
  stop
- A modifier that hides a subtree from Tab, and from the shortcuts of
  `FOREGROUND` scope, wraps it in a `FocusTraversalBlocker`
- A modifier that hides a subtree from the pointer wraps it in a
  `HitParticipationBox` with both axes off
- A modifier that hides a subtree and keeps it mounted, as `visible()` does,
  answers `_shown_children()` in its wrapper, by the widget-creator line on
  a container that hides a child, and `_stops_input()`

### 3. Registration

- `src/nuiitivet/modifiers/__init__.py`, import and `__all__`
- `src/nuiitivet/__init__.py`, the public function's import and `__all__`;
  never the element class or the wrapper class
- Each class the public function takes is public, or a subclass of it is
  (`tests/test_public_imports.py`)

### 4. Testing

- `tests/modifiers/test_<name>.py`, importing from the defining module
- `uv run pytest tests/modifiers/test_<name>.py`

## Docstrings

The public function has one, Google style, with `Args:` and `Returns:`. Its
summary says what the widget looks or acts like afterwards; a second
sentence says which widgets are changed in place and what the others are
wrapped in. The element class needs none beyond a line. The rules and the
test: `/refactor`, Docstrings.

```python
def background(color: ColorSpec) -> BackgroundModifier:
    """Fill the widget's box with ``color``.

    A ``Box`` takes the colour itself; any other widget is wrapped in a box
    with its sizing.

    Args:
        color: The fill colour, or a theme token that resolves to one.

    Returns:
        The modifier to apply.
    """
```

## Checklist

- [ ] The API was reviewed by the user before the implementation
- [ ] `apply` returns the widget it was given or one wrapper around it; a widget that is already the wrapper of its kind is reused
- [ ] No design system's type in the signature or the module's imports
- [ ] A wrapper inherits `DerivedMetadataMixin` or `UnpaddedWrapperMixin`, is in the table of `tests/modifiers/test_wrapper_sizing.py`, and keeps the widget-creator lines; a listener it puts on its child is removed at unmount and put back at mount
- [ ] An input modifier goes through `ensure_interaction_region()`, reuses the node of its kind, and holds no subscription; a test applies it twice and checks one handler runs
- [ ] Exported from `modifiers/__init__.py` and `nuiitivet/__init__.py`
- [ ] Test file created and passing (`uv run pytest tests/modifiers/...`)
