import os
import shlex
import shutil
import sys
from pathlib import Path

import pytest

from vimgym.state import Store

from .tmux import Tmux

FIXTURES = Path(__file__).parents[1] / "fixtures" / "exercises"


class Gym:
    """Starts vimgym sessions in tmux against the fixture library and a temporary state dir."""

    def __init__(self, tmp_path: Path, clean: bool = True):
        self.tmp_path = tmp_path
        self.clean = clean
        self.state_dir = tmp_path / "state"
        self._started: list[Tmux] = []

    def run(self, *args: str, width: int = 120, height: int = 40) -> Tmux:
        temp = self.tmp_path / "tmp"
        temp.mkdir(exist_ok=True)
        env = {
            "VIMGYM_STATE_DIR": str(self.state_dir),
            "VIMGYM_EXERCISES": str(FIXTURES),
            "TMPDIR": str(temp),          # session files land here even if the session is killed
        }
        if self.clean:
            env["VIMGYM_NVIM_CLEAN"] = "1"
        command = shlex.join([sys.executable, "-m", "vimgym", *args])
        t = Tmux()
        self._started.append(t)
        t.start(command, env, width=width, height=height)
        return t

    def journal(self) -> list[dict]:
        """Every recorded entry: history first (ingested), then the journal."""
        store = Store(self.state_dir)
        return store.read_history() + store.read_journal()

    def progress(self) -> dict:
        """The saved progress, by exercise id."""
        return Store(self.state_dir).load()

    def close(self) -> None:
        for t in self._started:
            t.close()


@pytest.fixture
def gym(tmp_path):
    for tool in ("tmux", "nvim"):
        if shutil.which(tool) is None:
            pytest.skip(f"{tool} is not installed")
    g = Gym(tmp_path)
    yield g
    g.close()


def pytest_runtest_setup(item):
    # Every real-config start is a start of Emre's own editor: it appends to his Neovim logs and
    # can trigger lazy.nvim's update check. So those tests run only when asked for.
    if item.get_closest_marker("realconfig") and os.environ.get("VIMGYM_REALCONFIG") != "1":
        pytest.skip("real-config test; set VIMGYM_REALCONFIG=1 to run it")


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
