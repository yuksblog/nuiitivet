"""State binding on EditableText.

A State passed as ``value`` is the field's value cell, not a source it
mirrors: edits are written back to it, the same as for every other input
widget. A read-only State has nowhere to write, so it displays only.

``on_change`` is the same signal in callback shape: both are announced from one
place, so they can never disagree about what the application saw -- including
across an IME composition, which neither reports until it commits.
"""

from unittest.mock import MagicMock

import pytest

from nuiitivet.observable import State
from nuiitivet.widgets.editable_text import EditableText
from nuiitivet.widgets.input_filter import digits_only
from nuiitivet.input.codes import TEXT_MOTION_LEFT
from nuiitivet.widgets.text_editing import TextEditingValue, TextRange


def _mounted(**kwargs) -> EditableText:
    w = EditableText(**kwargs)
    w.mount(MagicMock())
    return w


@pytest.mark.parametrize("through", ["state", "value"])
def test_text_the_app_rewrites_while_it_is_composed_is_not_there_twice(through: str) -> None:
    obs = State("abc")
    w = _mounted(value=obs)
    w._update_value(w._state_internal.value.copy_with(selection=TextRange(3, 3)))

    def upper(text: str) -> None:
        if through == "state":
            obs.value = text.upper()
        else:
            w.value = text.upper()

    w._on_user_edit = upper
    w._handle_ime_composition("ｋ", 1, 0)
    assert w.value == "ABCＫ"
    w._handle_ime_composition("か", 1, 0)
    assert w.value == "ABCか"
    w._handle_text("蚊")

    assert (w.value, obs.value) == ("ABC蚊", "ABC蚊")


def test_a_write_that_replaces_the_composed_text_ends_the_composition() -> None:
    obs = State("abc")
    w = _mounted(value=obs)
    w._handle_ime_composition("か", 1, 0)

    obs.value = "xyz"

    assert w._state_internal.value == TextEditingValue("xyz", w._state_internal.value.selection)


def test_typing_is_written_back_to_the_state():
    obs = State("ab")
    w = _mounted(value=obs)

    w._handle_text("c")

    assert obs.value == "abc"


def test_a_programmatic_assignment_is_written_back_too():
    obs = State("ab")
    w = _mounted(value=obs)

    w.value = "xyz"

    assert obs.value == "xyz"


def test_a_read_only_source_is_never_written_to():
    source = State("ab")
    w = _mounted(value=source.map(lambda s: s.upper()))

    w._handle_text("!")

    assert w.value == "AB!"
    assert source.value == "ab"


def test_an_external_write_still_reaches_the_widget():
    obs = State("ab")
    w = _mounted(value=obs)

    obs.value = "xy"

    assert w.value == "xy"


def test_a_write_made_while_the_widget_was_away_shows_when_it_comes_back():
    obs = State("ab")
    changes: list[str] = []
    w = _mounted(value=obs, on_change=changes.append)
    w.unmount()

    obs.value = "xy"
    w.mount(MagicMock())

    assert w.value == "xy"
    assert changes == ["xy"]
    obs.value = "xyz"
    assert w.value == "xyz"


def test_the_write_back_loop_terminates():
    obs = State("")
    seen: list[str] = []
    obs.subscribe(seen.append)
    w = _mounted(value=obs)

    w._handle_text("a")

    # One write out, one delivery back, and the delivery is a no-op because the
    # text it carries already matches.
    assert seen == ["a"]
    assert w.value == "a"


def test_an_external_write_keeps_the_caret_instead_of_moving_it_to_the_end():
    """Normalizing on write-back must not send the caret to the end."""
    obs = State("")
    # Upper-case whatever the field writes, as an app-side normalization would.
    obs.subscribe(lambda text: setattr(obs, "value", text.upper()))
    w = _mounted(value=obs)

    w._handle_text("a")
    w._handle_text("b")
    # Move into the middle of the text, then type there.
    w._state_internal.value = w._state_internal.value.copy_with(selection=TextRange(1, 1))
    w._handle_text("c")

    assert obs.value == "ACB"
    assert w.value == "ACB"
    assert w._state_internal.value.selection == TextRange(2, 2)


