"""The files of an app's page, served from the source tree or written out as a site.

The server answers the page's calls of ``@server`` functions as well.
"""

from __future__ import annotations

import importlib
import importlib.util
import io
import json
import shutil
import socket
import sys
import zipfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable, Iterator, Union

import nuiitivet
from nuiitivet.remote.function import alias_module
from nuiitivet.web.calls import handle_call
from nuiitivet.web.packages import imported_names, resolve
from nuiitivet.web.stubs import SKIPPED_DIRS, ServerOnly, server_modules, worker_modules
from nuiitivet.web.assets import (
    CANVASKIT_CDN,
    LICENSES,
    PYODIDE_CDN,
    PYODIDE_LOCK,
    PYODIDE_PACKAGES_CDN,
    RUNTIME,
    SHARED_LIBRARY_LICENSES,
    TEXT_FONTS,
    Asset,
    fetch,
)

# A file on disk, or bytes made at each read.
Source = Union[Path, Callable[[], bytes]]

_PACKAGE = Path(nuiitivet.__file__).parent
STATIC = _PACKAGE / "backends" / "web" / "static"
_SYMBOLS = _PACKAGE / "material" / "symbols"

# Where the page unpacks the bundle in Pyodide's file system.
_PAGE_ROOT = "/nuiitivet"

# The icon font of the default style. The page writes it where the package
# keeps it, so the icon code finds it as on the desktop.
_ICON_FONT = "MaterialSymbolsOutlined[FILL,GRAD,opsz,wght].ttf"
_ICON_FONT_URL = "fonts/MaterialSymbolsOutlined.ttf"

# Pyodide cannot load a native extension built for the desktop.
_NATIVE_SUFFIXES = {".pyc", ".so", ".pyd", ".dylib"}
# The page gets the framework's fonts as files of their own.
_FONT_SUFFIXES = {".ttf", ".otf", ".woff", ".woff2"}

_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".mjs": "text/javascript",
    ".js": "text/javascript",
    ".json": "application/json",
    ".wasm": "application/wasm",
    ".zip": "application/zip",
    ".otf": "font/otf",
    ".ttf": "font/ttf",
    ".txt": "text/plain; charset=utf-8",
}


def _source_files(root: Path, skipped_suffixes: set[str]) -> Iterator[Path]:
    for path in sorted(root.rglob("*")):
        parts = path.relative_to(root).parts
        if any(part in SKIPPED_DIRS or part.startswith(".") for part in parts):
            continue
        if path.is_file() and path.suffix not in skipped_suffixes:
            yield path


def _package_dir(name: str) -> Path:
    spec = importlib.util.find_spec(name)
    if spec is None or spec.origin is None:
        raise RuntimeError(f"the package {name!r} is not installed")
    return Path(spec.origin).parent


def build_bundle(app_path: Path) -> bytes:
    """Zip what the page unpacks: the framework under ``lib/``, the app's directory under ``app/``.

    The server-only modules stay out; a stub that sends each ``@server``
    function's call to the server takes their place. The sources are read at
    every call, so a browser reload shows an edit.

    Args:
        app_path: The app's entry script. Everything in its directory goes along.
    """
    app_dir = app_path.parent
    server_only = ServerOnly(app_dir)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
        for package in ("nuiitivet", "materialyoucolor"):
            directory = _package_dir(package)
            for path in _source_files(directory, _NATIVE_SUFFIXES | _FONT_SUFFIXES):
                archive.write(path, Path("lib", package, path.relative_to(directory)).as_posix())
        for path in _source_files(app_dir, _NATIVE_SUFFIXES):
            if not server_only.covers(path):
                archive.write(path, Path("app", path.relative_to(app_dir)).as_posix())
        for relative, source in server_only.stubs():
            archive.writestr(f"app/{relative}", source)
    return buffer.getvalue()


