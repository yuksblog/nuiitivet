"""The base of the Material fields built from other widgets."""

from __future__ import annotations

from typing import Optional, Tuple

from nuiitivet.widgeting.widget import ComposableWidget


class ShrinkToFitComposable(ComposableWidget):
    """A widget whose fixed width yields to a narrower maximum, as that of a ``TextField`` does."""

    def preferred_size(self, max_width: Optional[int] = None, max_height: Optional[int] = None) -> Tuple[int, int]:
        """Return the measure of a :class:`ComposableWidget`, never wider than ``max_width``."""
        width, height = super().preferred_size(max_width=max_width, max_height=max_height)
        return (width if max_width is None else min(width, int(max_width)), height)
