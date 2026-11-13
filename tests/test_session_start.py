"""A session start that fails must leave no unprotected editor behind and say so.

Neovim runs headless and factory-default (`--clean`), with a fake persistence.nvim and a fake
clipboard (`nvim_fakes.py`); the real config is never started here.
"""

import json
import os
import subprocess
from pathlib import Path

import pytest

import nvim_fakes
from vimgym import cli, paths, session
from vimgym.exercise import load_library

FIXTURES = Path(__file__).parent / "fixtures" / "exercises"


def start(tmp_path: Path, mode: str, *, extra: tuple[str, ...] = ()):
    """Start a session on duplicate-line headless; returns (exit status, failure text, log)."""
    script, log = nvim_fakes.persistence(tmp_path, mode)
    ex = load_library(FIXTURES).exercises["duplicate-line"]
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps(session.build_spec([ex], "S", tmp_path / "journal.jsonl")))
    work = tmp_path / "vimgym.txt"                     # not created, as session.run does
    command = session.nvim_command(spec, work)
    assert "--clean" in command                         # never the real config here
    failure = tmp_path / "failure"
    result = subprocess.run(
        [command[0], "--headless", "--cmd", f"luafile {script}", *extra, *command[1:]],
        cwd=tmp_path, env={**os.environ, "VIMGYM_SPEC": str(spec),
                           "VIMGYM_FAILURE": str(failure)},
        stdin=subprocess.DEVNULL, capture_output=True, timeout=15)
    text = failure.read_text() if failure.exists() else None
    return result.returncode, text, log.read_text().split()


def test_a_session_that_starts_is_protected_and_quits_normally(tmp_path):
    status, failure, log = start(tmp_path, "cooperative", extra=(
        "--cmd", "lua vim.defer_fn(function() vim.cmd('qall!') end, 1500)"))
    assert (status, failure) == (0, None)
    assert "stop" in log and "save" not in log and "copy" not in log


def test_missing_vimgym_module(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "nvim_runtime", lambda: tmp_path / "nothing-here")
    status, failure, log = start(tmp_path, "cooperative")
    assert status != 0 and "vimgym.session" in failure
    assert "stop" in log and "save" not in log and "leave" in log


@pytest.mark.parametrize("mode, problem", [("stuck", "persistence"), ("clipboard", "clipboard")])
def test_an_editor_that_cannot_be_protected_is_refused(tmp_path, mode, problem):
    status, failure, log = start(tmp_path, mode)
    assert status != 0 and problem in failure and "protect" in failure
    assert "save" not in log and "copy" not in log and "leave" in log


def test_setup_that_never_runs_is_ended_by_the_watchdog(tmp_path, monkeypatch):
    monkeypatch.setattr(session, "SETUP_TIMEOUT_MS", 500)
    status, failure, log = start(tmp_path, "no-lazy-start")
    assert status != 0 and "did not start" in failure
    assert "stop" in log and "save" not in log and "leave" in log


def test_the_placeholder_file_is_not_created(cli_env, monkeypatch):
    # Neovim fires no BufReadPre for a file that does not exist, and LazyVim loads
    # persistence.nvim on BufReadPre.
    seen = []
    def run(command, cwd, env):
        seen.append(Path(command[-1]).exists())
        return subprocess.CompletedProcess(command, 0)
    monkeypatch.setattr(session, "run", REAL_RUN)
    monkeypatch.setattr(session.subprocess, "run", run)
    cli.main(["duplicate-line"])
    assert seen == [False]


# The command line: what Python makes of a failed start.

def fake_nvim(status: int, failure: str | None):
    def run(command, cwd, env):
        if failure is not None:
            Path(env["VIMGYM_FAILURE"]).write_text(failure + "\nstack traceback: ...\n")
        return subprocess.CompletedProcess(command, status)
    return run


@pytest.mark.parametrize("status, failure, message", [
    (3, "module 'vimgym.session' not found", "module 'vimgym.session' not found"),
    (1, None, "Neovim exited with status 1"),
])
def test_a_failed_start_is_reported_not_summarised(cli_env, monkeypatch, capsys, status, failure,
                                                   message):
    monkeypatch.setattr(session, "run", REAL_RUN)
    monkeypatch.setattr(session.subprocess, "run", fake_nvim(status, failure))
    assert cli.main(["duplicate-line"]) == 1
    out, err = capsys.readouterr()
    assert "done" not in out
    assert err.count("\n") == 1 and err.startswith("vimgym: ") and message in err


REAL_RUN = session.run
