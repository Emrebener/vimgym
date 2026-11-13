import os
import shlex
import shutil
import signal
import sys
import time
from pathlib import Path

import pytest

from vimgym.state import Store

from .tmux import Tmux

FIXTURES = Path(__file__).parents[1] / "fixtures" / "exercises"
NVIM_START_SECONDS = 20


class Gym:
    """Starts vimgym sessions in tmux against the fixture library and a temporary state dir."""

    def __init__(self, tmp_path: Path, clean: bool = True):
        self.tmp_path = tmp_path
        self.clean = clean
        self.state_dir = tmp_path / "state"
        self.exercises = FIXTURES
        self.state_home: Path | None = None     # XDG_STATE_HOME for Neovim; None: the real one
        self._started: list[Tmux] = []
        self._nvim: list[tuple[int, bytes]] = []  # (pid, command line) of each Neovim started

    def command(self, *args: str, nvim_args: tuple[str, ...] = ()) -> list[str]:
        """The command line `run` starts. The environment is set by `env` in the command itself:
        the shared tmux server keeps the environment of whichever test started it (with
        VIMGYM_NVIM_CLEAN=1, tests/conftest.py), and tmux gives a new pane its client's PATH
        whatever `-e PATH=` says."""
        temp = self.tmp_path / "tmp"
        temp.mkdir(exist_ok=True)
        command = ["env"]
        if self.clean:
            command.append("VIMGYM_NVIM_CLEAN=1")
        else:
            command += ["-u", "VIMGYM_NVIM_CLEAN"]
        command += [f"VIMGYM_STATE_DIR={self.state_dir}", f"VIMGYM_EXERCISES={self.exercises}",
                    f"TMPDIR={temp}"]     # session files land here even if the session is killed
        if self.state_home is not None:
            command.append(f"XDG_STATE_HOME={self.state_home}")
        if nvim_args:
            if not self.clean:
                raise ValueError("an nvim wrapper is for factory-default Neovim only")
            command.append(f"PATH={self._wrapper(nvim_args)}:{os.environ['PATH']}")
        return [*command, sys.executable, "-m", "vimgym", *args]

    def run(self, *args: str, width: int = 120, height: int = 40,
            nvim_args: tuple[str, ...] = ()) -> Tmux:
        """Start `vimgym args...`. `nvim_args` go in front of vimgym's own Neovim arguments,
        through an `nvim` wrapper put first on PATH (factory-default Neovim only).

        Every Neovim this starts is checked: `--clean` must be on its command line unless this
        is a real-config Gym, and must not be on it if it is."""
        t = Tmux()
        self._started.append(t)
        t.start(shlex.join(self.command(*args, nvim_args=nvim_args)), {}, width=width,
                height=height)
        if self.clean:
            assert_clean_start(t)
        else:
            assert_real_config_start(t)
        self._nvim += _nvim_processes(t)
        return t

    def wait_for_nvim_exit(self, timeout: float) -> bool:
        """Wait until every Neovim this Gym started has exited; False on timeout."""
        deadline = time.monotonic() + timeout
        while any(_alive(p) for p in self._nvim):
            if time.monotonic() > deadline:
                return False
            time.sleep(0.05)
        return True

    def _wrapper(self, nvim_args: tuple[str, ...]) -> Path:
        directory = self.tmp_path / "nvim-wrapper"
        directory.mkdir(exist_ok=True)
        wrapper = directory / "nvim"
        wrapper.write_text(f'#!/bin/sh\nexec {shlex.join([shutil.which("nvim"), *nvim_args])} '
                           '"$@"\n', encoding="utf-8")
        wrapper.chmod(0o755)
        return directory

    def journal(self) -> list[dict]:
        """Every recorded entry: history first (ingested), then the journal."""
        store = Store(self.state_dir)
        return store.read_history() + store.read_journal()

    def progress(self) -> dict:
        """The saved progress, by exercise id."""
        return Store(self.state_dir).load()

    def close(self) -> None:
        """Close every tmux session, then end any Neovim that outlived its terminal (a server
        whose UI was killed can stay, blocked, e.g. in lazy.nvim's update check). SIGKILL runs no
        exit hook, so it writes nothing."""
        for t in self._started:
            t.close()
        if not self.wait_for_nvim_exit(5):
            for process in self._nvim:
                if _alive(process):
                    os.kill(process[0], signal.SIGKILL)


