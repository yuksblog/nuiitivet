"""The font path for the Skia backend: typefaces, text measures and text blobs."""

from __future__ import annotations

import functools
import os
import hashlib
import logging
import locale
import sys
import weakref
from typing import Callable, Mapping, Optional, Tuple

from nuiitivet.common.logging_once import debug_once, exception_once

from .skia_module import get_skia

logger = logging.getLogger(__name__)

# Simple typeface cache to avoid repeated disk/API calls
_TYPEFACE_CACHE: dict = {}

# Caches for direct typeface loading APIs.
_TYPEFACE_DIRECT_CACHE: dict = {}

_TYPEFACE_ID_REGISTRY: "weakref.WeakValueDictionary[int, object]" = weakref.WeakValueDictionary()

# User defined default font family
_USER_DEFAULT_FONT_FAMILY: Optional[str] = None

# Resolved fallback list, computed once per process (the UI language cannot
# change while the process runs) and rebuilt only by set_default_font_family().
_DEFAULT_FALLBACKS_CACHE: Optional[Tuple[str, ...]] = None

# Registry mapping custom family names to font file paths (populated by register_font)
_FONT_REGISTRY: dict[str, str] = {}

# Default font weight (MD3 "Regular"). Used when a caller does not request one.
_DEFAULT_WEIGHT = 400


def _make_font_style(skia, weight: int):
    """Build a ``skia.FontStyle`` for the given weight (upright, normal width).

    Falls back to a default ``FontStyle`` when the weighted constructor is
    unavailable for any reason.
    """
    try:
        return skia.FontStyle(
            int(weight),
            skia.FontStyle.kNormal_Width,
            skia.FontStyle.kUpright_Slant,
        )
    except Exception:
        return skia.FontStyle()


def set_default_font_family(family_name: Optional[str]) -> None:
    """Set the process-wide default font family.

    This font will be prioritized over locale-based defaults.
    Pass None to reset to automatic locale detection.
    """
    global _USER_DEFAULT_FONT_FAMILY, _DEFAULT_FALLBACKS_CACHE
    _USER_DEFAULT_FONT_FAMILY = family_name
    _DEFAULT_FALLBACKS_CACHE = None


def register_font(path: str, family_name: str) -> None:
    """Register a font file under a custom family name.

    Call this at application startup before any rendering. Once registered,
    the family name can be used wherever a font family is accepted (e.g.
    ``TextStyle(font_family=...)``, ``IconStyle(custom_font_family=...)``).

    Fonts are loaded lazily on first use and cached for subsequent calls. A
    relative path is resolved against the working directory at that use.

    Args:
        path: Absolute or relative path to a ``.ttf`` or ``.otf`` font file.
        family_name: The name to associate with this font.
    """
    _FONT_REGISTRY[family_name] = path


def _detect_ui_language() -> Optional[str]:
    """Lowercase ISO 639 language code of the user's UI language, or None."""
    if sys.platform == "win32":
        # The C locale often stays "C" on Windows; the UI language is the
        # reliable signal for which scripts the user reads.
        try:
            import ctypes

            langid = int(ctypes.windll.kernel32.GetUserDefaultUILanguage())  # type: ignore[attr-defined]
            name = locale.windows_locale.get(langid)
            if name:
                return name.split("_")[0].lower()
        except Exception:
            pass
        return None

    # Read the LANG-family variables directly: locale.getlocale() only
    # reflects them after a process-global setlocale() call, which a library
    # must not make.
    for var in ("LC_ALL", "LC_CTYPE", "LANG"):
        value = os.environ.get(var)
        if not value:
            continue
        lang = value.split(".")[0].split("_")[0].lower()
        if lang in ("c", "posix"):
            continue
        return lang
    return None


