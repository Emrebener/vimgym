import json
import subprocess
from pathlib import Path

import pytest

from vimgym import cli, session
from vimgym.state import Store

FIXTURES = Path(__file__).parent / "fixtures" / "exercises"


def entry(id, outcome, keys=("a", "b"), seconds=1.5, at="2026-11-13T10:00:00"):
    return {"session": "S1", "id": id, "outcome": outcome, "keys": list(keys),
            "seconds": seconds, "at": at}


def test_default_session_size_is_eight_or_fewer(cli_env):
    assert cli.main([]) == 0
    assert len(cli_env.ran) == 7                    # only seven fixtures exist

def test_default_session_size_is_eight(cli_env):
    text = (FIXTURES / "yank-put" / "duplicate-line.toml").read_text()
    for n in range(3):
        cli_env.add_file(f"extra/copy-{n}.toml", text)
    assert cli.main([]) == 0
    assert len(cli_env.ran) == 8

def test_count_and_topic(cli_env):
    cli.main(["-n", "1"]); assert len(cli_env.ran) == 1
    cli.main(["substitution"]); assert [e.id for e in cli_env.ran] == ["prepend-list"]

def test_unknown_selector(cli_env, capsys):
    assert cli.main(["substituton"]) == 2
    err = capsys.readouterr().err
    assert "substituton" in err and "substitution" in err and "Traceback" not in err
    assert cli_env.ran is None

@pytest.mark.parametrize("bad", ["0", "-3", "x"])
def test_bad_count(cli_env, bad):
    with pytest.raises(SystemExit) as e:
        cli.main(["-n", bad])
    assert e.value.code == 2

def test_session_results_are_saved_and_summarised(cli_env, capsys):
    cli_env.entries = [entry("prepend-list", "with_solution"), entry("duplicate-line", "dropped")]
    cli.main(["prepend-list", "duplicate-line"])
    out = capsys.readouterr().out
    assert "with solution" in out and "dropped" in out
    assert "select the whole current line" in out   # steps repeated for a with-solution result
    progress = Store(cli_env.state_dir).load()
    assert progress["prepend-list"].interval == 1 and progress["duplicate-line"].dropped

def test_list_shows_state_label_and_due(cli_env, capsys):
    cli_env.entries = [entry("prepend-list", "clean")]
    cli.main(["prepend-list"]); capsys.readouterr()
    cli.main(["list"])
    out = capsys.readouterr().out
    assert "substitution" in out and "prepend-list" in out and "solid" in out and "core" in out
    assert "new" in out
    assert "2026-11-27" in out                      # 14 days after the clean pass

def test_restore(cli_env, capsys):
    cli_env.entries = [entry("prepend-list", "dropped")]
    cli.main(["prepend-list"])
    assert cli.main(["restore", "prepend-list"]) == 0
    assert not Store(cli_env.state_dir).load()["prepend-list"].dropped
    assert cli.main(["restore", "nope"]) == 2

def test_restore_unknown_id_names_close_matches(cli_env, capsys):
    assert cli.main(["restore", "prepend-lst"]) == 2
    err = capsys.readouterr().err
    assert "prepend-lst" in err and "prepend-list" in err and "Traceback" not in err

def test_bad_exercise_file_is_reported_not_fatal(cli_env, capsys, tmp_path):
    cli_env.add_file("misc/broken.toml", "title = ")
    assert cli.main(["-n", "2"]) == 0
    assert "broken.toml" in capsys.readouterr().err

def test_leftover_journal_is_ingested_on_any_command(cli_env):
    cli_env.write_journal([entry("prepend-list", "clean")])
    cli.main(["list"])
    assert Store(cli_env.state_dir).load()["prepend-list"].interval == 14

def test_leftover_journal_is_saved_even_if_the_command_then_fails(cli_env):
    cli_env.write_journal([entry("prepend-list", "clean")])
    assert cli.main(["substituton"]) == 2
    store = Store(cli_env.state_dir)
    assert store.load()["prepend-list"].interval == 14 and store.read_journal() == []

