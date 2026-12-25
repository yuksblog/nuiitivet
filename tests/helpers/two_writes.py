"""A handler that writes two States, and what a derivation over both told its subscriber."""

from __future__ import annotations

from nuiitivet.observable import State


class TwoWrites:
    """Two States, a ``ComputedState`` over both, and the values its subscriber received.

    Each write adds 1 to the first State and 10 to the second, so a handler
    run once inside one batch leaves ``received == [11]``. Outside a batch
    the subscriber also receives the in-between ``1``.
    """

    def __init__(self) -> None:
        self.first = State(0)
        self.second = State(0)
        self.total = self.first.combine(self.second).compute(lambda a, b: a + b)
        self.received: list[int] = []
        self._subscription = self.total.subscribe(self._receive)

    def _receive(self, value: int) -> None:
        self.received.append(value)

    def write(self, *_args: object) -> None:
        """Write both States; usable as any handler that returns nothing."""
        self.first.value += 1
        self.second.value += 10

    def take(self, *_args: object) -> bool:
        """Write both States and report the event handled."""
        self.write()
        return True
