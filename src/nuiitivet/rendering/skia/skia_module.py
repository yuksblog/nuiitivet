"""Lazy import helper for the optional skia-python dependency."""

from __future__ import annotations

import logging
import sys
from typing import Any, Literal, Optional, overload

from nuiitivet.common.logging_once import debug_once


_logger = logging.getLogger(__name__)

# Only a failed import is remembered: a missing module is searched for on every import.
_import_failed: bool = False


@overload
def get_skia(raise_if_missing: Literal[True]) -> Any: ...


@overload
def get_skia(raise_if_missing: Literal[False] = False) -> Optional[Any]: ...


def get_skia(raise_if_missing: bool = False) -> Optional[Any]:
    """Return the skia module, importing it at the first call.

    The module is the one in ``sys.modules`` at each call: a module put there
    is returned, and one taken out is not returned again.
    """

    global _import_failed

    mod = sys.modules.get("skia")
    if mod is not None:
        return mod

    if not _import_failed:
        try:
            import skia as mod  # type: ignore
        except Exception as e:
            _import_failed = True
            debug_once(
                _logger,
                "skia_module_import_exc",
                "Failed to import skia-python (error=%s)",
                e,
            )
            if raise_if_missing:
                raise RuntimeError("skia-python is required") from e
            return None
        return mod

    if raise_if_missing:
        raise RuntimeError("skia-python is required")
    return None


def _reset_skia_import_state_for_tests() -> None:
    """Forget a failed import, for a test that made the import fail."""

    global _import_failed
    _import_failed = False


__all__ = [
    "get_skia",
]
