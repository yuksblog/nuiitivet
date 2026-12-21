"""Material 3 dynamic color scheme variants and color specs."""

from __future__ import annotations

from enum import Enum
from typing import Iterable, Literal, Union

SchemeVariantName = Literal[
    "monochrome",
    "neutral",
    "tonal_spot",
    "vibrant",
    "expressive",
    "fidelity",
    "content",
    "rainbow",
    "fruit_salad",
]
"""A scheme variant, by name."""

SchemeSpecName = Literal["2021", "2025"]
"""A color spec, by name."""


class SchemeVariant(Enum):
    """Algorithm used to derive a tonal palette from a seed color.

    A theme accepts a member or its value, such as ``"tonal_spot"``. From
    either one: :meth:`of`.
    """

    MONOCHROME = "monochrome"
    NEUTRAL = "neutral"
    TONAL_SPOT = "tonal_spot"
    VIBRANT = "vibrant"
    EXPRESSIVE = "expressive"
    FIDELITY = "fidelity"
    CONTENT = "content"
    RAINBOW = "rainbow"
    FRUIT_SALAD = "fruit_salad"

    @classmethod
    def of(cls, value: "SchemeVariantLike") -> "SchemeVariant":
        """Return ``value`` as a :class:`SchemeVariant`.

        Args:
            value: A scheme variant or the name of one.

        Raises:
            ValueError: If ``value`` names no scheme variant.
        """
        try:
            return cls(value)
        except ValueError:
            raise ValueError(f"Unknown scheme variant {value!r}; expected {_names(cls)} or a SchemeVariant") from None


class SchemeSpec(Enum):
    """Edition of the Material 3 color spec a palette follows.

    ``SPEC_2025`` is the Material 3 Expressive edition. It works only with the
    variants ``"tonal_spot"``, ``"neutral"``, ``"vibrant"`` and
    ``"expressive"``. ``SPEC_2021`` works with every variant.

    A theme accepts a member or its value, ``"2021"`` or ``"2025"``. From
    either one: :meth:`of`.
    """

    SPEC_2021 = "2021"
    SPEC_2025 = "2025"

    @classmethod
    def of(cls, value: "SchemeSpecLike") -> "SchemeSpec":
        """Return ``value`` as a :class:`SchemeSpec`.

        Args:
            value: A color spec or the name of one.

        Raises:
            ValueError: If ``value`` names no color spec.
        """
        try:
            return cls(value)
        except ValueError:
            raise ValueError(f"Unknown color spec {value!r}; expected {_names(cls)} or a SchemeSpec") from None


def _names(members: Iterable[Enum]) -> str:
    return ", ".join(repr(member.value) for member in members)


SchemeVariantLike = Union[SchemeVariant, SchemeVariantName]
"""A :class:`SchemeVariant` or the name of one."""

SchemeSpecLike = Union[SchemeSpec, SchemeSpecName]
"""A :class:`SchemeSpec` or the name of one."""

#: Variant used by Material 3 when none is specified.
DEFAULT_VARIANT = SchemeVariant.TONAL_SPOT

#: Color spec used when none is specified.
DEFAULT_SPEC = SchemeSpec.SPEC_2021

#: Variants the 2025 color spec defines.
SPEC_2025_VARIANTS = (
    SchemeVariant.TONAL_SPOT,
    SchemeVariant.NEUTRAL,
    SchemeVariant.VIBRANT,
    SchemeVariant.EXPRESSIVE,
)


def check_spec_variant(spec: SchemeSpec, variant: SchemeVariant) -> None:
    """Raise when ``spec`` does not define ``variant``.

    Args:
        spec: The color spec.
        variant: The scheme variant to look up in it.

    Raises:
        ValueError: If ``spec`` does not define ``variant``.
    """
    if spec is SchemeSpec.SPEC_2025 and variant not in SPEC_2025_VARIANTS:
        raise ValueError(
            f"The {spec.value} color spec does not define the {variant.value!r} variant;"
            f" it defines only {_names(SPEC_2025_VARIANTS)}"
        )


#: Contrast level used by Material 3 when none is specified.
DEFAULT_CONTRAST_LEVEL = 0.0

#: Bounds accepted for a contrast level.
MIN_CONTRAST_LEVEL = -1.0
MAX_CONTRAST_LEVEL = 1.0


__all__ = [
    "SchemeSpec",
    "SchemeSpecLike",
    "SchemeSpecName",
    "SchemeVariant",
    "SchemeVariantLike",
    "SchemeVariantName",
    "DEFAULT_SPEC",
    "DEFAULT_VARIANT",
    "DEFAULT_CONTRAST_LEVEL",
    "MIN_CONTRAST_LEVEL",
    "MAX_CONTRAST_LEVEL",
    "SPEC_2025_VARIANTS",
    "check_spec_variant",
]
