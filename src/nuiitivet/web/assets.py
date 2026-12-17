"""What the web tools download: the page's text fonts, and for a build the runtimes the page runs on.

Each file is pinned by its SHA-256 and kept in a cache directory, so it is
downloaded once per machine.
"""

from __future__ import annotations

import hashlib
import os
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path

PYODIDE_CDN = "https://cdn.jsdelivr.net/npm/pyodide@314.0.7/"
# The npm package holds the interpreter alone; the wheels of Pyodide's packages are served from here.
PYODIDE_PACKAGES_CDN = "https://cdn.jsdelivr.net/pyodide/v314.0.7/full/"
CANVASKIT_CDN = "https://cdn.jsdelivr.net/npm/canvaskit-wasm@0.42.0/"
_GITHUB = "https://raw.githubusercontent.com/"
_NOTO = _GITHUB + "notofonts/noto-cjk/Sans2.004/"


@dataclass(frozen=True)
class Asset:
    """One downloaded file.

    Attributes:
        path: Where the file sits in a built site, relative to the page.
        url: Where it is downloaded from.
        sha256: The digest the download must have.
    """

    path: str
    url: str
    sha256: str


# The page's text typefaces, by weight. A browser gives the app no system
# fonts, and an OS font may not be put on a public server. Noto Sans JP may,
# and it covers Latin and Japanese in one face, which a text needs because it
# is drawn in a single typeface.
TEXT_FONTS: tuple[tuple[int, Asset], ...] = (
    (
        400,
        Asset(
            "fonts/NotoSansJP-Regular.otf",
            _NOTO + "Sans/SubsetOTF/JP/NotoSansJP-Regular.otf",
            "dff723ba59d57d136764a04b9b2d03205544f7cd785a711442d6d2d085ac5073",
        ),
    ),
    (
        500,
        Asset(
            "fonts/NotoSansJP-Medium.otf",
            _NOTO + "Sans/SubsetOTF/JP/NotoSansJP-Medium.otf",
            "f396a3b57256e4515be9cb41f7aac54766d654890082a9f1b5c2451b5c093d8a",
        ),
    ),
)

# Pyodide's lock file: which packages its build ships, as which wheels. The
# page loads from it, and the web tools read it to find an app's packages.
PYODIDE_LOCK = Asset(
    "pyodide/pyodide-lock.json",
    PYODIDE_CDN + "pyodide-lock.json",
    "5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010",
)

RUNTIME: tuple[Asset, ...] = (
    Asset(
        "pyodide/pyodide.mjs",
        PYODIDE_CDN + "pyodide.mjs",
        "6f1d60f7bf529beb300f0f47983c921d3982363640ba20af0e38efdddbc66109",
    ),
    Asset(
        "pyodide/pyodide.asm.mjs",
        PYODIDE_CDN + "pyodide.asm.mjs",
        "f7cdc8ece80678ceb712f8e65ebe6d3a83203a180c399865f49612a051693635",
    ),
    Asset(
        "pyodide/pyodide.asm.wasm",
        PYODIDE_CDN + "pyodide.asm.wasm",
        "cc36e3cab04fdfc9a63ff13eb52eae2b911bf46c025cc7b281f394bd3de1d5e6",
    ),
    Asset(
        "pyodide/python_stdlib.zip",
        PYODIDE_CDN + "python_stdlib.zip",
        "fa1957e5777068fc4f7437f96d860ae2fbe9c19732ba06c84e004ec16dd7dd7a",
    ),
    PYODIDE_LOCK,
    Asset(
        "canvaskit/canvaskit.js",
        CANVASKIT_CDN + "bin/canvaskit.js",
        "443777592179808354031cf411d8d43cac9f6b98d1227123c5c22d401b0fbf7f",
    ),
    Asset(
        "canvaskit/canvaskit.wasm",
        CANVASKIT_CDN + "bin/canvaskit.wasm",
        "25ebed8e60158c5854f8dc807b936daca21354f8bfb6a2231266b0a93812f301",
    ),
)

