"""A session killed while Neovim starts (closing the terminal, a crash) must not leave the
session saver to write a session. Factory-default Neovim with a fake persistence.nvim
(`nvim_fakes.py`)."""

import time

import pytest

import nvim_fakes

pytestmark = pytest.mark.e2e


def wait_for_log(log, word: str, timeout: float = 5) -> list[str]:
    deadline = time.monotonic() + timeout
    while word not in (lines := log.read_text().split()):
        if time.monotonic() > deadline:
            raise AssertionError(f"{word!r} not in the fake's log: {lines}")
        time.sleep(0.02)
    return lines


# LazyVim loads persistence.nvim on BufReadPre. vimgym's placeholder file does not exist, so
# Neovim never fires BufReadPre for it and the session saver is never loaded at all.
def test_the_placeholder_does_not_load_a_session_saver(gym, tmp_path):
    script, log = nvim_fakes.persistence(tmp_path, "cooperative", load_on="BufReadPre")
    t = gym.run("duplicate-line", nvim_args=("--cmd", f"luafile {script}"))
    t.wait_for("GOAL")
    t.send("y", "y", "p")
    t.wait_gone()
    assert "loaded" not in log.read_text().split()
    assert gym.journal()[0]["outcome"] == "clean"


# A saver loaded early (here on BufNewFile, as an eager config might) with Neovim still busy
# loading plugins: the kill lands before any of vimgym's `-c` commands. Only the exit guard,
# given with `--cmd` before the config, can stop the save. It does two things, and each is enough
# on its own: stop() deletes the saver's exit hook before it runs (`cooperative`: the hook never
# runs), and the named buffers are wiped (`stuck`: the hook runs and finds nothing to save).
# Neovim 0.13, killed while this busy, exits without running any exit hook: nothing to save either.
@pytest.mark.parametrize("mode, hook_ran", [("cooperative", False), ("stuck", True)])
def test_a_session_killed_before_its_start_command_saves_no_session(gym, tmp_path, mode,
                                                                     hook_ran):
    script, log = nvim_fakes.persistence(tmp_path, mode, hold_ms=3000)
    t = gym.run("duplicate-line", nvim_args=("--cmd", f"luafile {script}"))
    wait_for_log(log, "loaded")
    t.close()                                           # like closing the terminal
    assert gym.wait_for_nvim_exit(10)
    lines = log.read_text().split()
    assert "save" not in lines
    if "leave" in lines:
        assert ("callback" in lines) == hook_ran


# vimgym's own setup never runs here (it waits for a VeryLazy that never comes).
def test_a_session_killed_before_setup_saves_no_session(gym, tmp_path):
    script, log = nvim_fakes.persistence(tmp_path, "no-lazy-start")
    t = gym.run("duplicate-line", nvim_args=("--cmd", f"luafile {script}"))
    wait_for_log(log, "stop")                           # the start command stopped it
    t.close()
    assert "save" not in wait_for_log(log, "leave")


def test_a_session_killed_at_once_saves_no_session(gym, tmp_path):
    script, log = nvim_fakes.persistence(tmp_path, "cooperative")
    t = gym.run("duplicate-line", nvim_args=("--cmd", f"luafile {script}"))
    t.close()
    time.sleep(2)
    assert "save" not in log.read_text().split()
