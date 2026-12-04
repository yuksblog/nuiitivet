from __future__ import annotations

from unittest.mock import MagicMock

from nuiitivet.observable import State
from nuiitivet.widgets.image import Image


class _DummyDecodedImage:
    def __init__(self, width: int, height: int) -> None:
        self._width = width
        self._height = height

    def width(self) -> int:
        return self._width

    def height(self) -> int:
        return self._height


class _DummySkiaImage:
    @staticmethod
    def MakeFromEncoded(data: bytes):
        if data == b"ok":
            return _DummyDecodedImage(200, 100)
        return None


class _DummySkia:
    Image = _DummySkiaImage


class _CountingSkiaImage:
    calls = 0

    @classmethod
    def reset(cls) -> None:
        cls.calls = 0

    @classmethod
    def MakeFromEncoded(cls, data: bytes):
        cls.calls += 1
        if data == b"ok":
            return _DummyDecodedImage(200, 100)
        return None


class _CountingSkia:
    Image = _CountingSkiaImage


def test_image_accepts_none_source() -> None:
    w = Image(None, width=120, height=80)
    assert w.fit == "contain"
    assert w.preferred_size() == (120, 80)


def test_image_state_none_to_bytes_updates_and_draws(monkeypatch) -> None:
    import nuiitivet.widgets.image as image_mod

    monkeypatch.setattr(image_mod, "get_skia", lambda raise_if_missing=False: _DummySkia)
    monkeypatch.setattr(image_mod, "make_rect", lambda x, y, w, h: (x, y, w, h))

    source: State[bytes | None] = State(None)
    w = Image(source, width=100, height=100)
    w.mount(None)
    canvas = MagicMock()

    w.paint(canvas, 0, 0, 100, 100)
    canvas.drawImageRect.assert_not_called()

    source.value = b"ok"
    w.paint(canvas, 0, 0, 100, 100)
    assert canvas.drawImageRect.call_count >= 1


def test_image_fit_contain_draws_centered(monkeypatch) -> None:
    import nuiitivet.widgets.image as image_mod

    monkeypatch.setattr(image_mod, "get_skia", lambda raise_if_missing=False: _DummySkia)
    monkeypatch.setattr(image_mod, "make_rect", lambda x, y, w, h: (x, y, w, h))

    w = Image(b"ok", fit="contain", width=100, height=100)
    canvas = MagicMock()
    w.paint(canvas, 0, 0, 100, 100)

    assert canvas.drawImageRect.call_count == 1
    _image, src_rect, dst_rect = canvas.drawImageRect.call_args[0][:3]
    assert src_rect == (0.0, 0.0, 200.0, 100.0)
    assert dst_rect == (0.0, 25.0, 100.0, 50.0)


def test_image_fit_cover_uses_crop(monkeypatch) -> None:
    import nuiitivet.widgets.image as image_mod

    monkeypatch.setattr(image_mod, "get_skia", lambda raise_if_missing=False: _DummySkia)
    monkeypatch.setattr(image_mod, "make_rect", lambda x, y, w, h: (x, y, w, h))

    w = Image(b"ok", fit="cover", width=100, height=100)
    canvas = MagicMock()
    w.paint(canvas, 0, 0, 100, 100)

    assert canvas.drawImageRect.call_count == 1
    _image, src_rect, dst_rect = canvas.drawImageRect.call_args[0][:3]
    assert src_rect == (50.0, 0.0, 100.0, 100.0)
    assert dst_rect == (0.0, 0.0, 100.0, 100.0)


def test_image_fit_fill_stretches(monkeypatch) -> None:
    import nuiitivet.widgets.image as image_mod

    monkeypatch.setattr(image_mod, "get_skia", lambda raise_if_missing=False: _DummySkia)
    monkeypatch.setattr(image_mod, "make_rect", lambda x, y, w, h: (x, y, w, h))

    w = Image(b"ok", fit="fill", width=120, height=80)
    canvas = MagicMock()
    w.paint(canvas, 0, 0, 120, 80)

    _image, src_rect, dst_rect = canvas.drawImageRect.call_args[0][:3]
    assert src_rect == (0.0, 0.0, 200.0, 100.0)
    assert dst_rect == (0.0, 0.0, 120.0, 80.0)