# The licences of what a built site redistributes. The libraries compiled into
# a wasm file are the ones its pinned build links: Pyodide's cpython/Makefile and
# Makefile.envs, and the release commit's modules/canvaskit/compile.sh.
LICENSES: tuple[Asset, ...] = (
    Asset(
        "licenses/pyodide-LICENSE.txt",
        _GITHUB + "pyodide/pyodide/314.0.7/LICENSE",
        "1f256ecad192880510e84ad60474eab7589218784b9a50bc7ceee34c2b91f1d5",
    ),
    # Pyodide's interpreter and python_stdlib.zip are CPython, of the version its lock file names.
    Asset(
        "licenses/cpython-LICENSE.txt",
        _GITHUB + "python/cpython/v3.14.2/LICENSE",
        "b0e25a78cffb43f4d92de8b61ccfa1f1f98ecbc22330b54b5251e7b6ba010231",
    ),
    # CPython's notices of the code it carries in its tree, libmpdec and mimalloc among them.
    Asset(
        "licenses/cpython-incorporated-software.txt",
        _GITHUB + "python/cpython/v3.14.2/Doc/license.rst",
        "c695d550b135e53e38807e76496d1db17d22c40e461d1f3f354c86188d3305dd",
    ),
    # The expat and HACL* that CPython 3.14.2 vendors, at the versions its Misc/sbom.spdx.json names.
    Asset(
        "licenses/expat-COPYING.txt",
        _GITHUB + "libexpat/libexpat/R_2_7_3/expat/COPYING",
        "31b15de82aa19a845156169a17a5488bf597e561b2c318d159ed583139b25e87",
    ),
    Asset(
        "licenses/hacl-star-LICENSE.txt",
        _GITHUB + "hacl-star/hacl-star/8ba599b2f6c9701b3dc961db895b0856a2210f76/LICENSE",
        "c5accbbd8546e94c34aed24afe689a617627d18eed5a6c48277e48db57c23851",
    ),
    # Built from source and linked into pyodide.asm.wasm.
    Asset(
        "licenses/libffi-LICENSE.txt",
        _GITHUB + "libffi/libffi/f08493d249d2067c8b3207ba46693dd858f95db3/LICENSE",
        "2c9c2acb9743e6b007b91350475308aee44691d96aa20eacef8e199988c8c388",
    ),
    Asset(
        "licenses/zstd-LICENSE.txt",
        _GITHUB + "python/cpython-source-deps/zstd-1.5.7/LICENSE",
        "7055266497633c9025b777c78eb7235af13922117480ed5c674677adc381c9d8",
    ),
    # Emscripten's ports, and the LZ4 decoder it puts in pyodide.asm.mjs. canvaskit.wasm
    # holds Chromium's zlib 1.3.0.1, under the same licence and copyright.
    Asset(
        "licenses/zlib-LICENSE.txt",
        _GITHUB + "madler/zlib/v1.3.1/LICENSE",
        "845efc77857d485d91fb3e0b884aaa929368c717ae8186b66fe1ed2495753243",
    ),
    Asset(
        "licenses/bzip2-LICENSE.txt",
        _GITHUB + "emscripten-ports/bzip2/1.0.6/LICENSE",
        "4919cfb14a73cd64fcef67b107613970cf1659a09aa675dba31314f373bc7204",
    ),
    Asset(
        "licenses/node-lz4-LICENSE.txt",
        _GITHUB + "pierrec/node-lz4/v0.6.5/LICENSE",
        "930fc5d8c9e35ec3bb656e24215b3fc1d7e10bde008118a343a4e1ff5f3ef112",
    ),
    # Both runtimes are built with Emscripten, 5.0.3 for Pyodide and 4.0.7 for
    # CanvasKit; the two carry the same licence and musl text.
    Asset(
        "licenses/emscripten-LICENSE.txt",
        _GITHUB + "emscripten-core/emscripten/5.0.3/LICENSE",
        "620a78084fc7ca97c0b5dea9abf891f3ffcadfdbf305276f099c9c4e12fc1d86",
    ),
    Asset(
        "licenses/musl-COPYRIGHT.txt",
        _GITHUB + "emscripten-core/emscripten/5.0.3/system/lib/libc/musl/COPYRIGHT",
        "f9bc4423732350eb0b3f7ed7e91d530298476f8fec0c6c427a1c04ade22655af",
    ),
    # Vendored into Pyodide's JavaScript.
    Asset(
        "licenses/stackframe-LICENSE.txt",
        _GITHUB + "pyodide/pyodide/314.0.7/src/js/vendor/stackframe/LICENSE",
        "899da9d991cb211a3642b84e82a9ae0b4b4e44546fd207e34d7d4ec2eb40f420",
    ),
    Asset(
        "licenses/canvaskit-LICENSE.txt",
        CANVASKIT_CDN + "LICENSE",
        "d27678cba0d529e77201e2d2a053628143e986aad8f1e77f7039ad4366c8f978",
    ),
    # Skia's dependencies in canvaskit.wasm, at the commits Skia's DEPS pins.
    # FreeType is used under the FreeType License; LICENSE.TXT names it and the files under others.
    Asset(
        "licenses/freetype-LICENSE.txt",
        _GITHUB + "freetype/freetype/264b5fbf5b912b39f98d038bf75d39be0a73f21b/LICENSE.TXT",
        "bd36c8b474855fa294c2ec5c184544478ef3720aad37d65a6296a4f264fd2d3b",
    ),
    Asset(
        "licenses/freetype-FTL.txt",
        _GITHUB + "freetype/freetype/264b5fbf5b912b39f98d038bf75d39be0a73f21b/docs/FTL.TXT",
        "5a5ee54c5001bbad1cdc1a57cc3dd4c42199b2da09d39c7ee41fab002d02967f",
    ),
    Asset(
        "licenses/harfbuzz-COPYING.txt",
        _GITHUB + "harfbuzz/harfbuzz/9cb1fee51069b206effb4736e443b038d230789d/COPYING",
        "ba8f810f2455c2f08e2d56bb49b72f37fcf68f1f4fade38977cfd7372050ad64",
    ),
    # Chromium's ICU 78-2, whose LICENSE is upstream's.
    Asset(
        "licenses/icu-LICENSE.txt",
        _GITHUB + "unicode-org/icu/release-78.2/LICENSE",
        "e55522d81edc687a341a4411e0776e54ca654e90147f354a90458aaced4116af",
    ),
    Asset(
        "licenses/libpng-LICENSE.txt",
        _GITHUB + "pnggroup/libpng/d5515b5b8be3901aac04e5bd8bd5c89f287bcd33/LICENSE",
        "bdb0a645ea18c60507d0368379b1ac5474b92255fcc2d115e07486a7672ba526",
    ),
    # Chromium's libjpeg-turbo 3.1.0, whose licence files are upstream's; README.ijg holds the IJG licence.
    Asset(
        "licenses/libjpeg-turbo-LICENSE.txt",
        _GITHUB + "libjpeg-turbo/libjpeg-turbo/3.1.0/LICENSE.md",
        "96f5b328adbb78eeaaec6980d73fd558cb1e4d62560ed615646bc3cf5e532430",
    ),
    Asset(
        "licenses/libjpeg-turbo-README.ijg.txt",
        _GITHUB + "libjpeg-turbo/libjpeg-turbo/3.1.0/README.ijg",
        "75815e3bf6484201a3c3d17a1bbf10f2e8e3237f84df10a2357ea896db2a81d6",
    ),
    Asset(
        "licenses/libwebp-COPYING.txt",
        _GITHUB + "webmproject/libwebp/845d5476a866141ba35ac133f856fa62f0b7445f/COPYING",
        "5aec868f669e384a22372a4e8a1a6cd7d44c64cd451f960ca69cc170d1e13acf",
    ),
    Asset(
        "licenses/wuffs-LICENSE.txt",
        _GITHUB + "google/wuffs-mirror-release-c/e3f919ccfe3ef542cfc983a82146070258fb57f8/LICENSE",
        "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
    ),
    # FreeType's WOFF2 decoding.
    Asset(
        "licenses/brotli-LICENSE.txt",
        _GITHUB + "google/brotli/6d03dfbedda1615c4cba1211f8d81735575209c8/LICENSE",
        "3d180008e36922a4e8daec11c34c7af264fed5962d07924aea928c38e8663c94",
    ),
    Asset(
        "licenses/noto-sans-jp-LICENSE.txt",
        _NOTO + "LICENSE",
        "6a73f9541c2de74158c0e7cf6b0a58ef774f5a780bf191f2d7ec9cc53efe2bf2",
    ),
)

