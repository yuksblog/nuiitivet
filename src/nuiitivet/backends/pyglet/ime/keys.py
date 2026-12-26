"""The keys an input method took for itself, told apart by the OS event they share with what it sent."""

from __future__ import annotations

from typing import Callable, Optional

from nuiitivet.input.codes import MOD_SHIFT


class ImeKeys:
    """Tells which key presses of one window are the input method's, not the app's.

    On macOS a key goes to the input method first, and its press follows in the
    same event whether or not the input method used it. One is the input
    method's when its event updated the composition, and an Enter, plain or with
    Shift, also when its event committed text. A key that commits and does more is the app's: the
    Korean input method commits the open syllable on any key and lets it through.

    Where events have no time, every key is the app's.

    Args:
        event_time: Returns the time of the event being handled, or ``None``.
    """

    def __init__(self, event_time: Callable[[], Optional[float]]) -> None:
        self._event_time = event_time
        # The composition as last updated: the text, and the selection inside it.
        self._composition = ("", 0, 0)
        # The events that last updated the composition, brought text, and ran a text command.
        self._updated_at: Optional[float] = None
        self._text_at: Optional[float] = None
        self._command_at: Optional[float] = None
        # The keys now down whose press was the input method's.
        self._taken: set[str] = set()

    def note_composition(self, text: str, start: int, length: int) -> None:
        """Note an update a text input took. An empty ``text`` ends the composition."""
        self._composition = (text, start, length)
        self._updated_at = self._event_time()

    def note_text(self, text: str) -> bool:
        """Note text the OS sent. Returns whether :meth:`takes_press` tells the Enter that committed it."""
        if text == "\r":
            self.note_command()
            return False
        self._text_at = self._event_time()
        return self._text_at is not None

    def note_command(self) -> None:
        """Note a text command, such as a caret move or an Enter: the input method let its key through."""
        self._command_at = self._event_time()

    def erased_all(self, key: str, modifier_keys: int) -> bool:
        """Whether the press of ``key`` erased the last letter of the composition without the OS saying so.

        The macOS Japanese input method sends nothing for that Backspace. Only a
        plain one with the caret after a single letter counts: elsewhere the
        input method may do nothing with the key and keep the composition.
        """
        text, start, length = self._composition
        time = self._event_time()
        return (
            key == "backspace"
            and not modifier_keys
            and (len(text), start, length) == (1, 1, 0)
            and time is not None
            and time not in (self._updated_at, self._command_at)
        )

    def takes_press(self, key: str, modifier_keys: int) -> bool:
        """Whether the press of ``key`` is the input method's."""
        self._taken.discard(key)
        time = self._event_time()
        if time is None or time == self._command_at:
            return False
        confirms = key == "enter" and not modifier_keys & ~MOD_SHIFT and time == self._text_at
        if time != self._updated_at and not confirms:
            return False
        self._taken.add(key)
        return True

    def takes_release(self, key: str) -> bool:
        """Whether the release of ``key`` ends a press the input method took."""
        if key not in self._taken:
            return False
        self._taken.discard(key)
        return True


__all__ = ["ImeKeys"]