def test_a_caret_past_the_end_of_a_shorter_text_is_clamped():
    obs = State("abcdef")
    w = _mounted(value=obs)
    w._state_internal.value = w._state_internal.value.copy_with(selection=TextRange(6, 6))

    obs.value = "ab"

    assert w._state_internal.value.selection == TextRange(2, 2)


def test_nothing_is_written_back_while_an_ime_composition_is_active():
    """A half-converted composition is not a value the application should see."""
    obs = State("")
    w = _mounted(value=obs)

    w._handle_ime_composition("にほんご", 4, 0)

    assert w.value == "にほんご"
    assert obs.value == ""


def test_the_committed_composition_is_written_back():
    obs = State("")
    w = _mounted(value=obs)

    w._handle_ime_composition("にほんご", 4, 0)
    w._handle_ime_composition("日本語", 3, 0)
    w._handle_text("日本語")  # commit

    assert obs.value == "日本語"


def test_an_input_filter_runs_before_the_write_back():
    obs = State("")
    w = _mounted(value=obs, input_filter=digits_only())

    w._handle_text("1")
    w._handle_text("a")
    w._handle_text("2")

    # The State never sees the rejected character, not even transiently.
    assert obs.value == "12"
    assert w.value == "12"


def test_a_failing_write_back_does_not_break_the_field():
    class _Hostile(State[str]):
        @property  # type: ignore[misc]
        def value(self) -> str:
            return ""

        @value.setter
        def value(self, _v: str) -> None:
            raise RuntimeError("nope")

    w = _mounted(value=_Hostile(""))

    w._handle_text("a")

    assert w.value == "a"


def test_an_unbound_field_still_edits():
    w = _mounted(value="ab")

    w._handle_text("c")

    assert w.value == "abc"


# ---------------------------------------------------------------------------
# on_change and the State are one signal
# ---------------------------------------------------------------------------


def _announced(**kwargs):
    """Return (State, on_change log) for a field bound to both."""
    obs = State("")
    seen: list[str] = []
    w = _mounted(value=obs, on_change=seen.append, **kwargs)
    return w, obs, seen


def test_on_change_and_the_state_agree_while_typing():
    w, obs, seen = _announced()

    for ch in "ab":
        w._handle_text(ch)

    assert seen == ["a", "ab"]
    assert obs.value == "ab"


def test_on_change_is_silent_during_an_ime_composition():
    """The provisional text reaches neither the State nor the callback."""
    w, obs, seen = _announced()

    w._handle_ime_composition("にほんご", 4, 0)

    assert seen == []
    assert obs.value == ""
    assert w.value == "にほんご"  # shown, but not announced


def test_a_committed_composition_is_announced_once_to_both():
    w, obs, seen = _announced()

    w._handle_ime_composition("にほんご", 4, 0)
    w._handle_ime_composition("日本語", 3, 0)
    w._handle_text("日本語")  # commit

    assert seen == ["日本語"]
    assert obs.value == "日本語"


def test_a_commit_that_leaves_the_text_alone_is_still_announced():
    """Confirming a one-character candidate clears the composing range only.

    The text does not change at that moment, but it is the moment the
    application first learns of it, so both shapes have to report it.
    """
    w, obs, seen = _announced()

    w._handle_ime_composition("か", 1, 0)
    assert seen == []

    w._handle_text("か")  # confirm, same text

    assert seen == ["か"]
    assert obs.value == "か"


def test_a_caret_move_announces_nothing():
    w, obs, seen = _announced()
    w._handle_text("ab")
    seen.clear()

    w._handle_text_motion(TEXT_MOTION_LEFT)

    assert seen == []


def test_a_programmatic_assignment_is_announced_to_both():
    w, obs, seen = _announced()

    w.value = "loaded"

    assert seen == ["loaded"]
    assert obs.value == "loaded"


def test_an_unbound_field_still_announces_to_on_change():
    """With no State to bind, the callback is the only way to observe."""
    seen: list[str] = []
    w = _mounted(value="", on_change=seen.append)

    w._handle_text("x")

    assert seen == ["x"]