# The licences of each Pyodide shared library a build can ship, by its lock
# entry's name. Such a library ships as a zip of compiled code alone, and only
# as a dependency of a package; in the pinned lock only InSpice has one. A build
# refuses a shared library missing here, so a newer lock cannot ship one silently.
SHARED_LIBRARY_LICENSES: dict[str, tuple[Asset, ...]] = {
    # The recipe builds this mirror of ngspice's SourceForge repository; COPYING covers its parts.
    "libngspice": (
        Asset(
            "licenses/ngspice-COPYING.txt",
            _GITHUB + "danchitnis/ngspice-sf-mirror/ngspice-46/COPYING",
            "53e838832e7c00598bb86602a99f9644ba2060e19be209b52e60adb2c8eb6f77",
        ),
    ),
}


def cache_dir() -> Path:
    """The directory downloads are kept in. ``NUIITIVET_CACHE_DIR`` overrides the OS default."""
    override = os.environ.get("NUIITIVET_CACHE_DIR")
    if override:
        return Path(override)
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "nuiitivet"
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "nuiitivet" / "Cache"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nuiitivet"


def fetch(asset: Asset) -> Path:
    """The local copy of ``asset``, downloaded on its first use.

    Args:
        asset: The file to get.

    Raises:
        RuntimeError: The download failed, or its digest is not the pinned one.
    """
    target = cache_dir() / "web" / asset.sha256[:16] / Path(asset.path).name
    if target.is_file():
        return target
    print(f"Downloading {asset.url}", file=sys.stderr)
    try:
        with urllib.request.urlopen(asset.url) as response:
            data = response.read()
    except OSError as error:
        raise RuntimeError(f"could not download {asset.url}: {error}") from error
    if hashlib.sha256(data).hexdigest() != asset.sha256:
        raise RuntimeError(f"{asset.url} is not the file this version of nuiitivet expects")
    target.parent.mkdir(parents=True, exist_ok=True)
    # Written beside the target and renamed, so an interrupted download leaves no half file.
    partial = target.with_name(target.name + ".part")
    partial.write_bytes(data)
    partial.replace(target)
    return target


__all__ = [
    "Asset",
    "CANVASKIT_CDN",
    "LICENSES",
    "PYODIDE_CDN",
    "PYODIDE_LOCK",
    "PYODIDE_PACKAGES_CDN",
    "RUNTIME",
    "SHARED_LIBRARY_LICENSES",
    "TEXT_FONTS",
    "cache_dir",
    "fetch",
]
