"""macOS: tell AppKit a file drop was accepted.

pyglet's Cocoa view declares ``performDragOperation:`` as returning a BOOL but
returns nothing, which AppKit reads as ``NO``: every drop from Finder slides
back to where it came from, as if refused. This module replaces that method on
the pyglet view class via the same ``cocoapy`` approach as the first-mouse
patch. It raises ``on_file_drop`` as pyglet does and answers ``YES`` once the
paths are dispatched, whoever takes them. A drag that holds no file URL raises
nothing and is answered ``NO``, so AppKit slides it back.

No-op on non-macOS platforms.
"""

import sys
from typing import Any, Sequence


def deliver(window: Any, x: float, y: float, paths: Sequence[str]) -> bool:
    """Raise ``on_file_drop`` on ``window`` with ``paths``; the answer for AppKit.

    Returns ``True`` once the paths are dispatched, and ``False`` with no path,
    which raises nothing.
    """
    if not paths:
        return False
    window.dispatch_event("on_file_drop", x, y, list(paths))
    return True


if sys.platform != "darwin":

    def install_patch() -> None:
        pass

else:
    import ctypes
    import logging

    from pyglet.libs.darwin import NSPasteboardURLReadingFileURLsOnlyKey, cocoapy
    from pyglet.libs.darwin.cocoapy import ObjCClass, ObjCInstance, get_selector

    from nuiitivet.common.logging_once import exception_once

    _logger = logging.getLogger(__name__)

    libobjc = cocoapy.objc

    def _file_paths(pasteboard: Any) -> list[str]:
        """The file paths on ``pasteboard``, read as pyglet reads them."""
        classes = ObjCClass("NSArray").arrayWithObject_(ObjCClass("NSURL"))
        options = ObjCClass("NSDictionary").dictionaryWithObject_forKey_(
            ObjCClass("NSNumber").numberWithBool_(True), NSPasteboardURLReadingFileURLsOnlyKey
        )
        urls = pasteboard.readObjectsForClasses_options_(classes, options)
        if urls is None:
            return []
        return [urls.objectAtIndex_(i).fileSystemRepresentation().decode() for i in range(urls.count())]

    # BOOL (*IMP)(id, SEL, id<NSDraggingInfo>)
    IMP_TYPE = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)

    def _perform_drag_impl(self: int, cmd: Any, sender: int) -> bool:
        try:
            info = ObjCInstance(sender)
            paths = _file_paths(info.draggingPasteboard())
            # The view names its own window, as pyglet's method reads it.
            window = getattr(ObjCInstance(self), "_window", None)
            if window is None:
                return False
            location = info.draggingLocation()
            return deliver(window, location.x, location.y, paths)
        except Exception:
            exception_once(_logger, "file_drop_macos_dispatch_exc", "File drop dispatch raised")
            return False

    _imp = IMP_TYPE(_perform_drag_impl)
    _imp_ptr = ctypes.cast(_imp, ctypes.c_void_p)
    _types = b"B@:@"

    _patch_installed = False

    def install_patch() -> None:
        """Replace ``performDragOperation:`` on pyglet's view class. Every view of every window then answers."""
        global _patch_installed

        if _patch_installed:
            return
        try:
            libobjc.class_replaceMethod.argtypes = [
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.c_char_p,
            ]
            libobjc.class_replaceMethod.restype = ctypes.c_void_p
            libobjc.class_replaceMethod(
                ObjCClass("PygletView"), get_selector("performDragOperation:"), _imp_ptr, _types
            )
            _patch_installed = True
        except Exception:
            exception_once(_logger, "file_drop_macos_install_exc", "Failed to install the file drop patch")
