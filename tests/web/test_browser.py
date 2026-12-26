"""Samples driven in headless Chrome, every one in the same page: one app holds them all, one screen shown at a time.

A page start costs a Pyodide and the framework's import, so the samples share
one. Their screens and functions are copied into the app; the two samples
that both name their functions' module ``jobs`` get a name each. Each check is
a subtest, run in order: the warm workers are counted before any other call.

The page is the built site, Pyodide and CanvasKit included, served by the
framework's own server. The two renders never match pixel for pixel: the
browser draws with CanvasKit and the page's fonts, the desktop with
skia-python and the system's. They are compared by the mean colour of 16 px
blocks, which a font swap leaves alone and a page that painted nothing, or
laid out differently, moves far past the threshold.

The screens are read through the page's Pyodide, and driven with the mouse and
the keyboard, so what the test sees is what the user sees.

Needs the ``browser`` dependency group and a Chromium: ``uv sync --group browser``
and ``uv run playwright install chromium``, or an installed Chrome. Without
them the test skips, unless ``NUIITIVET_BROWSER_TESTS=required`` says CI is
running it.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest
import skia

from nuiitivet.input.codes import MOD_ALT, MOD_CTRL, MOD_SHIFT
from nuiitivet.web.server import load_server_functions, make_server, site

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
HELLO = SAMPLES / "web" / "hello" / "app.py"
WIDTH, HEIGHT = 320, 200
BLOCK = 16
# Measured: the two renders differ in 0.4 % of blocks; a blank page in 9 %.
MAX_DIFFERING_BLOCKS = 0.03
# shutdown() waits out the server's poll interval in progress, half a second by default.
_SHORT_POLL = {"poll_interval": 0.01}
# What the search samples find for their default query, "word1".
WORD1_RESULT = "19 words close to word1"

_REQUIRED = os.environ.get("NUIITIVET_BROWSER_TESTS") == "required"
if _REQUIRED:
    from playwright import sync_api as playwright_api
else:
    playwright_api = pytest.importorskip("playwright.sync_api", reason="the browser dependency group is not installed")


# -- the app -------------------------------------------------------------------

_PARALLEL_JOBS = '''import time
import uuid

import nuiitivet.material as nv

WORKER = uuid.uuid4().hex  # one per Python that imports the module


@nv.worker(parallel=2, warm=True)
def tell(seconds: float) -> str:
    time.sleep(seconds)
    return WORKER
'''

_WHEEL_RECORD = """seen: list[int] = []
"""

# The left half is a wheel handler, the right half a list far longer than the page.
_WHEEL_SCREEN = '''import nuiitivet.material as nv
from record import seen


def build_root() -> nv.Widget:
    surface = nv.Container(width=160, height=200).modifier(
        nv.pointer_input(on_scroll=lambda event: seen.append(event.modifier_keys))
    )
    rows = nv.Column([nv.Text(f"row {index}") for index in range(200)])
    return nv.Row([surface, nv.VerticalScrollable(rows, width=160, height=200, key="feed")])
'''

# The app runs as __main__; the page reaches the screen it shows through a module of its own.
_SHOWN = '''import nuiitivet.material as nv

shown = nv.State("hello")
'''

# A disabled field paints its icon in one colour over the icon's own.
_TINT_SCREEN = '''import nuiitivet.material as nv


def build_root() -> nv.Widget:
    return nv.TextField(leading_icon="search", disabled=True, key="tinted")
'''

# The same symbol outlined and filled, through the font's FILL axis.
_FILL_SCREEN = '''import nuiitivet.material as nv


def build_root() -> nv.Widget:
    return nv.Row([nv.Icon("star", size=48, key="outlined"), nv.Icon("star", size=48, fill=1.0, key="filled")], gap=16)
'''

# The issue's screen: an on_mount override that starts async loading on the running loop.
_MOUNT_SCREEN = '''import asyncio

import nuiitivet.material as nv

loaded = nv.State("waiting")


class MountScreen(nv.ComposableWidget):
    def on_mount(self) -> None:
        super().on_mount()
        try:
            self.load_task = asyncio.get_running_loop().create_task(self.load())
        except RuntimeError as error:
            loaded.value = repr(error)

    async def load(self) -> None:
        await asyncio.sleep(0)
        loaded.value = "loaded"

    def build(self) -> nv.Widget:
        return nv.Text(loaded)
'''

# A hidden screen stays mounted, paints nothing and takes no input.
_APP = '''import nuiitivet.material as nv
import parallel_jobs  # noqa: F401
from dialogs_screen import FileDialogApp
from fill_screen import build_root as fill_screen
from hello import ICON, Counter
from mount_screen import MountScreen
from server_screen import SearchScreen as ServerScreen
from shown import shown
from tint_screen import build_root as tint_screen
from wheel_screen import build_root as wheel_screen
from worker_screen import SearchScreen as WorkerScreen

SCREENS = {
    "hello": Counter,
    "parallel": lambda: nv.Text("parallel"),
    "worker": WorkerScreen,
    "server": ServerScreen,
    "dialogs": FileDialogApp,
    "wheel": wheel_screen,
    "tint": tint_screen,
    "fill": fill_screen,
    "scale": lambda: nv.RasterSurface(width=40, height=40, key="surface"),
    "mount": MountScreen,
}


@nv.worker
def shout(text: str) -> str:
    return text.upper()


def build_root() -> nv.Widget:
    return nv.Stack(
        width="wt",
        height="wt",
        children=[
            nv.Box(child=make(), width="wt", height="wt", key=name).modifier(
                nv.visible(shown.map(lambda current, name=name: current == name))
            )
            for name, make in SCREENS.items()
        ],
    )


def main() -> None:
    title = shown.map(lambda current: f"showing {current}")
    nv.App(nv.Window(content=build_root, width=320, height=200, title=title), icon=ICON).run()


if __name__ == "__main__":
    main()
'''


def _copy(source: Path, target: Path, *replacements: tuple[str, str]) -> None:
    text = source.read_text()
    for old, new in replacements:
        assert old in text, f"{source} no longer holds {old!r}"
        text = text.replace(old, new)
    target.write_text(text)


@pytest.fixture(scope="module")
def page_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """The app's built site, served for the whole module by the process that also answers its server function."""
    root = tmp_path_factory.mktemp("samples")
    _copy(HELLO, root / "hello.py")
    shutil.copy(HELLO.with_name("icon.png"), root / "icon.png")
    worker, server = SAMPLES / "web" / "worker_functions", SAMPLES / "web" / "server_functions"
    _copy(worker / "app.py", root / "worker_screen.py", ("from jobs import", "from worker_jobs import"))
    _copy(worker / "jobs.py", root / "worker_jobs.py")
    _copy(server / "app.py", root / "server_screen.py", ("from jobs import", "from server_jobs import"))
    _copy(server / "jobs.py", root / "server_jobs.py")
    _copy(SAMPLES / "window" / "file_dialogs.py", root / "dialogs_screen.py")
    (root / "parallel_jobs.py").write_text(_PARALLEL_JOBS)
    (root / "record.py").write_text(_WHEEL_RECORD)
    (root / "wheel_screen.py").write_text(_WHEEL_SCREEN)
    (root / "shown.py").write_text(_SHOWN)
    (root / "tint_screen.py").write_text(_TINT_SCREEN)
    (root / "fill_screen.py").write_text(_FILL_SCREEN)
    (root / "mount_screen.py").write_text(_MOUNT_SCREEN)
    (root / "app.py").write_text(_APP)

    modules = load_server_functions(root, "app.py")
    httpd = make_server(site(root / "app.py", bundle_runtime=True), 0)
    threading.Thread(target=httpd.serve_forever, kwargs=_SHORT_POLL, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/"
    httpd.shutdown()
    httpd.server_close()
    for name in modules:
        sys.modules.pop(name, None)
    sys.path.remove(str(root.resolve()))


# -- the page ------------------------------------------------------------------


def _launch(playwright: playwright_api.Playwright) -> playwright_api.Browser:
    """Playwright's Chromium, or the installed Chrome; skip when there is neither."""
    last: Exception | None = None
    for channel in (None, "chrome"):
        try:
            return playwright.chromium.launch(channel=channel) if channel else playwright.chromium.launch()
        except playwright_api.Error as error:
            last = error
    assert last is not None
    if _REQUIRED:
        raise last
    pytest.skip(f"no Chromium to drive: {last}")


@pytest.fixture(scope="module")
def browser() -> Iterator[playwright_api.Browser]:
    with playwright_api.sync_playwright() as playwright:
        browser = _launch(playwright)
        try:
            yield browser
        finally:
            browser.close()


# Keeps every worker handle the page starts, so the test can wait until each has booted.
_KEEP_WORKERS = """
Object.defineProperty(globalThis, "NV_WORKERS", {
  configurable: true,
  set(host) {
    const start = host.start;
    host.started = [];
    host.start = () => {
      const handle = start();
      host.started.push(handle);
      return handle;
    };
    Object.defineProperty(globalThis, "NV_WORKERS", { value: host, writable: true, configurable: true });
  },
});
"""

# The page draws on the animation frame after a change; the second frame begins once that one is done.
_AFTER_NEXT_PAINT = "() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))"

_IN_PAGE = """
from nuiitivet._interaction.perception import _coerce_display, find_targets
from nuiitivet.backends.web.runner import _app
from shown import shown


def _widget(key):
    [screen] = find_targets(_app._main_window.root, key=shown.value)
    [widget] = find_targets(screen, key=key)
    return widget


def text_of(key):
    widget = _widget(key)
    for attr in ("label", "text", "title"):
        display = _coerce_display(getattr(widget, attr, None))
        if display is not None:
            return display
    return None


def center_of(key):
    x, y, w, h = _widget(key).global_layout_rect
    return [x + w / 2, y + h / 2]
"""


class _Page:
    """Drives the running app through the page's Pyodide and Playwright's mouse and keyboard."""

    def __init__(self, page: playwright_api.Page) -> None:
        self.page = page
        self.errors: list[str] = []
        self._errors_read = 0
        # The workers that answered the first calls of the warm function.
        self.first_workers: set[str] = set()
        page.on("pageerror", lambda error: self.errors.append(str(error)))

    def start(self, url: str) -> None:
        self.page.goto(url)
        self.page.wait_for_function("document.body.dataset.state !== undefined", timeout=180_000)
        if self.page.evaluate("document.body.dataset.state") != "running":
            pytest.fail(f"the app did not start: {self.page.evaluate('document.getElementById(`status`).textContent')}")
        self.run(_IN_PAGE)

    def run(self, code: str) -> object:
        return self.page.evaluate("code => NV_PYODIDE.runPython(code)", code)

    def run_async(self, code: str) -> object:
        return self.page.evaluate("code => NV_PYODIDE.runPythonAsync(code)", code)

    def new_errors(self) -> list[str]:
        """What the page raised since the last read."""
        new = self.errors[self._errors_read :]
        self._errors_read = len(self.errors)
        return new

    def show(self, screen: str, width: int, height: int) -> None:
        self.page.set_viewport_size({"width": width, "height": height})
        self.run(f"shown.value = {screen!r}")
        self.page.evaluate(_AFTER_NEXT_PAINT)

    def text(self, key: str) -> str:
        return str(self.run(f"text_of({key!r})"))

    def click(self, key: str) -> None:
        x, y = self.page.evaluate("code => NV_PYODIDE.runPython(code).toJs()", f"center_of({key!r})")
        self.page.mouse.click(x, y)

    def wait_for_text(self, key: str, expected: str, timeout: float = 60.0) -> None:
        self.page.wait_for_function(
            "([code, expected]) => NV_PYODIDE.runPython(code) === expected",
            arg=[f"text_of({key!r})", expected],
            timeout=timeout * 1000,
        )

    def wait_for_text_prefix(self, key: str, prefix: str, timeout: float = 60.0) -> None:
        self.page.wait_for_function(
            "([code, prefix]) => (NV_PYODIDE.runPython(code) ?? '').startsWith(prefix)",
            arg=[f"text_of({key!r})", prefix],
            timeout=timeout * 1000,
        )

    def set_query(self, value: str) -> None:
        self.click("query")
        self.page.keyboard.press("End")
        for _ in range(8):
            self.page.keyboard.press("Backspace")
        self.page.keyboard.type(value)


# -- the checks ----------------------------------------------------------------


def _desktop_render(out: Path) -> None:
    import nuiitivet.material as nv

    spec = importlib.util.spec_from_file_location("_hello_sample", HELLO)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
        nv.App(nv.Window(content=module.Counter, width=WIDTH, height=HEIGHT)).render_to_png(str(out))
    finally:
        sys.modules.pop(spec.name, None)


def _block_means(path: Path) -> list[tuple[float, float, float]]:
    image = skia.Image.open(str(path))
    assert (image.width(), image.height()) == (WIDTH, HEIGHT), (image.width(), image.height())
    data = image.tobytes()
    stride = len(data) // (WIDTH * HEIGHT)
    means = []
    for top in range(0, HEIGHT - BLOCK + 1, BLOCK):
        for left in range(0, WIDTH - BLOCK + 1, BLOCK):
            sums = [0, 0, 0]
            for y in range(top, top + BLOCK):
                row = (y * WIDTH + left) * stride
                for x in range(BLOCK):
                    i = row + x * stride
                    sums[0] += data[i]
                    sums[1] += data[i + 1]
                    sums[2] += data[i + 2]
            count = BLOCK * BLOCK
            means.append((sums[0] / count, sums[1] / count, sums[2] / count))
    return means


def _differing_blocks(a: list[tuple[float, float, float]], b: list[tuple[float, float, float]]) -> float:
    differing = sum(1 for p, q in zip(a, b) if max(abs(x - y) for x, y in zip(p, q)) > 16)
    return differing / len(a)


def _paints_the_hello_sample_as_the_desktop_does(app: _Page, tmp_path: Path) -> None:
    # The sample's icon.png became the favicon, served from the page's own memory.
    icon = app.page.evaluate("document.querySelector('link[rel=icon]')?.href ?? ''")
    assert icon.startswith("blob:"), icon

    app.page.evaluate(_AFTER_NEXT_PAINT)
    app.page.screenshot(path=str(tmp_path / "browser.png"))
    _desktop_render(tmp_path / "desktop.png")

    differing = _differing_blocks(_block_means(tmp_path / "desktop.png"), _block_means(tmp_path / "browser.png"))
    assert differing <= MAX_DIFFERING_BLOCKS, f"{differing:.1%} of {BLOCK} px blocks differ"


_WORKERS_READY = (
    "count => NV_WORKERS.started.length === count && NV_WORKERS.started.every((handle) => handle.ready)"
)

_GATHER = """
import asyncio
import json

from parallel_jobs import tell

json.dumps(await asyncio.gather(tell({seconds}), tell({seconds}), tell({seconds})))
"""


def _a_warm_function_has_its_workers_at_start_and_runs_its_calls_on_them(app: _Page) -> None:
    app.show("parallel", 320, 200)
    expected = min(2, app.page.evaluate("navigator.hardwareConcurrency"))

    # warm=True: the pool holds the ceiling before any call.
    size = app.run("from nuiitivet.remote.worker import web_pool\nweb_pool().size")
    # The second worker boots only once the app runs; until it is ready, the first could take every call.
    app.page.wait_for_function(_WORKERS_READY, arg=expected, timeout=60_000)
    # Three calls, a ceiling of two: two workers at once, and the third call on whichever frees first.
    answers = json.loads(str(app.run_async(_GATHER.format(seconds=0.1))))
    app.first_workers = set(answers)

    assert size == expected
    assert len(answers) == 3
    assert len(set(answers)) == expected


def _a_worker_function_answers_reports_and_cancels_while_the_page_keeps_answering(app: _Page) -> None:
    app.show("worker", 480, 320)

    # Progress while it runs, a click answered meanwhile, and a cancel.
    app.click("search")
    app.wait_for_text("status", "searching")
    app.click("click")
    app.wait_for_text("clicks", "1 clicks", timeout=5.0)
    assert app.text("status") == "searching"
    app.page.wait_for_function("code => NV_PYODIDE.runPython(code) !== '0%'", arg="text_of('progress')", timeout=60_000)
    app.click("cancel")
    app.wait_for_text("status", "cancelled")

    # The result, from a warm worker, while the cancelled one's replacement boots.
    app.click("search")
    app.wait_for_text("status", WORD1_RESULT)

    # A built-in exception, as itself.
    app.set_query("")
    app.click("search")
    app.wait_for_text("status", "type something to look for")

    # Any other exception, as RemoteError.
    app.set_query("a query that is far too long")
    app.click("search")
    app.wait_for_text("status", "QueryTooLong: at most 20 characters")

    # The replacement answers calls beside the worker that was not cancelled.
    app.page.wait_for_function(_WORKERS_READY, arg=len(app.first_workers) + 1, timeout=60_000)
    workers = set(json.loads(str(app.run_async(_GATHER.format(seconds=0.1)))))
    assert len(workers) == len(app.first_workers)
    assert workers - app.first_workers, "no call ran on the replacement"


def _a_server_function_in_a_plain_module_is_answered_by_the_server(app: _Page) -> None:
    app.show("server", 480, 320)

    # The module is in the page as written; the call still goes to the server.
    assert "@nv.server" in str(app.run("open('/nuiitivet/app/server_jobs.py').read()"))
    app.click("search")
    app.wait_for_text("status", WORD1_RESULT)

    # Any other exception, as RemoteError, across the request.
    app.set_query("a query that is far too long")
    app.click("search")
    app.wait_for_text("status", "QueryTooLong: at most 20 characters")

    # A server that does not answer, as ConnectionError.
    app.page.route("**/nv/call/**", lambda route: route.abort())
    app.click("search")
    app.wait_for_text("status", "the server did not answer")
    app.page.unroute("**/nv/call/**")


_NO_GESTURE = """
import nuiitivet.material as nv


async def probe():
    try:
        await nv.FileDialog.open_file()
    except nv.FileDialogError:
        return "FileDialogError"
    return "no error"


await probe()
"""


def _file_dialogs_pick_cancel_and_download(app: _Page, tmp_path: Path) -> None:
    picked = tmp_path / "pic.png"
    picked.write_bytes(bytes(range(256)))
    folder = tmp_path / "photos"
    (folder / "2024").mkdir(parents=True)
    (folder / "notes.md").write_text("notes")
    (folder / "2024" / "a.png").write_bytes(b"a")
    page = app.page
    app.show("dialogs", 640, 240)
    # The sample's heartbeat runs on the browser's clock.
    page.wait_for_function(
        "code => NV_PYODIDE.runPython(code) !== 'UI alive: 0'", arg="text_of('tick')", timeout=10_000
    )

    # Outside a click, the call raises instead of waiting for a picker that never opens.
    # Playwright evaluates with a user gesture, so the browser's own answer is stood in for.
    page.evaluate("Object.defineProperty(navigator, 'userActivation', {value: {isActive: false}, configurable: true})")
    assert app.run_async(_NO_GESTURE) == "FileDialogError"
    page.evaluate("delete navigator.userActivation")

    # One file: a path the app reads, holding what the user picked.
    with page.expect_file_chooser() as chooser_info:
        app.click("open")
    chooser = chooser_info.value
    assert not chooser.is_multiple()
    chooser.set_files(str(picked))
    app.wait_for_text_prefix("result", "open: ")
    shown = app.text("result").removeprefix("open: ")
    assert shown.endswith("/pic.png")
    assert bytes.fromhex(str(app.run(f"open({shown!r}, 'rb').read().hex()"))) == picked.read_bytes()

    # Cancel.
    with page.expect_file_chooser() as chooser_info:
        app.click("open")
    chooser_info.value.set_files([])
    app.wait_for_text("result", "cancelled")

    # Several files.
    with page.expect_file_chooser() as chooser_info:
        app.click("open_many")
    chooser = chooser_info.value
    assert chooser.is_multiple()
    chooser.set_files([str(picked), str(folder / "notes.md")])
    app.wait_for_text("result", "open 2: pic.png, notes.md")

    # A directory: its files, under their own layout.
    with page.expect_file_chooser() as chooser_info:
        app.click("folder")
    chooser_info.value.set_files(str(folder))
    app.wait_for_text_prefix("result", "folder: ")
    shown = app.text("result").removeprefix("folder: ")
    assert shown.endswith("/photos")
    listing = app.run(
        "import pathlib\n"
        f"sorted(str(p.relative_to({shown!r})) for p in pathlib.Path({shown!r}).rglob('*') if p.is_file())"
    )
    assert list(listing) == ["2024/a.png", "notes.md"]  # type: ignore[call-overload]

    # Save: the download carries what the handler wrote, under the default name.
    with page.expect_download() as download_info:
        app.click("save")
    download = download_info.value
    assert download.suggested_filename == "untitled.txt"
    assert Path(download.path()).read_text() == "Saved from the file dialogs sample.\n"
    app.wait_for_text_prefix("result", "save: ")


def _a_wheel_carries_its_modifier_keys_and_an_untaken_ctrl_wheel_stays_the_browsers(app: _Page) -> None:
    page = app.page
    app.show("wheel", 320, 200)
    # Read on the way up from the canvas: whether the page kept each wheel event from the browser.
    page.evaluate("window.kept = []; addEventListener('wheel', (e) => window.kept.push(e.defaultPrevented))")

    def wheel(count: int, held: str = "") -> None:
        """Turn the wheel with ``held`` down, and wait until the page has seen ``count`` wheel events."""
        if held:
            page.keyboard.down(held)
        page.mouse.wheel(0, 100)
        if held:
            page.keyboard.up(held)
        page.wait_for_function("count => window.kept.length === count", arg=count, timeout=10_000)

    # Over the handler: every wheel reaches it with the keys held, Ctrl included.
    page.mouse.move(80, 100)
    wheel(1)
    wheel(2, "Shift")
    wheel(3, "Alt")
    wheel(4, "Control")
    seen = json.loads(str(app.run("import json\nfrom record import seen\njson.dumps(seen)")))

    # Over the list: a plain wheel scrolls it, a Ctrl wheel leaves it where it is.
    page.mouse.move(240, 100)
    wheel(5)
    scrolled = float(str(app.run("str(_widget('feed').scroll_offset)")))
    wheel(6, "Control")
    after_ctrl = float(str(app.run("str(_widget('feed').scroll_offset)")))
    assert not app.new_errors()

    # A dispatch that throws: the page still keeps a plain wheel, or the browser would scroll the page.
    page.evaluate("() => { NV_HOST.onWheel = () => { throw new Error('wheel dispatch down'); }; }")
    with page.expect_event("pageerror"):
        wheel(7)
    kept = page.evaluate("window.kept")

    thrown = app.new_errors()
    assert len(thrown) == 1 and "wheel dispatch down" in thrown[0], thrown
    assert seen == [0, MOD_SHIFT, MOD_ALT, MOD_CTRL]
    assert scrolled > 0
    assert after_ctrl == scrolled
    # Only the Ctrl wheel the list passed up is left to the browser, which zooms the page with it.
    assert kept == [True, True, True, True, True, False, True]


def _a_worker_function_in_the_entry_script_runs(app: _Page) -> None:
    # The page ran the entry script as __main__, and calls the function by that name.
    code = "from nuiitivet.remote.function import lookup\nawait lookup('__main__.shout').call('entry')"
    assert app.run_async(code) == "ENTRY"


def _a_state_title_follows_into_the_tab(app: _Page) -> None:
    app.show("parallel", 320, 200)
    app.page.wait_for_function("document.title === 'showing parallel'", timeout=5_000)


_SPAWN = """
import asyncio
import js
from pyodide.ffi import create_once_callable
from nuiitivet.widgeting import callbacks

ran = set()
kinds = {}


async def _record(where):
    ran.add(where)


def _spawn(where):
    kinds[where] = isinstance(callbacks.spawn_task(_record(where), owner_name="browser test"), asyncio.Task)


_spawn("evaluate")
js.setTimeout(create_once_callable(lambda: _spawn("timer")), 0)
"""


def _a_task_spawned_from_a_browser_callback_runs_at_once(app: _Page) -> None:
    # Pyodide's loop counts as running outside a coroutine, so the work is never dropped.
    app.run(_SPAWN)
    app.page.wait_for_function("code => NV_PYODIDE.runPython(code)", arg="len(ran) == 2", timeout=10_000)
    kinds = json.loads(str(app.run("import json\njson.dumps(kinds)")))

    assert kinds == {"evaluate": True, "timer": True}


def _an_on_mount_override_of_the_first_screen_starts_async_work(app: _Page) -> None:
    app.page.wait_for_function(
        "code => NV_PYODIDE.runPython(code)",
        arg="import mount_screen\nmount_screen.loaded.value == 'loaded'",
        timeout=10_000,
    )


def _darkest_pixel(path: Path, rect: list[float]) -> tuple[int, ...]:
    pixels = skia.Image.open(str(path)).toarray(colorType=skia.kRGBA_8888_ColorType)
    x, y, w, h = (int(round(v)) for v in rect)
    region = pixels[y : y + h, x : x + w, :3].reshape(-1, 3).astype(int)
    return tuple(int(v) for v in region[region.sum(axis=1).argmin()])


def _a_disabled_field_tints_its_icon_as_the_desktop_does(app: _Page, tmp_path: Path) -> None:
    import nuiitivet.material as nv
    from nuiitivet._interaction.perception import find_targets

    app.show("tint", WIDTH, HEIGHT)
    icon_rect = "import json\njson.dumps(_widget('tinted').leading_icon.global_layout_rect)"
    browser_rect = json.loads(str(app.run(icon_rect)))
    app.page.screenshot(path=str(tmp_path / "tint-browser.png"))

    namespace: dict[str, Any] = {}
    exec(_TINT_SCREEN, namespace)
    desktop = nv.App(nv.Window(content=namespace["build_root"], width=WIDTH, height=HEIGHT))
    # Built first, so the tree stays mounted after the render for the rect read below.
    desktop._build_windows()
    desktop.render_to_png(str(tmp_path / "tint-desktop.png"))
    [field] = find_targets(desktop._main_window.root, key="tinted")
    desktop_rect = list(field.leading_icon.global_layout_rect)

    browser = _darkest_pixel(tmp_path / "tint-browser.png", browser_rect)
    desktop_pixel = _darkest_pixel(tmp_path / "tint-desktop.png", desktop_rect)
    assert max(abs(a - b) for a, b in zip(browser, desktop_pixel)) <= 24, (browser, desktop_pixel)


_ONE_FONT_COPY = """
from nuiitivet.material.icon import Icon
from nuiitivet.rendering.skia import typeface_with_variations

base = Icon("star")._load_typeface()
half = typeface_with_variations(base, {"FILL": 0.5})
full = typeface_with_variations(base, {"FILL": 1.0})
half is not full and half._font_provider() is full._font_provider()
"""


def _dark_pixels(path: Path, rect: list[float]) -> int:
    pixels = skia.Image.open(str(path)).toarray(colorType=skia.kRGBA_8888_ColorType)
    x, y, w, h = (int(round(v)) for v in rect)
    region = pixels[y : y + h, x : x + w, :3].reshape(-1, 3).astype(int)
    return int((region.sum(axis=1) < 3 * 128).sum())


def _a_filled_icon_draws_more_ink_than_the_outlined_one(app: _Page, tmp_path: Path) -> None:
    app.show("fill", WIDTH, HEIGHT)
    rect_of = "import json\njson.dumps(_widget({!r}).global_layout_rect)"
    rects = {key: json.loads(str(app.run(rect_of.format(key)))) for key in ("outlined", "filled")}
    app.page.screenshot(path=str(tmp_path / "fill-browser.png"))

    # Measured: the filled star darkens about 1.4 times the pixels of the outlined one; the same glyph, 1.0.
    outlined = _dark_pixels(tmp_path / "fill-browser.png", rects["outlined"])
    filled = _dark_pixels(tmp_path / "fill-browser.png", rects["filled"])
    assert outlined > 0 and filled > 1.25 * outlined, (outlined, filled)

    # Every fill of one font draws from the one copy of the font the page loaded for it.
    assert app.run(_ONE_FONT_COPY) is True


def _a_new_device_pixel_ratio_at_the_same_size_lays_the_window_out_again(app: _Page) -> None:
    app.show("scale", WIDTH, HEIGHT)
    app.run(
        "root_layouts = []\n"
        "_root = _app._main_window.root\n"
        "_root.layout = lambda w, h: (root_layouts.append((w, h)), type(_root).layout(_root, w, h))[1]"
    )
    ratio = "code => NV_PYODIDE.runPython(code)"
    cdp = app.page.context.new_cdp_session(app.page)
    metrics = {"width": WIDTH, "height": HEIGHT, "mobile": False}
    try:
        # A browser zoom or a window moved to a denser display: the ratio changes, the CSS size does not.
        cdp.send("Emulation.setDeviceMetricsOverride", {**metrics, "deviceScaleFactor": 2})
        app.page.wait_for_function(ratio, arg="_widget('surface').pixel_ratio == 2.0", timeout=10_000)
        layouts = json.loads(str(app.run("import json\njson.dumps(root_layouts)")))
    finally:
        cdp.send("Emulation.setDeviceMetricsOverride", {**metrics, "deviceScaleFactor": 1})
        app.run("del _root.layout")
        cdp.detach()
    app.page.wait_for_function(ratio, arg="_widget('surface').pixel_ratio == 1.0", timeout=10_000)

    assert [WIDTH, HEIGHT] in layouts


_STOP_DRAWING = """
from nuiitivet.backends.web import runner

drawn = []
runner._loop._draw = drawn.append
_app._main_window.close()
"""


def _a_closed_main_window_is_drawn_no_more(app: _Page) -> None:
    app.run(_STOP_DRAWING)
    app.page.set_viewport_size({"width": WIDTH + 40, "height": HEIGHT + 40})
    app.page.evaluate(_AFTER_NEXT_PAINT)
    app.page.mouse.click(10, 10)
    app.page.evaluate(_AFTER_NEXT_PAINT)

    assert app.run("len(drawn)") == 0


# The desktop renders are single frames: an animation a widget starts at mount is never meant to run.
@pytest.mark.nuiitivet(clock="real")
def test_the_samples_run_in_a_browser_as_on_the_desktop(
    browser: playwright_api.Browser, page_url: str, tmp_path: Path, subtests: pytest.Subtests
) -> None:
    context = browser.new_context(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
    try:
        context.add_init_script(_KEEP_WORKERS)
        app = _Page(context.new_page())
        app.start(page_url)

        # A failed check may leave a call running or the page's state changed; the checks after it are skipped.
        failed: list[str] = []

        def check(name: str, run: Callable[[], None]) -> None:
            with subtests.test(name):
                if failed:
                    pytest.skip(f"the page is in an unknown state after {failed[0]!r} failed")
                try:
                    run()
                    assert not app.new_errors()
                except pytest.skip.Exception:
                    raise
                except BaseException:
                    failed.append(name)
                    raise

        # In this order: the first paint before any other screen, the warm workers before any other call,
        # the wheel next to last, since it leaves the page's wheel dispatch broken, and the closed window last.
        check("paint", lambda: _paints_the_hello_sample_as_the_desktop_does(app, tmp_path))
        check("warm workers", lambda: _a_warm_function_has_its_workers_at_start_and_runs_its_calls_on_them(app))
        check(
            "worker function",
            lambda: _a_worker_function_answers_reports_and_cancels_while_the_page_keeps_answering(app),
        )
        check("server function", lambda: _a_server_function_in_a_plain_module_is_answered_by_the_server(app))
        check("entry-script worker", lambda: _a_worker_function_in_the_entry_script_runs(app))
        check("state title", lambda: _a_state_title_follows_into_the_tab(app))
        check("spawned tasks", lambda: _a_task_spawned_from_a_browser_callback_runs_at_once(app))
        check("on_mount override", lambda: _an_on_mount_override_of_the_first_screen_starts_async_work(app))
        check("tinted icon", lambda: _a_disabled_field_tints_its_icon_as_the_desktop_does(app, tmp_path))
        check("filled icon", lambda: _a_filled_icon_draws_more_ink_than_the_outlined_one(app, tmp_path))
        check(
            "device pixel ratio",
            lambda: _a_new_device_pixel_ratio_at_the_same_size_lays_the_window_out_again(app),
        )
        check("file dialogs", lambda: _file_dialogs_pick_cancel_and_download(app, tmp_path))
        check(
            "wheel modifiers",
            lambda: _a_wheel_carries_its_modifier_keys_and_an_untaken_ctrl_wheel_stays_the_browsers(app),
        )
        check("closed window", lambda: _a_closed_main_window_is_drawn_no_more(app))
    finally:
        context.close()
