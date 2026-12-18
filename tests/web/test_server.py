"""Tests for the files of an app's page: what ``run`` serves and ``build`` writes."""

import io
import json
import socket
import sys
import threading
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Iterator

import pytest

from nuiitivet.common.target import is_web
from nuiitivet.observable.switched import CancelToken
from nuiitivet.remote import function as remote_function
from nuiitivet.remote.function import lookup
from nuiitivet.web import server
from nuiitivet.web.__main__ import main
from nuiitivet.web.assets import Asset
from nuiitivet.web.server import build_bundle, make_server, site, write_site


@pytest.fixture(autouse=True)
def no_downloads(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Stand in for the download cache: each asset is a file holding its own path."""

    def fetch(asset: Asset) -> Path:
        target = tmp_path / "cache" / asset.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(asset.path)
        return target

    monkeypatch.setattr(server, "fetch", fetch)


@pytest.fixture
def app_path(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    (root / "views").mkdir(parents=True)
    (root / "app.py").write_text("print('app')\n")
    (root / "views" / "home.py").write_text("")
    (root / "brand.ttf").write_bytes(b"font")
    (root / "__pycache__").mkdir()
    (root / "__pycache__" / "app.cpython-311.pyc").write_bytes(b"")
    (root / ".venv").mkdir()
    (root / ".venv" / "pyvenv.cfg").write_text("")
    return root / "app.py"


@pytest.fixture
def base_url(app_path: Path) -> Iterator[str]:
    httpd = make_server(site(app_path, bundle_runtime=False), 0)
    # A short poll: shutdown() waits out the interval in progress, half a second by default.
    thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def test_bundle_holds_the_app_directory_and_the_framework(app_path: Path) -> None:
    names = set(zipfile.ZipFile(io.BytesIO(build_bundle(app_path))).namelist())

    assert {"app/app.py", "app/views/home.py"} <= names
    assert {"lib/nuiitivet/__init__.py", "lib/nuiitivet/backends/web/skia.py"} <= names
    assert any(name.startswith("lib/materialyoucolor/") for name in names)
    assert not any("__pycache__" in name or ".venv" in name for name in names)


def test_bundle_keeps_the_fonts_of_the_app_and_drops_the_framework_s(app_path: Path) -> None:
    names = zipfile.ZipFile(io.BytesIO(build_bundle(app_path))).namelist()

    assert "app/brand.ttf" in names
    assert not any(name.startswith("lib/") and name.endswith((".ttf", ".otf")) for name in names)


def test_bundle_is_read_again_at_every_request(app_path: Path, base_url: str) -> None:
    (app_path.parent / "added.py").write_text("")
    with urllib.request.urlopen(base_url + "/bundle.zip") as response:
        names = zipfile.ZipFile(io.BytesIO(response.read())).namelist()

    assert "app/added.py" in names


def test_a_source_that_does_not_parse_is_named_in_the_answer(app_path: Path, base_url: str) -> None:
    (app_path.parent / "half_edited.py").write_text("def broken(:\n")
    for route in ("/config.json", "/bundle.zip"):
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(base_url + route)

        assert error.value.code == 500
        assert "SyntaxError" in error.value.read().decode()


def test_run_serves_the_page_and_loads_the_runtimes_from_a_cdn(base_url: str) -> None:
    with urllib.request.urlopen(base_url + "/") as response:
        assert b'<canvas id="nuiitivet"' in response.read()
    with urllib.request.urlopen(base_url + "/config.json") as response:
        config = json.load(response)

    assert config["entry"] == "app.py"
    assert config["pyodide"].startswith("https://")
    assert config["canvaskit"].startswith("https://")
    for font in config["fonts"]:
        with urllib.request.urlopen(f"{base_url}/{font['url']}") as response:
            assert response.read().decode() == font["url"]


def test_server_refuses_a_path_outside_the_site(base_url: str) -> None:
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(base_url + "/app.py")
    assert error.value.code == 404


def test_build_writes_a_site_that_needs_no_other_server(app_path: Path, tmp_path: Path) -> None:
    dist = tmp_path / "dist"

    assert main(["build", str(app_path), "-o", str(dist)]) == 0

    out = dist / "site"
    config = json.loads((out / "config.json").read_text())
    assert (config["pyodide"], config["canvaskit"]) == ("pyodide/", "canvaskit/")
    for name in ("index.html", "boot.mjs", "host.mjs", "bundle.zip", "pyodide/pyodide.mjs", "canvaskit/canvaskit.wasm"):
        assert (out / name).is_file(), name
    for entry in config["fonts"] + config["files"]:
        assert (out / entry["url"]).is_file(), entry["url"]
    assert "app/app.py" in zipfile.ZipFile(out / "bundle.zip").namelist()
    licenses = {path.name for path in (out / "licenses").iterdir()}
    assert {"pyodide-LICENSE.txt", "cpython-LICENSE.txt", "canvaskit-LICENSE.txt"} <= licenses
    assert {"noto-sans-jp-LICENSE.txt", "material-symbols-LICENSE.txt"} <= licenses
    # What the two wasm files have compiled in.
    assert {"emscripten-LICENSE.txt", "zlib-LICENSE.txt", "libffi-LICENSE.txt", "hacl-star-LICENSE.txt"} <= licenses
    assert {"freetype-FTL.txt", "harfbuzz-COPYING.txt", "icu-LICENSE.txt", "libpng-LICENSE.txt"} <= licenses


def test_build_writes_the_app_s_sources_for_the_server(app_path: Path, tmp_path: Path) -> None:
    dist = tmp_path / "dist"

    assert main(["build", str(app_path), "-o", str(dist)]) == 0

    assert (dist / "server" / "app.py").read_text() == "print('app')\n"
    assert (dist / "server" / "views" / "home.py").is_file()
    assert not (dist / "server" / "__pycache__").exists()
    assert not (dist / "server" / ".venv").exists()


def test_serve_needs_a_built_app(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["serve", str(tmp_path)]) == 2
    assert "not a built app" in capsys.readouterr().err


@pytest.fixture
def port_in_use(base_url: str) -> int:
    return int(base_url.rsplit(":", 1)[1])


def test_a_second_server_cannot_take_a_port_in_use(app_path: Path, port_in_use: int) -> None:
    with pytest.raises(OSError):
        make_server(site(app_path, bundle_runtime=False), port_in_use)


def test_connections_opened_before_the_server_accepts_are_all_answered(app_path: Path) -> None:
    # A page opens its runtimes' connections at once; a busy machine accepts them late.
    httpd = make_server(site(app_path, bundle_runtime=False), 0)
    address = ("127.0.0.1", httpd.server_address[1])
    clients: list[socket.socket] = []
    answers: list[object] = []

    def ask(client: socket.socket) -> object:
        try:
            client.sendall(b"GET /config.json HTTP/1.0\r\n\r\n")
            return client.makefile("rb").readline()
        except OSError as error:
            return error

    try:
        for _ in range(32):
            try:
                clients.append(socket.create_connection(address, timeout=2.0))
            except OSError as error:
                answers.append(error)
        threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        answers += [ask(client) for client in clients]
        httpd.shutdown()
    finally:
        for client in clients:
            client.close()
        httpd.server_close()
    assert answers == [b"HTTP/1.0 200 OK\r\n"] * 32


def test_run_names_a_port_in_use(app_path: Path, port_in_use: int, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["run", str(app_path), "--port", str(port_in_use), "--no-open"]) == 1
    assert capsys.readouterr().err == f"port {port_in_use} is already in use; pick another with --port\n"


def test_serve_names_a_port_in_use(tmp_path: Path, port_in_use: int, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "dist" / "site").mkdir(parents=True)
    (tmp_path / "dist" / "site" / "config.json").write_text(json.dumps({"entry": "app.py"}))

    assert main(["serve", str(tmp_path / "dist"), "--port", str(port_in_use)]) == 1
    assert capsys.readouterr().err == f"port {port_in_use} is already in use; pick another with --port\n"


def test_the_page_refers_to_its_files_by_relative_urls(app_path: Path, tmp_path: Path) -> None:
    out = tmp_path / "dist"
    write_site(site(app_path, bundle_runtime=True), out)

    assert 'src="boot.mjs"' in (out / "index.html").read_text()
    boot = (out / "boot.mjs").read_text()
    assert 'from "./host.mjs"' in boot
    assert 'fetchOk("config.json")' in boot


def test_a_missing_app_is_reported(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["run", str(tmp_path / "missing.py"), "--no-open"]) == 2
    assert "app not found" in capsys.readouterr().err


def test_the_runtime_decides_the_target(monkeypatch: pytest.MonkeyPatch) -> None:
    assert not is_web()
    monkeypatch.setattr("sys.platform", "emscripten")
    assert is_web()


def test_an_app_that_imports_a_pyodide_package_has_the_page_load_it(
    app_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app_path.write_text("import numpy\n")
    lock = {"packages": {"numpy": {"name": "numpy", "file_name": "numpy-wasm32.whl", "sha256": "ab", "depends": []}}}
    monkeypatch.setattr(server, "_pyodide_lock", lambda: lock)

    served = site(app_path, bundle_runtime=False)
    built = site(app_path, bundle_runtime=True)

    assert json.loads(server.read(served["config.json"]))["packages"] == ["numpy"]
    assert "pyodide/numpy-wasm32.whl" not in served
    assert "pyodide/numpy-wasm32.whl" in built


def _inspice_lock(library: str) -> dict:
    """A lock where InSpice, as in Pyodide's, depends on a shared library."""
    return {
        "packages": {
            "inspice": {
                "name": "inspice",
                "file_name": "inspice.whl",
                "sha256": "ab",
                "depends": [library],
                "imports": ["InSpice"],
            },
            library: {
                "name": library,
                "file_name": f"{library}.zip",
                "sha256": "cd",
                "depends": [],
                "package_type": "shared_library",
            },
        }
    }


def test_a_built_site_carries_the_licence_of_a_shared_library_it_ships(
    app_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app_path.write_text("import InSpice\n")
    monkeypatch.setattr(server, "_pyodide_lock", lambda: _inspice_lock("libngspice"))

    served = site(app_path, bundle_runtime=False)
    built = site(app_path, bundle_runtime=True)

    assert {"pyodide/inspice.whl", "pyodide/libngspice.zip", "licenses/ngspice-COPYING.txt"} <= set(built)
    assert "licenses/ngspice-COPYING.txt" not in served


def test_a_build_refuses_a_shared_library_of_unknown_licence(app_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app_path.write_text("import InSpice\n")
    monkeypatch.setattr(server, "_pyodide_lock", lambda: _inspice_lock("libunknown"))

    with pytest.raises(RuntimeError, match="'libunknown' is not known"):
        site(app_path, bundle_runtime=True)


def test_an_app_without_such_imports_reads_no_lock(app_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def no_lock() -> dict:
        raise AssertionError("the lock was read")

    monkeypatch.setattr(server, "_pyodide_lock", no_lock)

    config = json.loads(server.read(site(app_path, bundle_runtime=True)["config.json"]))

    assert config["packages"] == []


def test_an_import_added_while_serving_reaches_the_next_page_load(
    app_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lock = {"packages": {"numpy": {"name": "numpy", "file_name": "numpy-wasm32.whl", "sha256": "ab", "depends": []}}}
    monkeypatch.setattr(server, "_pyodide_lock", lambda: lock)
    served = site(app_path, bundle_runtime=False)
    app_path.write_text("import numpy\n")

    assert json.loads(server.read(served["config.json"]))["packages"] == ["numpy"]


_ENTRY_WITH_SERVER = """import nuiitivet.material as nv


@nv.server
def shout(text: str) -> str:
    return text.upper()
"""


def test_a_server_function_in_the_entry_script_answers_to_the_name_the_page_calls(tmp_path: Path) -> None:
    # The page runs the entry script as __main__; the server imports it by its file name.
    entry = tmp_path / "entry_with_server_function.py"
    entry.write_text(_ENTRY_WITH_SERVER)
    try:
        server.load_server_functions(tmp_path, entry.name)
        function = lookup("__main__.shout")

        assert function is not None
        assert function.run({"text": "hi"}, {}, CancelToken()) == "HI"
    finally:
        sys.path.remove(str(tmp_path.resolve()))
        sys.modules.pop(entry.stem, None)
        for name, registered in list(remote_function._functions.items()):
            if registered.fn.__module__ == entry.stem:
                del remote_function._functions[name]
