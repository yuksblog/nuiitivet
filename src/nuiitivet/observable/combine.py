from __future__ import annotations

from typing import Any, Callable, Optional, Sequence

from .computed import ComputedState
from .equality import named_after
from .protocols import CompareFunc, ReadOnlyStateProtocol


class CombineBuilder:
    """Builder for combining multiple States."""

    def __init__(self, *states: ReadOnlyStateProtocol[Any]):
        self._states: Sequence[ReadOnlyStateProtocol[Any]] = states

    def compute(
        self,
        fn: Callable[..., Any],
        *,
        compare: Optional[CompareFunc[Any]] = None,
        dispatch: Optional[bool] = None,
    ) -> ComputedState[Any]:
        """Derive a State from every source.

        Args:
            fn: Computes the value from the sources' values, in order.
            compare: ``compare(old, new)`` returning whether two results of
                ``fn`` are equal; an equal result notifies nobody. ``==`` when
                omitted.
            dispatch: Whether a change from another thread is delivered on
                the UI thread. Omitted, it is ``True`` unless every source
                opted out, since one source that expects marshalling is
                enough to need it.
        """
        def compute_fn() -> Any:
            values = [obs.value for obs in self._states]
            return fn(*values)

        if dispatch is None:
            dispatch = any(getattr(obs, "_dispatch_to_ui", True) for obs in self._states)
        return ComputedState(named_after(compute_fn, fn), dispatch=dispatch, compare=compare)


def combine(*states: ReadOnlyStateProtocol[Any]) -> CombineBuilder:
    """Combine several States; ``.compute(fn)`` derives a State from their values.

    ``fn`` receives the values in the order the States are passed.
    ``price.combine(quantity)`` is the same as ``combine(price, quantity)``.
    """
    return CombineBuilder(*states)
