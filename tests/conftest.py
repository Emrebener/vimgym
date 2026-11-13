import json
import os
import shutil
from pathlib import Path

import pytest

from vimgym import cli, session

FIXTURES = Path(__file__).parent / "fixtures" / "exercises"


def pytest_runtest_setup(item):
    # Every real-config start is a start of Emre's own editor: it appends to his Neovim logs and
    # can trigger lazy.nvim's update check. So those tests run only when asked for.
    if item.get_closest_marker("realconfig") and os.environ.get("VIMGYM_REALCONFIG") != "1":
        pytest.skip("real-config test; set VIMGYM_REALCONFIG=1 to run it")


@pytest.fixture(autouse=True)
def _safe_by_default(request, tmp_path, monkeypatch):
    """Every test gets a temporary state dir, and factory-default Neovim unless it is marked
    `realconfig`; a test that forgets to set either still cannot reach the real ones."""
    monkeypatch.setenv("VIMGYM_STATE_DIR", str(tmp_path / "default-state"))
    if request.node.get_closest_marker("realconfig"):
        monkeypatch.delenv("VIMGYM_NVIM_CLEAN", raising=False)
    else:
        monkeypatch.setenv("VIMGYM_NVIM_CLEAN", "1")


class CliEnv:
    """A copy of the fixture library, an empty state dir, and a fake `session.run`."""

    def __init__(self, tmp_path: Path):
        self.exercises = tmp_path / "exercises"
        shutil.copytree(FIXTURES, self.exercises)
        self.state_dir = tmp_path / "state"
        self.ran = None          # the exercises the last session was given
        self.entries = []        # what the next session journals and returns

    def run(self, exercises, store):
        self.ran = list(exercises)
        self.write_journal(self.entries)
        return list(self.entries), []

    def add_file(self, relative: str, text: str) -> None:
        path = self.exercises / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def write_journal(self, entries) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        with (self.state_dir / "journal.jsonl").open("a", encoding="utf-8") as f:
            for e in entries:
                f.write(json.dumps(e) + "\n")


@pytest.fixture
def cli_env(tmp_path, monkeypatch):
    env = CliEnv(tmp_path)
    monkeypatch.setenv("VIMGYM_STATE_DIR", str(env.state_dir))
    monkeypatch.setenv("VIMGYM_EXERCISES", str(env.exercises))
    monkeypatch.setattr(session, "run", env.run)
    monkeypatch.setattr(cli.shutil, "which", lambda name: f"/usr/bin/{name}")
    return env