def _platform_font_fallbacks(prefer_cjk: bool) -> Tuple[str, ...]:
    """Font fallback list for the current platform.

    Ranked by weight coverage: families with a true Medium (500) face come
    first so label roles resolve exactly; 400/700-only families are last
    resorts. The ranking matters most on macOS, where CoreText rounds a
    missing 500 *up* to Bold — its head must therefore be weight-complete
    and always present. DirectWrite and fontconfig round 500 *down* to
    Regular, so the Windows and Linux tails merely lose the Medium/Regular
    distinction instead of turning bold.
    """
    if sys.platform == "darwin":
        western = (
            ".AppleSystemUIFont",  # full weight axis, always present
            "Helvetica Neue",  # has a true Medium (600 undershoots to 500)
            "Arial",  # 400/700 only: 500 turns Bold
        )
        cjk = (
            "Hiragino Sans",  # W0-W9, always present
            "Hiragino Kaku Gothic ProN",  # 400/700 only: 500 turns Bold
        )
    elif sys.platform == "win32":
        western = (
            "Segoe UI Variable",  # Windows 11: variable weight axis
            "Segoe UI",  # no Medium face; 500 rounds down to Regular
            "Arial",
        )
        cjk = (
            "Yu Gothic",  # has a true Medium (unlike Yu Gothic UI)
            "Yu Gothic UI",
            "Meiryo",
            "MS Gothic",
        )
    else:
        western = (
            "Noto Sans",  # has a Medium face when fully installed
            "Liberation Sans",
            "DejaVu Sans",
        )
        cjk = (
            "Noto Sans CJK JP",
            "Noto Sans JP",
        )

    # Non-CJK locales still get the CJK tail so CJK text avoids tofu.
    return cjk + western if prefer_cjk else western + cjk


def get_default_font_fallbacks() -> Tuple[str, ...]:
    """Get the default font fallback list for this platform and UI language.

    The list is computed once and kept until :func:`set_default_font_family`
    is called; calling this per measure/paint is free.
    """
    global _DEFAULT_FALLBACKS_CACHE
    if _DEFAULT_FALLBACKS_CACHE is None:
        fallbacks = _platform_font_fallbacks(prefer_cjk=_detect_ui_language() == "ja")
        if _USER_DEFAULT_FONT_FAMILY:
            fallbacks = (_USER_DEFAULT_FONT_FAMILY,) + fallbacks
        _DEFAULT_FALLBACKS_CACHE = fallbacks
    return _DEFAULT_FALLBACKS_CACHE


def _register_typeface(typeface: object) -> int:
    tf_id = id(typeface)
    try:
        _TYPEFACE_ID_REGISTRY[tf_id] = typeface
    except Exception:
        # Best-effort only.
        pass
    return tf_id


def _glyph_count(font: object, text: str) -> int:
    """Return the number of glyphs ``text`` shapes to (falls back to char count)."""
    text_to_glyphs = getattr(font, "textToGlyphs", None)
    if callable(text_to_glyphs):
        try:
            return len(text_to_glyphs(str(text)))
        except Exception:
            pass
    return len(str(text))


@functools.lru_cache(maxsize=65536)
def _measure_text_width_cached(typeface_id: int, size: float, text: str, tracking: float = 0.0) -> float:
    typeface = _TYPEFACE_ID_REGISTRY.get(typeface_id)
    if typeface is None:
        return 0.0

    font = make_font(typeface, size)
    if font is None:
        return 0.0

    base = _measure_text_advance(font, text)
    if tracking:
        base += float(tracking) * _glyph_count(font, text)
    return base


def _measure_text_advance(font: object, text: str) -> float:
    """Advance width of ``text`` without tracking (uses the fastest API available)."""
    measure = getattr(font, "measureText", None)
    if callable(measure):
        try:
            return float(measure(text))
        except Exception:
            exception_once(logger, "skia_font_measuretext_exc", "skia.Font.measureText failed")
            return 0.0

    # Fallback: sum per-glyph advances.
    # Do not use TextBlob.bounds() here; it can be overly conservative and
    # is not equivalent to advance width on some bindings.
    text_to_glyphs = getattr(font, "textToGlyphs", None)
    get_widths = getattr(font, "getWidths", None)
    if callable(text_to_glyphs) and callable(get_widths):
        try:
            glyphs = text_to_glyphs(str(text))
            widths = get_widths(glyphs)
            return float(sum(float(w) for w in widths))
        except Exception:
            exception_once(logger, "skia_font_getwidths_exc", "skia.Font.getWidths failed")
            return 0.0

    get_widths_bounds = getattr(font, "getWidthsBounds", None)
    if callable(text_to_glyphs) and callable(get_widths_bounds):
        try:
            glyphs = text_to_glyphs(str(text))
            widths, _bounds = get_widths_bounds(glyphs)
            return float(sum(float(w) for w in widths))
        except Exception:
            exception_once(logger, "skia_font_getwidthsbounds_exc", "skia.Font.getWidthsBounds failed")
            return 0.0

    return 0.0


