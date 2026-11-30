"""Tests for opening a path with the OS default handler.

``os.posix_spawn``, ``os.waitpid``, ``os.startfile`` and the launcher lookup
are faked, so every platform's dispatch runs on any host and nothing is ever
launched. The background thread is replaced by one that runs its target when
started.
"""

from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest

import nuiitivet.platform.shell_open as so
from nuiitivet.platform.desktop import Desktop

_PID = 4242


class FakeOS:
    """Records spawns, reaps, ``startfile`` paths and started threads."""

    def __init__(self, error: Exception | None) -> None:
        self.error = error
        self.spawned: list[list[str]] = []
        self.spawn_kwargs: list[dict[str, Any]] = []
        self.reaped: list[int] = []
        self.started: list[str] = []
        self.threads: list[dict[str, Any]] = []
        self.com_entered = 0

    def posix_spawn(self, path: str, argv: list[str], env: Any, **kwargs: Any) -> int:
        self.spawned.append(list(argv))
        self.spawn_kwargs.append(kwargs)
        if self.error is not None:
            raise self.error
        return _PID

    def waitpid(self, pid: int, options: int) -> tuple[int, int]:
        self.reaped.append(pid)
        return pid, 0

    def startfile(self, path: str) -> None:
        self.started.append(path)
        if self.error is not None:
            raise self.error

    @contextmanager
    def com_apartment(self) -> Iterator[None]:
        self.com_entered += 1
        yield

    def thread(self, *, target: Callable[[], None], **kwargs: Any) -> Any:
        self.threads.append(kwargs)
        return _InlineThread(target)


class _InlineThread:
    def __init__(self, target: Callable[[], None]) -> None:
        self._target = target

    def start(self) -> None:
        self._target()


@pytest.fixture
def fake_os(monkeypatch: pytest.MonkeyPatch):
    def install(
        platform: str, error: Exception | None = None, installed: bool = True
    ) -> FakeOS:
        fake = FakeOS(error)
        monkeypatch.setattr(so.sys, "platform", platform)
        monkeypatch.setattr(so.os, "posix_spawn", fake.posix_spawn, raising=False)
        monkeypatch.setattr(so.os, "waitpid", fake.waitpid)
        monkeypatch.setattr(so.os, "startfile", fake.startfile, raising=False)
        monkeypatch.setattr(so.threading, "Thread", fake.thread)
        monkeypatch.setattr(so, "_com_apartment", fake.com_apartment)
        monkeypatch.setattr(
            so.shutil, "which", lambda cmd: f"/usr/bin/{cmd}" if installed else None
        )
        return fake

    return install


@pytest.fixture
def target(request: pytest.FixtureRequest, tmp_path: Path) -> Path:
    if request.param == "folder":
        return tmp_path
    path = tmp_path / "log.txt"
    path.touch()
    return path


@pytest.mark.parametrize("target", ["folder", "file"], indirect=True)
def test_macos_opens_with_open(fake_os, target: Path):
    fake = fake_os("darwin")
    Desktop.open(target)
    assert fake.spawned == [["/usr/bin/open", str(target)]]
    assert fake.started == []


@pytest.mark.parametrize("target", ["folder", "file"], indirect=True)
def test_linux_opens_with_xdg_open(fake_os, target: Path):
    fake = fake_os("linux")
    Desktop.open(str(target))
    assert fake.spawned == [["/usr/bin/xdg-open", str(target)]]


@pytest.mark.parametrize("target", ["folder", "file"], indirect=True)
def test_windows_opens_with_startfile_on_a_thread(fake_os, target: Path):
    fake = fake_os("win32")
    Desktop.open(target)
    assert fake.started == [str(target)]
    assert fake.com_entered == 1
    assert fake.threads[0]["daemon"] is True
    assert fake.spawned == []


def test_relative_path_is_made_absolute(fake_os, tmp_path: Path, monkeypatch):
    (tmp_path / "-r").mkdir()
    monkeypatch.chdir(tmp_path)
    fake = fake_os("linux")
    Desktop.open("-r")
    assert fake.spawned == [["/usr/bin/xdg-open", os.path.join(os.getcwd(), "-r")]]


@pytest.mark.parametrize("platform", ["darwin", "linux", "win32"])
def test_missing_path_raises_before_launching(fake_os, tmp_path: Path, platform: str):
    fake = fake_os(platform)
    with pytest.raises(FileNotFoundError):
        Desktop.open(tmp_path / "missing")
    assert fake.spawned == []
    assert fake.threads == []


def test_missing_launcher_raises_oserror(fake_os, tmp_path: Path):
    fake = fake_os("linux", installed=False)
    with pytest.raises(OSError, match="xdg-open") as info:
        Desktop.open(tmp_path)
    assert not isinstance(info.value, FileNotFoundError)
    assert fake.spawned == []


def test_spawn_failure_reaches_the_caller(fake_os, tmp_path: Path):
    fake_os("darwin", error=PermissionError("not executable"))
    with pytest.raises(PermissionError):
        Desktop.open(tmp_path)


def test_spawned_launcher_is_detached_and_reaped_off_the_caller(fake_os, tmp_path: Path):
    fake = fake_os("darwin")
    Desktop.open(tmp_path)
    kwargs = fake.spawn_kwargs[0]
    assert kwargs["setpgroup"] == 0
    assert [action[2] for action in kwargs["file_actions"]] == [0, 1, 2]
    assert fake.threads[0]["daemon"] is True
    assert fake.reaped == [_PID]


def test_every_windows_launch_failure_is_logged_not_raised(fake_os, tmp_path: Path, caplog):
    fake_os("win32", error=OSError("no handler"))
    first = tmp_path / "a.xyz"
    second = tmp_path / "b.xyz"
    first.touch()
    second.touch()
    with caplog.at_level(logging.ERROR, logger=so.logger.name):
        Desktop.open(first)
        Desktop.open(second)
    messages = [record.getMessage() for record in caplog.records]
    assert messages == [f"could not open {first}", f"could not open {second}"]


def test_browser_does_nothing(fake_os, tmp_path: Path):
    fake = fake_os("emscripten")
    Desktop.open(tmp_path / "missing")
    assert fake.spawned == []
    assert fake.threads == []


@pytest.mark.skipif(not hasattr(os, "posix_spawn"), reason="POSIX only")
def test_real_spawn_runs_in_its_own_process_group_and_is_reaped():
    pid = so._spawn("/bin/sleep", "1")
    assert os.getpgid(pid) == pid
    assert os.getpgid(pid) != os.getpgrp()
    so._reap(pid)
    with pytest.raises(ChildProcessError):
        os.waitpid(pid, 0)