def test_every_ingest_is_saved_at_once(cli_env, monkeypatch):
    calls = []
    for name in ("ingest", "save"):
        original = getattr(Store, name)
        def spy(self, *args, _original=original, _name=name, **kwargs):
            calls.append(_name)
            return _original(self, *args, **kwargs)
        monkeypatch.setattr(Store, name, spy)
    cli_env.entries = [entry("prepend-list", "clean")]
    cli.main(["prepend-list"])
    assert calls == ["ingest", "save", "ingest", "save"]

def test_progress_is_kept_while_its_file_fails_to_load(cli_env, capsys):
    cli_env.entries = [entry("prepend-list", "clean"), entry("duplicate-line", "clean")]
    cli.main(["prepend-list", "duplicate-line"])
    cli_env.add_file("substitution/prepend-list.toml", "title = ")
    assert cli.main(["list"]) == 0
    assert "prepend-list.toml" in capsys.readouterr().err
    assert set(Store(cli_env.state_dir).load()) == {"prepend-list", "duplicate-line"}

def test_progress_for_unknown_ids_is_ignored(cli_env, capsys):
    cli_env.entries = [entry("ghost", "dropped"), entry("ghost-two", "clean")]
    cli_env.add_file("misc/broken.toml", "title = ")        # a problem: nothing is pruned
    assert cli.main(["prepend-list"]) == 0
    assert {"ghost", "ghost-two"} <= set(Store(cli_env.state_dir).load())
    capsys.readouterr()
    assert cli.main(["list"]) == 0
    assert cli.main([]) == 0
    assert "ghost" not in capsys.readouterr().out
    assert len(cli_env.ran) == 7
    assert cli.main(["restore", "ghost"]) == 2

def test_missing_neovim(cli_env, monkeypatch, capsys):
    monkeypatch.setattr(cli.shutil, "which", lambda name: None)
    assert cli.main(["prepend-list"]) == 1
    assert "nvim" in capsys.readouterr().err
    assert cli_env.ran is None


REAL_SESSION_RUN = session.run


# A second command (here `vimgym list`) while a session runs ingests the journal; the session's
# finished results must still be saved and summarised when it ends.
def test_a_command_during_a_session_loses_none_of_its_results(cli_env, monkeypatch, capsys):
    monkeypatch.setattr(session, "run", REAL_SESSION_RUN)
    ids = ["prepend-list", "duplicate-line", "age-column"]

    def fake_nvim(command, cwd, env):                  # the session, as Neovim would run it
        spec = json.loads(Path(env["VIMGYM_SPEC"]).read_text())
        for n, ex_id in enumerate(ids):
            with open(spec["journal"], "a", encoding="utf-8") as f:
                f.write(json.dumps({**entry(ex_id, "clean"), "session": spec["session"]}) + "\n")
            if n == 1:
                assert cli.main(["list"]) == 0         # another terminal
        return subprocess.CompletedProcess(command, 0)
    monkeypatch.setattr(session.subprocess, "run", fake_nvim)
    assert cli.main(ids) == 0
    out = capsys.readouterr().out
    assert "3 of 3 done: 3 clean" in out and "not finished" not in out
    progress = Store(cli_env.state_dir).load()
    assert all(progress[i].interval == 14 for i in ids)
    assert [e["id"] for e in Store(cli_env.state_dir).read_history()] == ids


def test_help_explains_commands_keys_outcomes_and_where_progress_lives(cli_env, capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["--help"])
    assert e.value.code == 0
    out = capsys.readouterr().out
    for word in ("vimgym list", "vimgym restore", "vimgym check", "F1", "F2", ":q",
                 "clean", "long", "with solution", "dropped", "XDG_STATE_HOME",
                 "~/.local/state/vimgym", str(cli_env.state_dir)):
        assert word in out, word


@pytest.mark.parametrize("argv", [[], ["list"], ["check"]])
def test_a_missing_exercise_folder_says_how_to_install(cli_env, monkeypatch, capsys, tmp_path, argv):
    monkeypatch.setenv("VIMGYM_EXERCISES", str(tmp_path / "nowhere"))
    assert cli.main(argv) == 1
    err = capsys.readouterr().err
    assert str(tmp_path / "nowhere") in err and "uv tool install --editable ." in err