@functools.lru_cache(maxsize=65536)
def _measure_text_ink_bounds_cached(
    typeface_id: int, size: float, text: str, tracking: float = 0.0
) -> Tuple[float, float, float, float]:
    """Measure tight ink bounds as (left, top, right, bottom)."""

    typeface = _TYPEFACE_ID_REGISTRY.get(typeface_id)
    if typeface is None:
        return (0.0, 0.0, 0.0, 0.0)

    font = make_font(typeface, size)
    if font is None:
        return (0.0, 0.0, 0.0, 0.0)

    text_value = str(text)
    if not text_value:
        return (0.0, 0.0, 0.0, 0.0)

    text_to_glyphs = getattr(font, "textToGlyphs", None)
    get_widths_bounds = getattr(font, "getWidthsBounds", None)
    if callable(text_to_glyphs) and callable(get_widths_bounds):
        try:
            glyphs = text_to_glyphs(text_value)
            widths, bounds = get_widths_bounds(glyphs)

            x = 0.0
            have = False
            left = top = right = bottom = 0.0
            for w, b in zip(widths, bounds):
                left_i = float(getattr(b, "left")()) + x
                top_i = float(getattr(b, "top")())
                right_i = float(getattr(b, "right")()) + x
                bottom_i = float(getattr(b, "bottom")())
                if not have:
                    left, top, right, bottom = left_i, top_i, right_i, bottom_i
                    have = True
                else:
                    left = min(left, left_i)
                    top = min(top, top_i)
                    right = max(right, right_i)
                    bottom = max(bottom, bottom_i)
                x += float(w) + float(tracking)

            if have:
                return (left, top, right, bottom)
        except Exception:
            exception_once(logger, "skia_font_ink_bounds_exc", "Failed to measure text ink bounds")

    # Last-resort fallback: return an advance-only box.
    adv_w = float(measure_text_width(typeface, size, text_value, tracking))
    return (0.0, 0.0, adv_w, float(size))


def measure_text_ink_bounds(
    typeface: Optional[object], size: float, text: str, tracking: float = 0.0
) -> Tuple[float, float, float, float]:
    """Measure tight ink bounds as (left, top, right, bottom) with an LRU cache.

    ``tracking`` (letter-spacing px) widens the inter-glyph advances so the
    reported right edge matches the tracked paint path.

    The cache keys the typeface by its id: pass one that lives until the
    process ends, such as one :func:`get_typeface` returns.
    """

    if typeface is None:
        return (0.0, 0.0, 0.0, 0.0)

    tf_id = _register_typeface(typeface)
    size_key = round(float(size), 3)
    tracking_key = round(float(tracking), 3)
    return _measure_text_ink_bounds_cached(tf_id, size_key, str(text), tracking_key)


def measure_text_width(
    typeface: Optional[object], size: float, text: str, tracking: float = 0.0
) -> float:
    """Measure advance width with a process-wide LRU cache.

    ``tracking`` (letter-spacing px, may be negative) is added once per glyph so
    measurement stays consistent with the tracked paint path.

    The cache keys the typeface by its id: pass one that lives until the
    process ends, such as one :func:`get_typeface` returns.
    """

    if typeface is None:
        return 0.0

    tf_id = _register_typeface(typeface)
    # Avoid unbounded key growth due to float representation noise.
    size_key = round(float(size), 3)
    tracking_key = round(float(tracking), 3)
    return _measure_text_width_cached(tf_id, size_key, str(text), tracking_key)


