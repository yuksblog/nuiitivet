from __future__ import annotations

import threading
from contextvars import ContextVar
from typing import Any, Optional

_batch_context: ContextVar[Optional[Any]] = ContextVar("batch", default=None)
_tracking_context: ContextVar[Optional[Any]] = ContextVar("tracking", default=None)


class _Constructing(threading.local):
    """The ``SubscriptionOwner`` whose constructor is running on this thread.

    Per thread and not a ``ContextVar``: a task started inside the constructor
    copies the context, and would carry the mark for its whole life.
    """

    owner: Optional[Any] = None


_constructing = _Constructing()
