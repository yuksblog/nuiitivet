"""No public Material constructor names a parameter by a bare position.

A parameter takes one element, and different elements get separate parameters
named position then element: ``leading_icon``, ``trailing_text``. A bare
``trailing`` takes several elements under one name, so its ``str`` means an icon
name in one widget and text in another. Whether a ``Union`` lists ways to give
one element or several elements stays a review item: no signature tells them
apart.
"""

import inspect
from typing import Callable

import pytest

import nuiitivet.material as nv

BARE_POSITIONS = frozenset({"leading", "trailing"})


def _signature(obj: Callable[..., object]) -> inspect.Signature | None:
    try:
        return inspect.signature(obj)
    except ValueError:
        # A builtin exception type carries no signature to inspect.
        return None


def _public_constructors() -> list[tuple[str, inspect.Signature]]:
    """Return every public class, its factory class methods, and every public function."""
    out: list[tuple[str, inspect.Signature]] = []
    for name in sorted(dir(nv)):
        if name.startswith("_"):
            continue
        obj = getattr(nv, name)
        if inspect.isfunction(obj):
            signature = _signature(obj)
            if signature is not None:
                out.append((name, signature))
            continue
        if not inspect.isclass(obj):
            continue
        signature = _signature(obj)
        if signature is not None:
            out.append((name, signature))
        for attr, raw in vars(obj).items():
            if attr.startswith("_") or not isinstance(raw, (classmethod, staticmethod)):
                continue
            signature = _signature(getattr(obj, attr))
            if signature is not None:
                out.append((f"{name}.{attr}", signature))
    return out


_PUBLIC = _public_constructors()


@pytest.mark.parametrize("name,signature", _PUBLIC, ids=[name for name, _ in _PUBLIC])
def test_public_constructor_names_no_bare_position(name: str, signature: inspect.Signature) -> None:
    bare = BARE_POSITIONS & set(signature.parameters)
    assert not bare, f"{name} takes {sorted(bare)}; name the element too, such as trailing_icon"