def get_typeface(
    candidate_files: Optional[Tuple[str, ...]] = None,
    family_candidates: Optional[Tuple[str, ...]] = None,
    pkg_font_dir: Optional[str] = None,
    fallback_to_default: bool = True,
    weight: int = _DEFAULT_WEIGHT,
):
    """Load a skia.Typeface from paths or family names (cached).

    ``weight`` (100-900) is threaded into system font matching so roles that
    differ only in weight resolve to distinct faces. When the requested weight
    is unavailable the platform font manager selects the nearest available one.
    File-loaded typefaces are static faces and are returned as-is.

    The typeface returned stays alive until the process ends: the measures
    key it by its id. A caller that keeps it in a cache of its own registers
    the cache's clearer with :func:`register_typeface_cache_clearer`.
    """
    skia = get_skia(raise_if_missing=False)
    if skia is None:
        return None

    weight = int(weight)
    key = (
        tuple(candidate_files) if candidate_files is not None else None,
        tuple(family_candidates) if family_candidates is not None else None,
        pkg_font_dir,
        bool(fallback_to_default),
        weight,
    )
    if key in _TYPEFACE_CACHE:
        return _TYPEFACE_CACHE[key]

    font_style = _make_font_style(skia, weight)

    typeface = None

    if candidate_files:
        for fp in candidate_files:
            path = fp
            if not os.path.isabs(path) and pkg_font_dir:
                path = os.path.join(pkg_font_dir, path)

            try:
                if path and isinstance(path, str) and os.path.isfile(path):
                    try:
                        typeface = skia.Typeface.MakeFromFile(path)
                    except Exception:
                        try:
                            data = skia.Data.MakeFromFileName(path)
                            if data is not None:
                                typeface = skia.Typeface.MakeFromData(data)
                        except Exception:
                            exception_once(
                                logger,
                                "get_typeface_makefromfile_fallback_exc",
                                "Failed to load typeface via MakeFromFile and fallback Data.MakeFromFileName",
                            )
                            typeface = None
                    if typeface is not None:
                        _TYPEFACE_CACHE[key] = typeface
                        return typeface
            except Exception:
                exception_once(
                    logger,
                    "get_typeface_candidate_file_exc",
                    "Unexpected error while scanning candidate font files",
                )
                continue

    # Check user-registered fonts before system font matching.
    if family_candidates:
        for family in family_candidates:
            registered_path = _FONT_REGISTRY.get(family)
            if registered_path is not None:
                try:
                    tf = typeface_from_file(registered_path)
                    if tf is not None:
                        _TYPEFACE_CACHE[key] = tf
                        return tf
                except Exception:
                    exception_once(
                        logger,
                        "get_typeface_registry_exc",
                        "typeface_from_file failed for registered font (family=%s)",
                        family,
                    )

    try:
        font_mgr = skia.FontMgr.RefDefault()
    except Exception:
        exception_once(logger, "skia_fontmgr_refdefault_exc", "skia.FontMgr.RefDefault failed")
        font_mgr = None

    if font_mgr is not None and family_candidates:
        try:
            for family in family_candidates:
                try:
                    typeface = font_mgr.matchFamilyStyle(family, font_style)
                except Exception:
                    try:
                        typeface = skia.Typeface.MakeFromName(family, font_style)
                    except Exception:
                        exception_once(
                            logger,
                            "get_typeface_makefromname_fallback_exc",
                            "skia.Typeface.MakeFromName raised (family=%s)",
                            family,
                        )
                        typeface = None
                if typeface is not None:
                    _TYPEFACE_CACHE[key] = typeface
                    return typeface
        except Exception:
            exception_once(logger, "get_typeface_matchfamily_exc", "Unexpected error while matching family candidates")

    if family_candidates:
        for family in family_candidates:
            try:
                typeface = skia.Typeface.MakeFromName(family, font_style)
                if typeface is not None:
                    _TYPEFACE_CACHE[key] = typeface
                    return typeface
            except Exception:
                exception_once(
                    logger,
                    "get_typeface_makefromname_exc",
                    "skia.Typeface.MakeFromName raised (family=%s)",
                    family,
                )
                continue

    if fallback_to_default:
        try:
            font_mgr = skia.FontMgr.RefDefault()
        except Exception:
            exception_once(
                logger,
                "skia_fontmgr_refdefault_fallback_exc",
                "skia.FontMgr.RefDefault failed (fallback_to_default)",
            )
            font_mgr = None

        if font_mgr is not None:
            fam_name = None
            try:
                if hasattr(font_mgr, "getFamilyCount"):
                    count = font_mgr.getFamilyCount()
                    if count and count > 0 and hasattr(font_mgr, "getFamilyName"):
                        fam_name = font_mgr.getFamilyName(0)
                elif hasattr(font_mgr, "countFamilies"):
                    count = font_mgr.countFamilies()
                    if count and count > 0 and hasattr(font_mgr, "getFamilyName"):
                        fam_name = font_mgr.getFamilyName(0)
            except Exception:
                exception_once(logger, "skia_fontmgr_getfamily_exc", "skia.FontMgr getFamilyCount/getFamilyName failed")
                fam_name = None

            if fam_name:
                try:
                    typeface = font_mgr.matchFamilyStyle(fam_name, font_style)
                    if typeface is not None:
                        _TYPEFACE_CACHE[key] = typeface
                        return typeface
                except Exception:
                    exception_once(logger, "skia_fontmgr_matchfamilystyle_exc", "skia.FontMgr.matchFamilyStyle failed")

    _TYPEFACE_CACHE[key] = None
    return None


