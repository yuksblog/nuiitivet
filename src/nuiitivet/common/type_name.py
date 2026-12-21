"""The qualified name of a class, which a hot reload keeps while it replaces the class."""

from __future__ import annotations


def type_qualname(tp: type) -> str:
    """Return ``module.QualName`` of ``tp``."""
    return f"{tp.__module__}.{tp.__qualname__}"
