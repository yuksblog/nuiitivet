import pathlib
import sys
import warnings

import pyglet
import pytest

# The pytester fixture drives the sub-sessions in tests/testing/test_plugin.py.
# ci_annotations names each failed test where a run on GitHub can be read without a token.
pytest_plugins = ["pytester", "tests.helpers.ci_annotations"]

# Importing pyglet.window creates a shadow window, which needs a display
# connection and raises NoSuchDisplayException under headless CI. Tests never
# open a real window, so disable it before any test module imports pyglet.window.
pyglet.options["shadow_window"] = False


_ROOT = pathlib.Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
_SRC_STR = str(_SRC)
if _SRC_STR not in sys.path:
    sys.path.insert(0, _SRC_STR)
# A worker process imports a test's module by name; it inherits sys.path, not pytest's import hooks.
_ROOT_STR = str(_ROOT)
if _ROOT_STR not in sys.path:
    sys.path.append(_ROOT_STR)


# Silence skia deprecation warnings during tests (font-related deprecations).
# Target DeprecationWarning originating from the `skia` module. This keeps
# the test output clean while still showing other relevant warnings.
warnings.filterwarnings(
    "ignore",
    category=DeprecationWarning,
    module=r"^skia(\.|$)",
)


# Some versions of skia-python may emit warnings coming from extension
# modules where the module name isn't exactly 'skia'. Also ignore Deprecation
# messages that explicitly mention 'skia' in the message as a fallback.
warnings.filterwarnings(
    "ignore",
    message=r".*skia.*is deprecated.*",
    category=DeprecationWarning,
)

# Specific filter: some skia versions emit a DeprecationWarning about the
# "Default typeface" (message originates when calling skia.Typeface()).
# Silence that specific upstream deprecation to keep test output clean.
warnings.filterwarnings(
    "ignore",
    message=r".*Default typeface.*",
    category=DeprecationWarning,
)


# No autouse isolation fixture lives here. The nuiitivet.testing pytest plugin
# (registered via the pytest11 entry point) installs a HarnessClock and resets
# the framework's process-global state around every test — we run on the
# isolation we ship, so a regression there breaks this suite first. The
# fixture that cancelled leaked _ThreadClock timers and the one that
# restored the App roots (since made per-instance) are both superseded.


@pytest.fixture
def mobile_form_factor(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make "mobile" the default form factor, for a test that asserts the MD3 baseline geometry."""
    from nuiitivet.material.theme import form_factor

    monkeypatch.setattr(form_factor, "DEFAULT_FORM_FACTOR", "mobile")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    # worksteal hands each worker a run of this list and steals from the runs' ends, so the head
    # starts at once. The browser test is the longest; started last, it would hold the run open.
    items.sort(key=lambda item: not item.nodeid.startswith("tests/web/test_browser.py::"))