def registered_typeface(family: str) -> Optional[object]:
    """The typeface of a family registered with :func:`register_font`, or ``None``.

    ``None`` too when the family is not registered or its file does not load;
    no installed font stands in for it.
    """
    path = _FONT_REGISTRY.get(family)
    if path is None:
        return None
    try:
        return typeface_from_file(path)
    except Exception:
        exception_once(
            logger, "registered_typeface_exc", "typeface_from_file failed for registered font (family=%s)", family
        )
        return None


def _cache_key_for_file(path: str) -> tuple[str, str]:
    return ("file", os.path.abspath(path))


def _cache_key_for_bytes(data: bytes) -> tuple[str, str, int]:
    digest = hashlib.sha256(data).hexdigest()
    return ("bytes", digest, len(data))


def _data_from_bytes(data: bytes):
    skia = get_skia(raise_if_missing=True)

    data_cls = getattr(skia, "Data", None)
    if data_cls is None:
        debug_once(logger, "skia_data_missing", "skia.Data is missing")
        return None

    maker = getattr(data_cls, "MakeFromBytes", None)
    if callable(maker):
        try:
            return maker(data)
        except Exception:
            exception_once(logger, "skia_data_makefrombytes_exc", "skia.Data.MakeFromBytes failed")

    debug_once(
        logger,
        "skia_data_makefrombytes_fallback",
        "skia.Data.MakeFromBytes unavailable; falling back to MakeWithCopy",
    )
    maker_copy = getattr(data_cls, "MakeWithCopy", None)
    if callable(maker_copy):
        try:
            return maker_copy(data)
        except Exception:
            exception_once(logger, "skia_data_makewithcopy_exc", "skia.Data.MakeWithCopy failed")
            return None

    debug_once(logger, "skia_data_makewithcopy_missing", "skia.Data.MakeWithCopy is missing")
    return None


