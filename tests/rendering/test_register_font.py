"""Tests for register_font() and get_typeface() registry integration."""

from __future__ import annotations

import base64
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Minimal valid TTF (TestFont Regular, 2 glyphs, 604 bytes).
# Generated once with fonttools FontBuilder; embedded here to avoid any
# runtime dependency on fonttools or external font files.
# ---------------------------------------------------------------------------
_MINIMAL_TTF_B64 = (
    "AAEAAAAKAIAAAwAgT1MvMkUhRAMAAAEoAAAAYGNtYXAADACUAAABkAAAADRnbHlm"
    "AAAAAAAAAcwAAAABaGVhZF8WQOAAAACsAAAANmhoZWEDIgGTAAAA5AAAACRobXR4"
    "BEwAAAAAAYgAAAAIbG9jYQAAAAAAAAHEAAAABm1heHAAAwACAAABCAAAACBuYW1l"
    "stVz5QAAAdAAAABjcG9zdAAoAAAAAAI0AAAAJgABAAAAAQAA6DSnN18PPPUAAwPo"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAwACAAAAAAAAAAEAAAMg/zgAAAJY"
    "AAAAAAAAAAEAAAAAAAAAAAAAAAAAAAACAAEAAAACAAAAAAAAAAAAAgAAAAAAAAAA"
    "AAAAAAAAAAAAAwImAZAABQAEAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAABAAAAAAAAAAAAAAAAPz8/PwAAAEEAQQMg/zgAAAMgAMgAAAAAAAAAAAAA"
    "AAAAAAAgAAAB9AAAAlgAAAAAAAIAAAADAAAAFAADAAEAAAAUAAQAIAAAAAQABAAB"
    "AAAAQf//AAAAQf///8AAAQAAAAAAAAAAAAAAAAAAAAAAAAAEADYAAQAAAAAAAQAI"
    "AAAAAQAAAAAAAgAHAAgAAwABBAkAAQAQAA8AAwABBAkAAgAOAB9UZXN0Rm9udFJl"
    "Z3VsYXIAVABlAHMAdABGAG8AbgB0AFIAZQBnAHUAbABhAHIAAAIAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAgAAACQAAA=="
)


def _minimal_ttf_bytes() -> bytes:
    return base64.b64decode(_MINIMAL_TTF_B64)


# ---------------------------------------------------------------------------
# Tests for register_font() — registry storage (no real font file needed)
#
# No reset here: the nuiitivet pytest plugin puts the registry back after each
# test, with the typeface caches loaded from what the test registered.
# ---------------------------------------------------------------------------


class TestRegisterFontRegistry:
    def test_register_stores_mapping(self) -> None:
        from nuiitivet.rendering.skia.font import register_font, _FONT_REGISTRY

        register_font("/path/to/MyFont.ttf", "MyFont")

        assert _FONT_REGISTRY.get("MyFont") == "/path/to/MyFont.ttf"

    def test_register_overwrites_existing(self) -> None:
        from nuiitivet.rendering.skia.font import register_font, _FONT_REGISTRY

        register_font("/old/path.ttf", "MyFont")
        register_font("/new/path.ttf", "MyFont")

        assert _FONT_REGISTRY.get("MyFont") == "/new/path.ttf"

    def test_clear_caches_clears_registry(self) -> None:
        from nuiitivet.rendering.skia.font import register_font, _FONT_REGISTRY
        import nuiitivet.rendering.skia.font as skia_font

        register_font("/some/font.ttf", "AnyFont")
        assert "AnyFont" in _FONT_REGISTRY

        skia_font._clear_typeface_caches_for_tests()

        assert "AnyFont" not in _FONT_REGISTRY

    def test_top_level_api_available(self) -> None:
        import nuiitivet

        assert hasattr(nuiitivet, "Fonts")
        assert callable(nuiitivet.Fonts.register)
        assert callable(nuiitivet.Fonts.set_default_family)

    def test_fonts_in_all(self) -> None:
        import nuiitivet

        assert "Fonts" in nuiitivet.__all__

    def test_fonts_namespace_delegates_to_registry(self) -> None:
        from nuiitivet.rendering.fonts import Fonts
        from nuiitivet.rendering.skia.font import _FONT_REGISTRY

        Fonts.register("/path/to/NsFont.ttf", "NsFont")
        assert _FONT_REGISTRY["NsFont"] == "/path/to/NsFont.ttf"

    def test_fonts_namespace_sets_default_family(self) -> None:
        from nuiitivet.rendering.fonts import Fonts
        from nuiitivet.rendering.skia import font as skia_font

        Fonts.set_default_family("NsDefault")
        assert skia_font._USER_DEFAULT_FONT_FAMILY == "NsDefault"
        Fonts.set_default_family(None)
        assert skia_font._USER_DEFAULT_FONT_FAMILY is None


