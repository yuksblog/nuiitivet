from nuiitivet.animation import Animatable
from nuiitivet.layout.column import Column
from nuiitivet.material.styles.text_field_style import TextFieldStyle
from nuiitivet.material.text_fields import TextField
from nuiitivet.material.theme.color_role import ColorRole
from nuiitivet.material.theme.theme_data import MaterialThemeData
from nuiitivet.observable.value import State
from nuiitivet.theme.resolver import resolve_color_to_rgba
from nuiitivet.theme.theme import Theme
from nuiitivet.widgets.interaction import FocusSource


def test_text_field_uses_animatable_label_progress():
    tf = TextField(value="")
    assert isinstance(tf._label_progress, Animatable)
    assert tf._label_progress.value == 0.0
    assert tf._label_progress.target == 0.0

    tf = TextField(value="Hello")
    assert isinstance(tf._label_progress, Animatable)
    assert tf._label_progress.value == 1.0
    assert tf._label_progress.target == 1.0


def test_text_field_animates_label_on_focus(nuiitivet_mount, nuiitivet_clock):
    # The harness clock holds the Animatable ticker without firing it, so the
    # test steps the animation by hand instead of waiting.
    tf = TextField(value="")
    # Only a field in the tree animates; out of it, the label jumps.
    nuiitivet_mount(tf)

    # Focus
    tf._editable.state.focused = True
    tf._on_editable_focus_change(True, FocusSource.KEYBOARD)

    assert tf._label_progress.target == 1.0
    # Start should be 0.0
    assert tf._label_progress.value == 0.0

    # Verify ticker was scheduled
    tickers = [p.fn for p in nuiitivet_clock.pending() if p.is_interval]
    assert len(tickers) > 0
    ticker = tickers[0]

    # Step animation
    ticker(0.1)
    assert tf._label_progress.value > 0.0
    assert tf._label_progress.value < 1.0

    # Complete animation
    ticker(0.2)
    assert tf._label_progress.value == 1.0


def test_text_field_animates_indicator_width_on_focus(nuiitivet_mount, nuiitivet_clock):
    tf = TextField(
        value="", style=TextFieldStyle.filled().copy_with(indicator_width=1.0, focused_indicator_width=2.0)
    )
    nuiitivet_mount(tf)
    # Initial state
    assert tf._anim_indicator_width.target == 1.0
    assert tf._anim_indicator_width.value == 1.0

    # Focus
    tf._editable.state.focused = True
    tf._on_editable_focus_change(True, FocusSource.KEYBOARD)

    assert tf._anim_indicator_width.target == 2.0

    # Verify ticker scheduled
    tickers = [p.fn for p in nuiitivet_clock.pending() if p.is_interval]
    assert len(tickers) > 0
    ticker = tickers[-1]

    # Step animation
    ticker(0.1)
    assert tf._anim_indicator_width.value > 1.0
    assert tf._anim_indicator_width.value < 2.0


def _theme() -> Theme:
    """A theme whose colours are none of the default light theme's."""
    return Theme(mode="light", extensions=[MaterialThemeData(roles={role: "#204060" for role in ColorRole})])


def _step(clock, dt: float) -> None:
    for pending in clock.pending():
        if pending.is_interval:
            pending.fn(dt)


def test_the_first_frame_keeps_the_theme_colours_the_mount_snapped_to(nuiitivet_mount, nuiitivet_clock):
    """The colours the field was built with before it saw the theme never show."""
    tf = TextField(value="", label="Name")
    nuiitivet_mount(tf, theme=_theme())
    label, indicator = tf._anim_label_color.value, tf._anim_indicator_color.value
    assert label == resolve_color_to_rgba(tf._dense.label_color, theme=Theme.of(tf))

    _step(nuiitivet_clock, 1 / 60)

    assert (tf._anim_label_color.value, tf._anim_indicator_color.value) == (label, indicator)


def test_a_field_removed_mid_focus_comes_back_settled(nuiitivet_mount, nuiitivet_clock):
    """Mounted again, the field shows the label and colours of its state, with nothing in flight."""
    text = State("")
    tf = TextField(text, label="Name", style=TextFieldStyle.outlined())
    host = nuiitivet_mount(Column([tf]), theme=_theme())
    host.layout(300, 100)
    tf._editable.state.focused = True
    tf._on_editable_focus_change(True, FocusSource.KEYBOARD)
    _step(nuiitivet_clock, 0.05)
    assert 0.0 < tf._label_progress.value < 1.0

    column = host.widget
    column.remove_child(tf)
    tf._editable.state.focused = False
    tf._on_editable_focus_change(False, FocusSource.KEYBOARD)
    text.value = "abc"
    column.add_child(tf)

    theme = Theme.of(tf)
    style = tf._dense
    assert tf.value == "abc"
    assert tf._label_progress.value == 1.0
    assert tf._anim_label_color.value == resolve_color_to_rgba(style.label_color, theme=theme)
    assert tf._anim_indicator_color.value == resolve_color_to_rgba(style.indicator_color, theme=theme)
    assert tf._anim_indicator_width.value == style.indicator_width
    _step(nuiitivet_clock, 1 / 60)
    assert [p for p in nuiitivet_clock.pending() if p.is_interval] == []