def typeface_from_bytes(data: bytes) -> Optional[object]:
    """Create a typeface from raw font bytes.

    - Returns None on load failure.
    - Raises RuntimeError when skia is not installed (fail fast).

    The typeface returned stays alive until the process ends. A caller that
    keeps it in a cache of its own registers the cache's clearer with
    :func:`register_typeface_cache_clearer`.
    """

    key = _cache_key_for_bytes(data)
    if key in _TYPEFACE_DIRECT_CACHE:
        return _TYPEFACE_DIRECT_CACHE[key]

    try:
        skia = get_skia(raise_if_missing=True)
        tf_cls = getattr(skia, "Typeface", None)
        if tf_cls is None:
            debug_once(logger, "skia_typeface_missing", "skia.Typeface is missing")
            _TYPEFACE_DIRECT_CACHE[key] = None
            return None

        data_obj = _data_from_bytes(data)
        if data_obj is None:
            _TYPEFACE_DIRECT_CACHE[key] = None
            return None

        maker = getattr(tf_cls, "MakeFromData", None)
        if callable(maker):
            try:
                tf = maker(data_obj)
                _TYPEFACE_DIRECT_CACHE[key] = tf
                return tf
            except Exception:
                exception_once(logger, "skia_typeface_makefromdata_exc", "skia.Typeface.MakeFromData failed")
                _TYPEFACE_DIRECT_CACHE[key] = None
                return None

        debug_once(logger, "skia_typeface_makefromdata_missing", "skia.Typeface.MakeFromData is missing")
        _TYPEFACE_DIRECT_CACHE[key] = None
        return None
    except RuntimeError:
        raise
    except Exception:
        exception_once(logger, "typeface_from_bytes_exc", "Unexpected error in typeface_from_bytes")
        _TYPEFACE_DIRECT_CACHE[key] = None
        return None


def typeface_from_file(path: str) -> Optional[object]:
    """Create a typeface from a font file.

    - Returns None on load failure.
    - Raises RuntimeError when skia is not installed (fail fast).

    The typeface returned stays alive until the process ends. A caller that
    keeps it in a cache of its own registers the cache's clearer with
    :func:`register_typeface_cache_clearer`.
    """

    key = _cache_key_for_file(path)
    if key in _TYPEFACE_DIRECT_CACHE:
        return _TYPEFACE_DIRECT_CACHE[key]

    try:
        skia = get_skia(raise_if_missing=True)
        tf_cls = getattr(skia, "Typeface", None)
        if tf_cls is None:
            debug_once(logger, "skia_typeface_missing", "skia.Typeface is missing")
            _TYPEFACE_DIRECT_CACHE[key] = None
            return None

        if not path or not isinstance(path, str) or not os.path.isfile(path):
            _TYPEFACE_DIRECT_CACHE[key] = None
            return None

        maker_file = getattr(tf_cls, "MakeFromFile", None)
        if callable(maker_file):
            try:
                tf = maker_file(path)
                _TYPEFACE_DIRECT_CACHE[key] = tf
                return tf
            except Exception:
                exception_once(logger, "skia_typeface_makefromfile_exc", "skia.Typeface.MakeFromFile failed")

        debug_once(
            logger,
            "skia_typeface_makefromfile_fallback",
            "skia.Typeface.MakeFromFile unavailable; falling back to Data.MakeFromFileName",
        )

        data_cls = getattr(skia, "Data", None)
        maker_data_file = getattr(data_cls, "MakeFromFileName", None) if data_cls is not None else None
        if callable(maker_data_file):
            try:
                data_obj = maker_data_file(path)
            except Exception:
                exception_once(logger, "skia_data_makefromfilename_exc", "skia.Data.MakeFromFileName failed")
                data_obj = None
            if data_obj is not None:
                maker_data = getattr(tf_cls, "MakeFromData", None)
                if callable(maker_data):
                    try:
                        tf = maker_data(data_obj)
                        _TYPEFACE_DIRECT_CACHE[key] = tf
                        return tf
                    except Exception:
                        exception_once(logger, "skia_typeface_makefromdata_exc", "skia.Typeface.MakeFromData failed")

        _TYPEFACE_DIRECT_CACHE[key] = None
        return None
    except RuntimeError:
        raise
    except Exception:
        exception_once(logger, "typeface_from_file_exc", "Unexpected error in typeface_from_file")
        _TYPEFACE_DIRECT_CACHE[key] = None
        return None


def _axis_tag(name: str) -> int:
    """The OpenType tag of a four-letter axis name, such as ``"FILL"``, as Skia takes it."""
    return int.from_bytes(name.encode("ascii"), "big")


def _variation_axes(typeface: object) -> dict[int, tuple[float, float, float]]:
    """Each variation axis of ``typeface`` by tag, as ``(min, default, max)``; empty for a static font."""
    get_params = getattr(typeface, "getVariationDesignParameters", None)
    if not callable(get_params):
        return {}
    try:
        params = get_params()
    except Exception:
        # skia-python raises for a typeface with no axes.
        return {}
    return {int(p.tag): (float(p.min), float(getattr(p, "def")), float(p.max)) for p in params or ()}