# ---------------------------------------------------------------------------
# Tests for get_typeface() registry integration (uses real font file)
# ---------------------------------------------------------------------------


class TestGetTypefaceWithRegistry:
    def test_registered_family_resolves_typeface(self, tmp_path: Path) -> None:
        font_path = tmp_path / "TestFont.ttf"
        font_path.write_bytes(_minimal_ttf_bytes())

        from nuiitivet.rendering.skia.font import register_font, get_typeface

        register_font(str(font_path), "TestFont")

        tf = get_typeface(family_candidates=("TestFont",))

        assert tf is not None
        assert tf.getFamilyName() == "TestFont"

    def test_unregistered_family_falls_through(self, tmp_path: Path) -> None:
        from nuiitivet.rendering.skia.font import get_typeface

        # No registration — should not raise, just return None or a system font.
        try:
            get_typeface(family_candidates=("NoSuchFontXYZ123",), fallback_to_default=False)
        except Exception as exc:  # pragma: no cover
            pytest.fail(f"get_typeface raised unexpectedly: {exc}")

    def test_registered_family_cached_on_second_call(self, tmp_path: Path) -> None:
        font_path = tmp_path / "TestFont.ttf"
        font_path.write_bytes(_minimal_ttf_bytes())

        from nuiitivet.rendering.skia.font import register_font, get_typeface, _TYPEFACE_CACHE

        register_font(str(font_path), "CachedFont")

        key = (None, ("CachedFont",), None, True, 400)
        assert key not in _TYPEFACE_CACHE

        get_typeface(family_candidates=("CachedFont",))

        # After the first call the result (whatever it is) must be cached.
        assert key in _TYPEFACE_CACHE

    def test_typeface_from_file_used_for_registered_font(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Verify get_typeface resolves via typeface_from_file for registry entries."""
        font_path = tmp_path / "TestFont.ttf"
        font_path.write_bytes(_minimal_ttf_bytes())

        import nuiitivet.rendering.skia.font as skia_font

        calls: list[str] = []
        _original = skia_font.typeface_from_file

        def _spy(path: str):
            calls.append(path)
            return _original(path)

        monkeypatch.setattr(skia_font, "typeface_from_file", _spy)

        skia_font.register_font(str(font_path), "SpyFont")
        skia_font.get_typeface(family_candidates=("SpyFont",))

        assert str(font_path) in calls


# ---------------------------------------------------------------------------
# Tests for _clear_typeface_caches_for_tests() and the measures keyed by id
# ---------------------------------------------------------------------------


def test_clearing_the_caches_drops_the_measures_of_the_cleared_typefaces(tmp_path: Path) -> None:
    import nuiitivet.rendering.skia.font as skia_font

    font_path = tmp_path / "TestFont.ttf"
    font_path.write_bytes(_minimal_ttf_bytes())
    typeface = skia_font.typeface_from_file(str(font_path))
    assert typeface is not None
    skia_font.measure_text_width(typeface, 16.0, "A")
    skia_font.measure_text_ink_bounds(typeface, 16.0, "A")

    skia_font._clear_typeface_caches_for_tests()

    # A typeface born later at the freed address would otherwise read these.
    assert skia_font._measure_text_width_cached.cache_info().currsize == 0
    assert skia_font._measure_text_ink_bounds_cached.cache_info().currsize == 0


def test_putting_back_an_unchanged_registry_keeps_the_typefaces() -> None:
    import nuiitivet.rendering.skia.font as skia_font

    saved = skia_font._save_font_registry_for_tests()
    fallbacks = skia_font.get_default_font_fallbacks()
    typeface = skia_font.get_typeface(family_candidates=fallbacks)

    skia_font._restore_font_registry_for_tests(saved)

    assert skia_font.get_typeface(family_candidates=fallbacks) is typeface


def test_putting_back_a_changed_registry_drops_the_typeface_of_the_new_font(tmp_path: Path) -> None:
    import nuiitivet.rendering.skia.font as skia_font

    font_path = tmp_path / "TestFont.ttf"
    font_path.write_bytes(_minimal_ttf_bytes())
    skia_font.register_font("/registered/at/startup.ttf", "Startup")
    saved = skia_font._save_font_registry_for_tests()
    skia_font.register_font(str(font_path), "Brand")
    loaded = skia_font.get_typeface(family_candidates=("Brand",), fallback_to_default=False)
    assert loaded is not None

    skia_font._restore_font_registry_for_tests(saved)

    assert skia_font._FONT_REGISTRY == saved
    assert skia_font._FONT_REGISTRY["Startup"] == "/registered/at/startup.ttf"
    assert skia_font.get_typeface(family_candidates=("Brand",), fallback_to_default=False) is not loaded
