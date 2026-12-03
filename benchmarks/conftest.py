"""Speed gates: tests that measure real time.

They run alone, `uv run pytest benchmarks`, never beside the suite: a machine
busy with other tests stretches what they measure. Each takes the best of
several rounds, so one stall does not fail it.
"""

import pathlib
import sys

import pyglet

# As in tests/conftest.py: no display is needed, and none exists on a headless runner.
pyglet.options["shadow_window"] = False

_ROOT = str(pathlib.Path(__file__).resolve().parents[1])
if _ROOT not in sys.path:
    sys.path.append(_ROOT)


def pytest_configure(config):
    """Name each failed gate where a run on GitHub can be read without a token."""
    from tests.helpers import ci_annotations

    # Registered here: ``pytest_plugins`` is refused outside the top-level conftest.
    if not config.pluginmanager.is_registered(ci_annotations):
        config.pluginmanager.register(ci_annotations)
