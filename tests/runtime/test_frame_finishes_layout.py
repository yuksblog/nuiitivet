"""Every frame path settles focus between its layout and its paint.

The GPU frame (the desktop default), the raster frame and the snapshot each
lay the tree out and paint it themselves, so each must run the window's
post-layout focus step: the modal trap, and the scroll to a keyboard focus.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Callable

import pytest

from nuiitivet.backends.pyglet.gpu_frame import draw_gpu_frame
from nuiitivet.layout.column import Column
from nuiitivet.layout.scrollable import VerticalScrollable
from nuiitivet.material.selection_controls import Checkbox
from nuiitivet.rendering.skia import make_raster_surface
from nuiitivet.widgets.clickable import Clickable
from nuiitivet.widgets.interaction import FocusNode, FocusSource, InteractionHostMixin

VIEWPORT = 100


def _focus(widget: InteractionHostMixin) -> FocusNode:
    node = widget.get_node(FocusNode)
    assert isinstance(node, FocusNode)
    return node


def _gpu_frame(window: Any) -> None:
    """Draw one frame through the GPU path, with a raster surface standing in for the GL framebuffer."""
    gl = SimpleNamespace(
        glGetIntegerv=lambda name: 0,
        GL_FRAMEBUFFER_BINDING=0,
        GL_SAMPLES=1,
        GL_STENCIL_BITS=2,
        GL_RGBA8=3,
    )
    fake_skia = SimpleNamespace(
        GrGLFramebufferInfo=lambda fbo, fmt: None,
        GrBackendRenderTarget=lambda *args: None,
        Surface=SimpleNamespace(
            MakeFromBackendRenderTarget=lambda *args: make_raster_surface(int(window.width), int(window.height))
        ),
        kBottomLeft_GrSurfaceOrigin=None,
        kRGBA_8888_ColorType=None,
        ColorWHITE=0,
    )
    gr_context = SimpleNamespace(resetContext=lambda *args: None, flush=lambda: None)
    assert draw_gpu_frame(window, gr_context, gl, fake_skia)


def _raster_frame(window: Any) -> None:
    window._render_snapshot(scale=1.0)


FRAMES = pytest.mark.parametrize("draw_frame", [_gpu_frame, _raster_frame], ids=["gpu", "raster"])


@FRAMES
def test_a_frame_reveals_the_keyboard_focus_before_it_paints(
    nuiitivet_app: Any, draw_frame: Callable[[Any], None]
) -> None:
    boxes = [Checkbox() for _ in range(10)]
    scroller = VerticalScrollable(Column(boxes), width=VIEWPORT, height=VIEWPORT)
    app = nuiitivet_app(scroller, size=(VIEWPORT, VIEWPORT))

    _focus(boxes[-1]).request_focus()
    draw_frame(app.window)

    rect = boxes[-1].global_visual_rect
    assert rect is not None
    assert 0 <= rect[1] and rect[1] + rect[3] <= VIEWPORT


@FRAMES
async def test_a_frame_moves_the_focus_into_a_modal_that_opened(
    nuiitivet_app: Any, draw_frame: Callable[[Any], None]
) -> None:
    background, dialog = Clickable(), Clickable()
    app = nuiitivet_app(Column([background]), size=(400, 300))
    app.window.request_focus(_focus(background), FocusSource.KEYBOARD)

    app.window.overlay.show(Column([dialog]), backdrop=True)
    await app.idle()
    draw_frame(app.window)

    assert dialog.state.focused
