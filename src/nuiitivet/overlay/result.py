"""Overlay result semantics."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Generic, Optional, TypeVar


class OverlayDismissReason(str, Enum):
    """How an overlay entry ended.

    Attributes:
        CLOSED: ``close()`` was called, or a back action such as Esc closed it.
        OUTSIDE_TAP: The user tapped outside it.
        TIMEOUT: Its ``timeout`` elapsed.
        DISPOSED: It was removed without a close.
    """

    CLOSED = "closed"
    OUTSIDE_TAP = "outside_tap"
    TIMEOUT = "timeout"
    DISPOSED = "disposed"


T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class OverlayResult(Generic[T]):
    """What awaiting an overlay call returns once its entry has ended.

    Attributes:
        value: The value the entry was closed with, or ``None``.
        reason: How the entry ended.
    """

    value: Optional[T]
    reason: OverlayDismissReason
