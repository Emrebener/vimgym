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

    def __init__(self, tmp_path: Path):
        self.tmp_path = tmp_path
        self.state_dir = tmp_path / "state"
        self._started: list[Tmux] = []

    def run(self, *args: str, width: int = 120, height: int = 40) -> Tmux:
        temp = self.tmp_path / "tmp"
        temp.mkdir(exist_ok=True)
        env = {
            "VIMGYM_STATE_DIR": str(self.state_dir),
            "VIMGYM_EXERCISES": str(FIXTURES),
            "VIMGYM_NVIM_CLEAN": "1",
            "TMPDIR": str(temp),          # session files land here even if the session is killed
        }
        command = shlex.join([sys.executable, "-m", "vimgym.session_dev", *args])
        t = Tmux()
        self._started.append(t)
        t.start(command, env, width=width, height=height)
        return t

    def journal(self) -> list[dict]:
        """Every recorded entry: history first (ingested), then the journal."""
        store = Store(self.state_dir)
        return store.read_history() + store.read_journal()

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
