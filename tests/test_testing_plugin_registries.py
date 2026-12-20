"""Verify pytest plugin restores @server/@worker and extra cache-clearer registries per test."""
from __future__ import annotations

from nuiitivet.remote import function as remote_function
from nuiitivet.remote import scope as remote_scope
from nuiitivet.remote import server, worker
from nuiitivet.rendering.skia import font as skia_font


def _ephemeral_server_fn(x: int) -> int:
    return x + 1


def _ephemeral_worker_fn(x: int) -> int:
    return x * 2


def _dummy_clearer() -> None:
    pass


def test_register_ephemeral_entries_in_first_test() -> None:
    server(_ephemeral_server_fn)
    worker(_ephemeral_worker_fn)
    remote_scope.server_only()
    skia_font.register_typeface_cache_clearer(_dummy_clearer)

    assert any(name.endswith("._ephemeral_server_fn") for name in remote_function._functions)
    assert any(name.endswith("._ephemeral_worker_fn") for name in remote_function._functions)
    assert remote_scope.is_server_only(__name__)
    assert _dummy_clearer in skia_font._EXTRA_CACHE_CLEARERS


def test_ephemeral_entries_do_not_leak_to_next_test() -> None:
    assert not any(name.endswith("._ephemeral_server_fn") for name in remote_function._functions)
    assert not any(name.endswith("._ephemeral_worker_fn") for name in remote_function._functions)
    assert not remote_scope.is_server_only(__name__)
    assert _dummy_clearer not in skia_font._EXTRA_CACHE_CLEARERS