def load_server_functions(app_dir: Path, entry: str) -> list[str]:
    """Import the app's modules that hold a ``@server`` function, so those functions answer calls.

    Args:
        app_dir: The directory of the app's sources.
        entry: The entry script's file name. The page runs it as
            ``__main__`` and names its functions so; here it is imported by
            its own name.

    Returns:
        The modules imported, dotted.
    """
    root = str(app_dir.resolve())
    if root not in sys.path:
        sys.path.insert(0, root)
    modules = server_modules(app_dir)
    for name in modules:
        importlib.import_module(name)
    alias_module(Path(entry).stem, "__main__")
    return modules


def _pyodide_lock() -> dict:
    return json.loads(fetch(PYODIDE_LOCK).read_bytes())


def packages(app_dir: Path) -> list[dict]:
    """The Pyodide packages the app's imports need, as lock entries.

    Pyodide's lock file is downloaded on the first app that imports something
    outside the standard library; an app that imports nothing of the kind
    needs no lock.

    Args:
        app_dir: The directory of the app's sources.
    """
    names = imported_names(app_dir)
    if not names:
        return []
    return resolve(_pyodide_lock(), names)


def _config(app_path: Path, *, bundle_runtime: bool) -> dict:
    """The page's ``config.json``: where the runtimes are, and the packages and worker modules the sources name."""
    return {
        "entry": app_path.name,
        "pyodide": "pyodide/" if bundle_runtime else PYODIDE_CDN,
        "canvaskit": "canvaskit/" if bundle_runtime else CANVASKIT_CDN + "bin/",
        "packages": [entry["name"] for entry in packages(app_path.parent)],
        "packages_url": "pyodide/" if bundle_runtime else PYODIDE_PACKAGES_CDN,
        "fonts": [{"url": asset.path, "weight": weight} for weight, asset in TEXT_FONTS],
        "files": [{"url": _ICON_FONT_URL, "path": f"{_PAGE_ROOT}/lib/nuiitivet/material/symbols/{_ICON_FONT}"}],
        "workers": worker_modules(app_path.parent),
    }


def site(app_path: Path, *, bundle_runtime: bool) -> dict[str, Source]:
    """Every file of the app's page, by its path relative to the page.

    The text fonts are downloaded on their first use, and so are the runtimes
    and the Pyodide packages the app imports when they are bundled. The
    configuration and the bundle are made again at every read: a browser
    reload sees a new worker module, and a new import too when the packages
    come from the CDN.

    Args:
        app_path: The app's entry script.
        bundle_runtime: ``True`` puts Pyodide and CanvasKit, the packages the
            app imports and the licences of everything redistributed among the
            files, so the page needs no other server. ``False`` has the page
            load all of them from a CDN.
    """
    app_path = app_path.resolve()
    files: dict[str, Source] = {
        "index.html": STATIC / "index.html",
        "boot.mjs": STATIC / "boot.mjs",
        "host.mjs": STATIC / "host.mjs",
        "workers.mjs": STATIC / "workers.mjs",
        "worker.mjs": STATIC / "worker.mjs",
        "config.json": lambda: json.dumps(_config(app_path, bundle_runtime=bundle_runtime)).encode(),
        "bundle.zip": lambda: build_bundle(app_path),
        _ICON_FONT_URL: _SYMBOLS / _ICON_FONT,
    }
    for _weight, asset in TEXT_FONTS:
        files[asset.path] = fetch(asset)
    if bundle_runtime:
        for asset in RUNTIME + LICENSES:
            files[asset.path] = fetch(asset)
        for entry in packages(app_path.parent):
            wheel = Asset(f"pyodide/{entry['file_name']}", PYODIDE_PACKAGES_CDN + entry["file_name"], entry["sha256"])
            files[wheel.path] = fetch(wheel)
            for asset in _shared_library_licenses(entry):
                files[asset.path] = fetch(asset)
        files["licenses/material-symbols-LICENSE.txt"] = _SYMBOLS / "LICENSE.txt"
        files["licenses/nuiitivet-LICENSE.txt"] = lambda: _license_of("nuiitivet")
        files["licenses/materialyoucolor-LICENSE.txt"] = lambda: _license_of("materialyoucolor")
    return files