# Typefaces set at a variation position, keyed by the base typeface's id and the
# position. The value keeps the base alive, so its id is not reused.
_VARIATION_CACHE: dict[tuple[int, tuple[tuple[str, float], ...]], tuple[object, object]] = {}


def typeface_with_variations(typeface: object, axes: Mapping[str, float]) -> object:
    """Return ``typeface`` set at the given positions of its variation axes (cached).

    ``axes`` maps a four-letter axis name, such as ``"FILL"``, to its position.
    A position is clamped to the axis range. An axis the typeface lacks is
    ignored, so a static font comes back unchanged; so does a position at
    every axis's default.

    Args:
        typeface: The base typeface, as the font path returns it.
        axes: The position of each axis to set.

    Returns:
        The typeface set at ``axes``, or ``typeface`` itself when nothing
        changes or the binding cannot set the axes.
    """
    key = (id(typeface), tuple(sorted((name, float(value)) for name, value in axes.items())))
    cached = _VARIATION_CACHE.get(key)
    if cached is not None:
        return cached[1]

    result = typeface
    available = _variation_axes(typeface)
    coordinates: list[tuple[int, float]] = []
    for name, value in key[1]:
        tag = _axis_tag(name)
        if tag not in available:
            continue
        low, default, high = available[tag]
        position = max(low, min(high, value))
        if position != default:
            coordinates.append((tag, position))

    skia = get_skia(raise_if_missing=False)
    if coordinates and skia is not None:
        try:
            position_cls = skia.FontArguments.VariationPosition
            coords = position_cls.Coordinates([position_cls.Coordinate(tag, value) for tag, value in coordinates])
            args = skia.FontArguments()
            args.setVariationDesignPosition(position_cls(coords))
            clone = typeface.makeClone(args)  # type: ignore[attr-defined]
            if clone is not None:
                result = clone
        except Exception:
            exception_once(logger, "typeface_make_clone_exc", "Typeface.makeClone failed for a variation position")

    _VARIATION_CACHE[key] = (typeface, result)
    return result


def make_font(typeface: Optional[object], size: float) -> Optional[object]:
    """Create a skia.Font.

    Returns None when skia is not installed.
    """

    skia = get_skia(raise_if_missing=False)
    if skia is None:
        return None

    if typeface is None:
        try:
            font_mgr = skia.FontMgr.RefDefault()
            if font_mgr is not None:
                typeface = font_mgr.matchFamilyStyle(None, skia.FontStyle())
        except Exception:
            exception_once(logger, "skia_fontmgr_default_typeface_exc", "Failed to resolve default typeface")

    if typeface is None:
        typeface = get_typeface(
            family_candidates=get_default_font_fallbacks(),
            fallback_to_default=False,
        )

    try:
        return skia.Font(typeface, float(size))
    except Exception:
        exception_once(logger, "skia_font_ctor_exc", "skia.Font(...) failed")
        return None


def _codepoint_advances(font: object, text: str) -> Optional[list]:
    """Per-code-point advance widths of ``text`` (``None`` if unavailable)."""
    text_to_glyphs = getattr(font, "textToGlyphs", None)
    get_widths = getattr(font, "getWidths", None)
    if not (callable(text_to_glyphs) and callable(get_widths)):
        return None
    try:
        glyphs = text_to_glyphs(text)
        # MakeFromPosTextH (UTF-8) needs one x per code point; only a 1:1
        # glyph mapping lets us position code points from glyph advances.
        if len(glyphs) != len(text):
            return None
        return [float(w) for w in get_widths(glyphs)]
    except Exception:
        return None


