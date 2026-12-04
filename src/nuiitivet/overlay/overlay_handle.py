"""Awaitable handle for overlay operations."""

from __future__ import annotations

import asyncio
from collections.abc import Generator
from typing import Any, Generic, Optional, Protocol, TypeVar

from .result import OverlayResult

T = TypeVar("T")


class _OverlayHandleHost(Protocol):
    def _close_entry(self, entry: Any, value: Any = None) -> None: ...

    def _future_for_entry(self, entry: Any) -> asyncio.Future[OverlayResult[Any]]: ...

    def _get_future_for_entry(self, entry: Any) -> asyncio.Future[OverlayResult[Any]] | None: ...

    def _get_pending_result_for_entry(self, entry: Any) -> OverlayResult[Any] | None: ...

    def _pop_pending_result_for_entry(self, entry: Any) -> OverlayResult[Any] | None: ...

    def _request_dismiss_entry(
        self,
        entry: Any,
        *,
        value: Any = None,
        reason: Any,
    ) -> None: ...


class OverlayHandle(Generic[T]):
    """What an overlay call returns: the handle of the entry it showed.

    ``await handle`` returns the entry's ``OverlayResult`` once the entry has
    ended. Awaiting needs a running event loop.
    """

    def __init__(self, *, overlay: _OverlayHandleHost, entry: Any) -> None:
        """Bind the handle to an entry. An overlay creates its own handles.

        Args:
            overlay: The overlay that shows the entry.
            entry: The entry this handle closes and awaits.
        """
        self._overlay = overlay
        self._entry = entry

    def close(self, value: T | None = None) -> None:
        """Close this entry.

        Args:
            value: The value its result carries.
        """
        self._overlay._close_entry(self._entry, value)

    def request_close(self, value: T | None = None) -> None:
        """Request close, consulting any ``will_pop`` modifier on the entry.

        If a ``will_pop`` callback returns ``False`` (sync or async), the close
        is aborted and the entry stays open. With no ``will_pop`` present this
        behaves like :meth:`close`. Used by the framework for unified dismissal
        paths (Close button, ESC, scrim tap).

        Args:
            value: The value the entry's result carries when it closes.
        """
        from .result import OverlayDismissReason

        self._overlay._request_dismiss_entry(self._entry, value=value, reason=OverlayDismissReason.CLOSED)

    def __await__(self) -> Generator[Any, None, OverlayResult[T]]:
        future: asyncio.Future[OverlayResult[T]] = self._overlay._future_for_entry(self._entry)
        return future.__await__()

    def done(self) -> bool:
        """Return whether the entry has ended.

        On a handle that was never awaited, it is ``False`` again once
        :meth:`result` has returned.
        """
        pending = self._overlay._get_pending_result_for_entry(self._entry)
        if pending is not None:
            return True
        future = self._overlay._get_future_for_entry(self._entry)
        return future is not None and future.done()

    def result(self) -> Optional[OverlayResult[T]]:
        """Return the result of an entry that has ended.

        A handle that was never awaited returns it to the first call only.

        Raises:
            RuntimeError: The handle was never awaited, and the entry has not
                ended or an earlier call took the result.
            asyncio.InvalidStateError: The handle was awaited and the entry
                has not ended.
        """
        pending = self._overlay._pop_pending_result_for_entry(self._entry)
        if pending is not None:
            return pending  # type: ignore[return-value]

        future = self._overlay._get_future_for_entry(self._entry)
        if future is None:
            raise RuntimeError("Result is not available because the handle was never awaited.")
        return future.result()


class _DisposedHost:
    """The host of a handle for an overlay that was never shown."""

    def __init__(self) -> None:
        from .result import OverlayDismissReason

        self._result: OverlayResult[Any] = OverlayResult(value=None, reason=OverlayDismissReason.DISPOSED)

    def _close_entry(self, entry: Any, value: Any = None) -> None:
        del entry, value

    def _future_for_entry(self, entry: Any) -> asyncio.Future[OverlayResult[Any]]:
        del entry
        future: asyncio.Future[OverlayResult[Any]] = asyncio.get_running_loop().create_future()
        future.set_result(self._result)
        return future

    def _get_future_for_entry(self, entry: Any) -> asyncio.Future[OverlayResult[Any]] | None:
        del entry
        return None

    def _get_pending_result_for_entry(self, entry: Any) -> OverlayResult[Any] | None:
        del entry
        return self._result

    def _pop_pending_result_for_entry(self, entry: Any) -> OverlayResult[Any] | None:
        del entry
        return self._result

    def _request_dismiss_entry(self, entry: Any, *, value: Any = None, reason: Any) -> None:
        del entry, value, reason


def disposed_handle() -> OverlayHandle[Any]:
    """Return a handle already completed with ``OverlayDismissReason.DISPOSED``.

    ``await`` returns at once with a ``None`` value, ``done()`` is true, and
    ``close()`` does nothing.
    """
    return OverlayHandle(overlay=_DisposedHost(), entry=None)