def test_image_fit_none_uses_intrinsic_size(monkeypatch) -> None:
    import nuiitivet.widgets.image as image_mod

    monkeypatch.setattr(image_mod, "get_skia", lambda raise_if_missing=False: _DummySkia)
    monkeypatch.setattr(image_mod, "make_rect", lambda x, y, w, h: (x, y, w, h))

    # Image(200x100) > container(100x100): center alignment offsets dx by -50.
    w = Image(b"ok", fit="none", width=100, height=100)
    canvas = MagicMock()
    w.paint(canvas, 0, 0, 100, 100)

    canvas.save.assert_called_once()
    canvas.restore.assert_called_once()
    _image, src_rect, dst_rect = canvas.drawImageRect.call_args[0][:3]
    assert src_rect == (0.0, 0.0, 200.0, 100.0)
    assert dst_rect == (-50.0, 0.0, 200.0, 100.0)


def test_image_fit_none_no_clip_when_image_fits(monkeypatch) -> None:
    import nuiitivet.widgets.image as image_mod

    monkeypatch.setattr(image_mod, "get_skia", lambda raise_if_missing=False: _DummySkia)
    monkeypatch.setattr(image_mod, "make_rect", lambda x, y, w, h: (x, y, w, h))

    # Image(200x100) fits inside container(300x200): no save/restore needed.
    w = Image(b"ok", fit="none", width=300, height=200)
    canvas = MagicMock()
    w.paint(canvas, 0, 0, 300, 200)

    canvas.save.assert_not_called()
    canvas.restore.assert_not_called()
    _image, src_rect, dst_rect = canvas.drawImageRect.call_args[0][:3]
    assert src_rect == (0.0, 0.0, 200.0, 100.0)
    # Image centered in 300x200: dx = (300-200)*0.5 = 50, dy = (200-100)*0.5 = 50
    assert dst_rect == (50.0, 50.0, 200.0, 100.0)


def test_image_invalid_source_type_ignored() -> None:
    w = Image(None)
    w._on_source_change("bad")  # type: ignore[arg-type]
    assert w._decoded_image is None


def test_image_decode_failure_not_retried_on_same_source(monkeypatch) -> None:
    import nuiitivet.widgets.image as image_mod

    _CountingSkiaImage.reset()
    monkeypatch.setattr(image_mod, "get_skia", lambda raise_if_missing=False: _CountingSkia)

    w = Image(b"bad")
    assert _CountingSkiaImage.calls == 1

    canvas = MagicMock()
    w.paint(canvas, 0, 0, 100, 100)
    w.paint(canvas, 0, 0, 100, 100)

    # decode should not happen during paint for unchanged source
    assert _CountingSkiaImage.calls == 1


def test_image_paint_is_pure_consumer_for_decode(monkeypatch) -> None:
    import nuiitivet.widgets.image as image_mod

    _CountingSkiaImage.reset()
    monkeypatch.setattr(image_mod, "get_skia", lambda raise_if_missing=False: _CountingSkia)
    monkeypatch.setattr(image_mod, "make_rect", lambda x, y, w, h: (x, y, w, h))

    w = Image(b"ok", fit="contain", width=100, height=100)
    assert _CountingSkiaImage.calls == 1

    canvas = MagicMock()
    w.paint(canvas, 0, 0, 100, 100)
    w.paint(canvas, 0, 0, 100, 100)

    # decode runs on source change (init), not during paint.
    assert _CountingSkiaImage.calls == 1


def test_image_draws_without_sampling_when_the_canvas_refuses_it(monkeypatch) -> None:
    import nuiitivet.widgets.image as image_mod

    monkeypatch.setattr(image_mod, "get_skia", lambda raise_if_missing=False: _DummySkia)
    monkeypatch.setattr(image_mod, "_smooth_sampling", lambda _backend: ("sampling",))
    monkeypatch.setattr(image_mod, "make_rect", lambda x, y, w, h: (x, y, w, h))

    def draw_image_rect(*args) -> None:
        if len(args) > 3:
            raise TypeError("no sampling overload")

    canvas = MagicMock()
    canvas.drawImageRect.side_effect = draw_image_rect
    Image(b"ok", fit="contain", width=100, height=100).paint(canvas, 0, 0, 100, 100)

    assert len(canvas.drawImageRect.call_args_list[-1][0]) == 3


def test_image_does_not_observe_a_raw_source_of_the_wrong_type(monkeypatch) -> None:
    def refuse(*_args) -> None:
        raise AssertionError("observed")

    monkeypatch.setattr(Image, "_observe", refuse)

    w = Image(bytearray(b"ok"))  # type: ignore[arg-type]

    assert w._decoded_image is None
