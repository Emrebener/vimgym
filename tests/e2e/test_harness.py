"""The e2e harness's guards on how Neovim was started.

No Neovim runs here: the "nvim" is a copy of the shell, started by its absolute path, so nothing
can fall back to the real binary. It sleeps; its command line carries `--clean` or not.
"""

import os
import shlex
import shutil

import pytest

from .conftest import Gym, assert_clean_start, assert_real_config_start
from .tmux import Tmux

pytestmark = pytest.mark.e2e


@pytest.fixture
def fake_nvim(tmp_path):
    """Start a process that looks like Neovim to the guards, with `args` on its command line."""
    stub = tmp_path / "stub" / "nvim"
    stub.parent.mkdir()
    shutil.copy(os.path.realpath("/bin/sh"), stub)
    started = []

    def start(*args: str) -> Tmux:
        t = Tmux()
        started.append(t)
        # `; :` keeps the shell from replacing itself with `sleep`.
        t.start(shlex.join([str(stub), "-c", "sleep 5; :", *args]), {})
        return t
    yield start
    for t in started:
        t.close()


def test_real_config_guard_rejects_clean_neovim(fake_nvim):
    with pytest.raises(AssertionError, match="--clean"):
        assert_real_config_start(fake_nvim("--clean"))
    assert_real_config_start(fake_nvim("-n"))


def test_clean_guard_rejects_neovim_without_clean(fake_nvim):
    t = fake_nvim("-n")
    with pytest.raises(AssertionError, match="without --clean"):
        assert_clean_start(t)
    assert not t.started                                # stopped at once
    assert_clean_start(fake_nvim("--clean"))


def test_environment_is_set_inside_the_command(tmp_path):
    clean = Gym(tmp_path).command("duplicate-line")
    assert clean[:2] == ["env", "VIMGYM_NVIM_CLEAN=1"]
    real = Gym(tmp_path, clean=False).command("duplicate-line")
    assert real[:3] == ["env", "-u", "VIMGYM_NVIM_CLEAN"]
    with pytest.raises(ValueError):
        Gym(tmp_path, clean=False).command("duplicate-line", nvim_args=("--cmd", "x"))