def make_text_blob(text: str, font, tracking: float = 0.0) -> Optional[object]:
    """Create a skia.TextBlob from string and font.

    When ``tracking`` (letter-spacing px) is non-zero and a per-code-point
    positioned blob can be built, glyphs are laid out with the extra spacing;
    otherwise a plain string blob is returned. Returns None when skia is not
    installed.

    Glyph ``i`` moves right by ``i * tracking``, as
    :func:`measure_text_ink_bounds` counts it; :func:`measure_text_width`
    adds one more ``tracking`` after the last glyph.
    """

    skia = get_skia(raise_if_missing=False)
    if skia is None:
        return None

    tb_cls = getattr(skia, "TextBlob", None)
    text_value = str(text)

    if tracking and text_value:
        pos_maker = getattr(tb_cls, "MakeFromPosTextH", None) if tb_cls is not None else None
        advances = _codepoint_advances(font, text_value) if callable(pos_maker) else None
        if callable(pos_maker) and advances is not None:
            xpos = []
            x = 0.0
            for i, adv in enumerate(advances):
                xpos.append(x + float(tracking) * i)
                x += adv
            try:
                return pos_maker(text_value, xpos, 0.0, font)
            except Exception:
                exception_once(
                    logger,
                    "skia_textblob_makefrompostexth_exc",
                    "skia.TextBlob.MakeFromPosTextH failed; falling back to string blob",
                )

    maker = getattr(tb_cls, "MakeFromString", None) if tb_cls is not None else None
    if not callable(maker):
        debug_once(logger, "skia_textblob_makefromstring_missing", "skia.TextBlob.MakeFromString is missing")
        return None
    try:
        return maker(text_value, font)
    except Exception:
        exception_once(logger, "skia_textblob_makefromstring_exc", "skia.TextBlob.MakeFromString failed")
        return None


# Each clearer with the name of the module that registered it, for the pytest plugin's restore.
_EXTRA_CACHE_CLEARERS: list[tuple[str, Callable[[], None]]] = []


def register_typeface_cache_clearer(fn: Callable[[], None]) -> None:
    """Register a callback invoked by :func:`_clear_typeface_caches_for_tests`.

    Lets higher layers (e.g. ``material.icon``) hook their own typeface caches
    into the shared test-reset path without this module importing them. The
    nuiitivet pytest plugin runs that path after each test that changed the
    registered fonts.
    """

    _EXTRA_CACHE_CLEARERS.append((sys._getframe(1).f_globals.get("__name__", "?"), fn))


def _clear_typeface_caches_for_tests() -> None:
    """Clear internal typeface caches and the font registry (tests only).

    The measures cached by typeface id go too: a typeface dropped here can die,
    and a later one at the same address would otherwise read its widths.
    """

    global _DEFAULT_FALLBACKS_CACHE
    try:
        _TYPEFACE_CACHE.clear()
        _TYPEFACE_DIRECT_CACHE.clear()
        _VARIATION_CACHE.clear()
        _FONT_REGISTRY.clear()
        _DEFAULT_FALLBACKS_CACHE = None
        _measure_text_width_cached.cache_clear()
        _measure_text_ink_bounds_cached.cache_clear()
        for _module, clearer in _EXTRA_CACHE_CLEARERS:
            clearer()
    except Exception:
        exception_once(logger, "clear_typeface_caches_exc", "Failed to clear typeface caches")


def _save_font_registry_for_tests() -> dict[str, str]:
    """A copy of the registered fonts, for :func:`_restore_font_registry_for_tests` (tests only)."""

    return dict(_FONT_REGISTRY)


def _restore_font_registry_for_tests(saved: dict[str, str]) -> None:
    """Put back the registered fonts ``saved`` holds (tests only).

    When the registry differs from ``saved``, the typeface caches are cleared
    with it: a typeface loaded from a file registered since would otherwise
    keep answering for its family. A registry written and then put back to
    ``saved`` by hand compares equal and keeps its caches.
    """

    if _FONT_REGISTRY == saved:
        return
    _clear_typeface_caches_for_tests()
    _FONT_REGISTRY.update(saved)


__all__ = [
    "get_typeface",
    "get_default_font_fallbacks",
    "set_default_font_family",
    "register_font",
    "typeface_from_bytes",
    "typeface_from_file",
    "make_font",
    "make_text_blob",
    "measure_text_width",
    "measure_text_ink_bounds",
]
