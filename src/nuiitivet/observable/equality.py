"""How a State decides that a new value is a change."""

from __future__ import annotations

import functools
import warnings
from typing import Any, Callable, Optional, TypeVar

from .protocols import CompareFunc

T = TypeVar("T")
_F = TypeVar("_F", bound=Callable[..., Any])


def same_object(a: object, b: object) -> bool:
    """Whether ``a`` and ``b`` are one object; pass it as ``compare=``.

    For a value whose ``==`` does not return a ``bool``, such as a numpy array
    or a pandas DataFrame. ``__eq__`` is never called. Any other object is a
    change, even with equal contents, so mutating the held object in place and
    writing it back notifies nobody.
    """
    return a is b


def values_equal(compare: Optional[CompareFunc[T]], old: T, new: T, subject: Callable[[], str]) -> bool:
    """Whether ``new`` is no change from ``old``, by ``compare`` or else ``==``.

    A failure counts as a change and warns with a ``RuntimeWarning`` that names
    ``subject()``: ``compare`` or ``==`` raising, or ``==`` returning something
    other than a ``bool``. ``subject`` is called only to warn.
    """
    if compare is not None:
        try:
            return bool(compare(old, new))
        except Exception as exc:
            warnings.warn(f"{subject()}: compare raised {exc!r}; treated as a change", RuntimeWarning, stacklevel=3)
            return False
    try:
        result = old == new
    except Exception as exc:
        warnings.warn(f"{subject()}: == raised {exc!r}; treated as a change", RuntimeWarning, stacklevel=3)
        return False
    if isinstance(result, bool):
        return result
    warnings.warn(
        f"{subject()}: == returned {qualified_name(type(result))}, not bool; treated as a change. "
        "Pass compare=, such as nv.same_object.",
        RuntimeWarning,
        stacklevel=3,
    )
    return False


def qualified_name(obj: Any) -> str:
    """``module.qualname`` of a function or a class, for a warning to point at."""
    name = getattr(obj, "__qualname__", None) or type(obj).__qualname__
    module = getattr(obj, "__module__", None)
    return f"{module}.{name}" if module else name


def named_after(wrapper: _F, fn: Callable[..., Any]) -> _F:
    """``wrapper`` carrying the module and the qualified name of ``fn``.

    An operator's closure takes the name of the function the app passed, so a
    warning about the derivation names the app's function.
    """
    functools.update_wrapper(wrapper, fn, assigned=("__module__", "__qualname__"), updated=())
    return wrapper
