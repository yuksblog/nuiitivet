"""Material Design theme system."""

from __future__ import annotations

from .color_role import ColorRole
from .form_factor import FormFactor, FormFactorLike
from .theme_data import MaterialThemeData
from .material_theme import MaterialThemeFactory
from .scheme_variant import (
    DEFAULT_CONTRAST_LEVEL,
    DEFAULT_SPEC,
    DEFAULT_VARIANT,
    SchemeSpec,
    SchemeSpecLike,
    SchemeVariant,
    SchemeVariantLike,
)

__all__ = [
    "ColorRole",
    "FormFactor",
    "FormFactorLike",
    "MaterialThemeData",
    "MaterialThemeFactory",
    "SchemeSpec",
    "SchemeSpecLike",
    "SchemeVariant",
    "SchemeVariantLike",
    "DEFAULT_SPEC",
    "DEFAULT_VARIANT",
    "DEFAULT_CONTRAST_LEVEL",
]
