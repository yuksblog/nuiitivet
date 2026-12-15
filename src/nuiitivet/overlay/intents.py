"""Standard dialog intent types."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PlainDialogIntent:
    title: str
    message: str


@dataclass(frozen=True, slots=True)
class LoadingDialogIntent:
    message: str = "Loading..."


__all__ = ["PlainDialogIntent", "LoadingDialogIntent"]
