"""Awaitable handle for overlay operations."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Generator
from typing import Any, Generic, Protocol, TypeVar

from nuiitivet.common.logging_once import exception_once

from .result import OverlayDismissReason, OverlayResult

logger = logging.getLogger(__name__)

T = TypeVar("T")


class _OverlayHandleHost(Protocol):
    def _close_entry(self, entry: Any, value: Any = None) -> None: ...

    def _request_dismiss_entry(
        self,
        entry: Any,
        *,
        value: Any = None,
        reason: Any,
    ) -> None: ...


class _Outcome:
    """How one entry ended. Its handles share it; its overlay holds it until it dismisses the entry."""

    __slots__ = ("result", "_future")

    def __init__(self) -> None:
        self.result: OverlayResult[Any] | None = None
        self._future: asyncio.Future[OverlayResult[Any]] | None = None

    def settle(self, result: OverlayResult[Any]) -> bool:
        """Record the result unless one is already recorded; return whether this call did."""
        if self.result is not None:
            return False
        self.result = result
        if self._future is not None and not self._future.done():
            try:
                self._future.set_result(result)
            except Exception:
                # A closed loop raises here; the overlay must still finish removing the entry.
                exception_once(logger, "overlay_outcome_set_result_exc", "Overlay handle future.set_result raised")
        return True

    def future(self) -> asyncio.Future[OverlayResult[Any]]:
        """Return the future an ``await`` on a handle shields, made at the first call.

        ``OverlayHandle.__await__`` is its one caller: a restart reads a made
        future as a caller awaiting the entry, and leaves the entry out of its
        snapshot.
        """
        if self._future is None:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError as exc:
                raise RuntimeError(
                    "Async runtime is not running. "
                    "Awaiting Overlay handles requires the framework async runtime to be active."
                ) from exc
            self._future = loop.create_future()
            if self.result is not None:
                self._future.set_result(self.result)
        return self._future


class OverlayHandle(Generic[T]):
    """What an overlay call returns: the handle of the entry it showed.

    ``await handle`` returns the entry's ``OverlayResult`` once the entry has
    ended. Awaiting needs a running event loop. The result lives with the
    handle: the overlay forgets an entry once it has gone.
    """

    def __init__(self, *, overlay: _OverlayHandleHost, entry: Any) -> None:
        """Bind the handle to an entry. An overlay creates its own handles.

        Args:
            overlay: The overlay that shows the entry.
            entry: The entry this handle closes and awaits.
        """
        self._overlay = overlay
        self._entry = entry
        self._outcome = _Outcome()

    def close(self, value: T | None = None) -> None:
        """Close this entry. It does not ask a ``pop_guard`` in it.

        Args:
            value: The value its result carries.
        """
        self._overlay._close_entry(self._entry, value)

    def request_close(self, value: T | None = None) -> None:
        """Close this entry, unless a ``pop_guard`` in it refuses.

        A refusing guard keeps the entry open and runs its ``on_pop_blocked``.
        With no ``pop_guard`` it behaves like :meth:`close`.

        The guard is read now. Called from a click or key handler, a
        ``can_pop`` derived from a ``State`` the same handler wrote still
        holds its old value: the handler runs in one batch, and derived
        values recompute when it ends. Call :meth:`close` once the handler
        has decided.

        Args:
            value: The value the entry's result carries when it closes.
        """
        self._overlay._request_dismiss_entry(self._entry, value=value, reason=OverlayDismissReason.CLOSED)

    def __await__(self) -> Generator[Any, None, OverlayResult[T]]:
        # Shielded: a cancelled waiter would otherwise cancel the result every other waiter shares.
        future: asyncio.Future[OverlayResult[T]] = asyncio.shield(self._outcome.future())
        return future.__await__()

    def done(self) -> bool:
        """Return whether the entry has ended. Once true, it stays true."""
        return self._outcome.result is not None

    def result(self) -> OverlayResult[T]:
        """Return the result of an entry that has ended, the same one on every call.

        Raises:
            asyncio.InvalidStateError: The entry has not ended.
        """
        result = self._outcome.result
        if result is None:
            raise asyncio.InvalidStateError("The overlay entry has not ended yet.")
        return result


class _DisposedHost:
    """The host of a handle for an overlay that was never shown."""

    def _close_entry(self, entry: Any, value: Any = None) -> None:
        del entry, value

    def _request_dismiss_entry(self, entry: Any, *, value: Any = None, reason: Any) -> None:
        del entry, value, reason


def disposed_handle() -> OverlayHandle[Any]:
    """Return a handle already completed with ``OverlayDismissReason.DISPOSED``.

    ``await`` returns at once with a ``None`` value, ``done()`` is true, and
    ``close()`` does nothing.
    """
    handle: OverlayHandle[Any] = OverlayHandle(overlay=_DisposedHost(), entry=None)
    handle._outcome.settle(OverlayResult(value=None, reason=OverlayDismissReason.DISPOSED))
    return handle