def _shared_library_licenses(entry: dict) -> tuple[Asset, ...]:
    """The licences a lock entry needs beside its file: those of a shared library, none for a wheel.

    Raises:
        RuntimeError: The entry is a shared library whose licences are not known.
    """
    if entry.get("package_type") != "shared_library":
        return ()
    try:
        return SHARED_LIBRARY_LICENSES[entry["name"]]
    except KeyError:
        raise RuntimeError(f"the licence of Pyodide's shared library {entry['name']!r} is not known") from None


def _license_of(distribution: str) -> bytes:
    """The licence files an installed distribution carries, joined."""
    from importlib import metadata

    dist = metadata.distribution(distribution)
    texts = [
        Path(str(dist.locate_file(file))).read_bytes()
        for file in dist.files or ()
        if "licen" in file.name.lower() and ".dist-info" in str(file)
    ]
    return b"\n\n".join(texts) or f"See the {distribution} distribution for its licence.\n".encode()


def read(source: Source) -> bytes:
    """The bytes of one file of a site."""
    return source.read_bytes() if isinstance(source, Path) else source()


def write_site(files: dict[str, Source], out: Path) -> None:
    """Write a site into ``out``, which any file server can then serve.

    Args:
        files: What :func:`site` returned.
        out: The output directory. Files already there with the same names are replaced.
    """
    for relative, source in files.items():
        target = out / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(read(source))


def write_server(app_path: Path, out: Path) -> None:
    """Copy the app's sources into ``out``, for ``serve`` to answer the page's calls from.

    Args:
        app_path: The app's entry script. Everything in its directory goes along.
        out: The output directory. It is replaced.
    """
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(
        app_path.parent, out, ignore=lambda _dir, names: [n for n in names if n in SKIPPED_DIRS or n.startswith(".")]
    )


def site_files(root: Path) -> dict[str, Source]:
    """Every file under a written site, by its path relative to the page.

    Args:
        root: Where :func:`write_site` wrote.
    """
    return {path.relative_to(root).as_posix(): path for path in sorted(root.rglob("*")) if path.is_file()}


class _Server(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets a second server bind a port one is already serving on,
    # and the browser then shows the other app; on Unix it only frees a port left in TIME_WAIT.
    allow_reuse_address = sys.platform != "win32"
    # The page opens its runtimes' connections at once. On a busy machine the accept loop falls behind,
    # and past socketserver's queue of 5 the system resets a connection, so the page fails to start.
    request_queue_size = socket.SOMAXCONN


def make_server(files: dict[str, Source], port: int, *, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    """A server for a site and the calls of its ``@server`` functions.

    Args:
        files: What :func:`site` or :func:`site_files` returned.
        port: The port to listen on; 0 picks a free one.
        host: The address to listen on.

    Raises:
        OSError: The port is in use.
    """

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            route = self.path.split("?", 1)[0].lstrip("/") or "index.html"
            source = files.get(route)
            if source is None:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            try:
                body = read(source)
            except Exception as error:
                # A file made from the sources fails while one of them is half edited; the page shows why.
                self._send_text(HTTPStatus.INTERNAL_SERVER_ERROR, f"{route}: {type(error).__name__}: {error}")
                return
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", _CONTENT_TYPES.get(Path(route).suffix, "application/octet-stream"))
            self.send_header("Content-Length", str(len(body)))
            # A font never changes under its name; the sources change between reloads.
            self.send_header("Cache-Control", "max-age=86400" if route.startswith("fonts/") else "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_text(self, status: HTTPStatus, text: str) -> None:
            body = text.encode()
            self.send_response(status)
            self.send_header("Content-Type", _CONTENT_TYPES[".txt"])
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:
            if not handle_call(self):
                self.send_error(HTTPStatus.NOT_FOUND)

        def log_message(self, format: str, *args: object) -> None:
            pass

    return _Server((host, port), Handler)


__all__ = [
    "Source",
    "build_bundle",
    "load_server_functions",
    "make_server",
    "read",
    "site",
    "site_files",
    "write_server",
    "write_site",
]