def _descendants(pid: int) -> list[int]:
    """Every process below `pid`, from /proc."""
    children: dict[int, list[int]] = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry / "stat").read_text()
        except OSError:
            continue
        parent = int(stat.rsplit(")", 1)[1].split()[1])
        children.setdefault(parent, []).append(int(entry.name))
    found, todo = [], [pid]
    while todo:
        for child in children.get(todo.pop(), []):
            found.append(child)
            todo.append(child)
    return found


def _nvim_processes(t: Tmux) -> list[tuple[int, bytes]]:
    """(pid, raw command line) of the Neovim processes (the UI and its server) running in `t`."""
    pane = t._tmux("display-message", "-p", "-t", t.name, "#{pane_pid}").stdout.strip()
    if not pane.isdigit():
        return []
    found = []
    for pid in [int(pane), *_descendants(int(pane))]:   # the shell may exec the command itself
        try:
            if Path(os.readlink(f"/proc/{pid}/exe")).name != "nvim":
                continue
            found.append((pid, Path(f"/proc/{pid}/cmdline").read_bytes()))
        except OSError:
            continue
    return found


def _alive(process: tuple[int, bytes]) -> bool:
    """Whether that very process (not a later one with its pid) still runs."""
    try:
        return Path(f"/proc/{process[0]}/cmdline").read_bytes() == process[1]
    except OSError:
        return False


def _nvim_command_lines(t: Tmux) -> list[list[str]]:
    """The command lines of the Neovim processes running in `t`."""
    return [raw.decode(errors="replace").split("\0")[:-1] for _, raw in _nvim_processes(t)]


def _wait_for_nvim(t: Tmux) -> list[list[str]]:
    """The Neovim command lines in `t` once one runs; empty if the command ended first."""
    deadline = time.monotonic() + NVIM_START_SECONDS
    while not (lines := _nvim_command_lines(t)):
        if t.gone():
            return []
        if time.monotonic() > deadline:
            raise AssertionError(f"no Neovim process started. Screen:\n{t.screen()}")
        time.sleep(0.02)
    return lines


def assert_real_config_start(t: Tmux) -> None:
    """Fail unless the session's Neovim was started without `--clean`: a real-config test that
    silently ran factory-default Neovim would prove nothing."""
    lines = _wait_for_nvim(t)
    if not lines:
        raise AssertionError(f"no Neovim process started. Screen:\n{t.screen()}")
    clean = [line for line in lines if "--clean" in line]
    if clean:
        t.close()
        raise AssertionError(f"a real-config session started Neovim with --clean: {clean}")


def assert_clean_start(t: Tmux) -> None:
    """Stop the session at once and fail if its Neovim runs without `--clean`, that is with the
    real config, in a test that is not meant to."""
    real = [line for line in _wait_for_nvim(t) if "--clean" not in line]
    if real:
        t.close()
        raise AssertionError(f"a factory-default session started Neovim without --clean: {real}")


@pytest.fixture
def gym(tmp_path):
    for tool in ("tmux", "nvim"):
        if shutil.which(tool) is None:
            pytest.skip(f"{tool} is not installed")
    g = Gym(tmp_path)
    yield g
    g.close()


@pytest.fixture
def real_gym(tmp_path):
    """Like `gym`, but Neovim runs with Emre's real LazyVim config."""
    if not (Path.home() / ".config" / "nvim" / "lazyvim.json").is_file():
        pytest.skip("~/.config/nvim is not a LazyVim config")
    for tool in ("tmux", "nvim", "wl-paste"):
        if shutil.which(tool) is None:
            pytest.skip(f"{tool} is not installed")
    g = Gym(tmp_path, clean=False)
    yield g
    g.close()
