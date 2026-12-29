import dataclasses
import json
import subprocess
import tomllib
from pathlib import Path

import pytest

import nvim_fakes
from vimgym import check, cli, paths
from vimgym.exercise import Library, Step, load_exercise, load_library

FIXTURES = Path(__file__).parent / "fixtures" / "exercises"
DEFAULT = tomllib.loads((FIXTURES / "yank-put" / "duplicate-line.toml").read_text())
LAZYVIM_FORMAT = {"shiftwidth": 2, "tabstop": 2, "expandtab": True, "joinspaces": False,
                  "autoindent": True, "smartindent": True, "formatoptions": "jcroqlnt"}


def _toml(data: dict) -> str:
    """Enough TOML for an exercise file: JSON strings, numbers and lists are valid TOML values."""
    lines, tables = [], {}
    for key, value in data.items():
        if isinstance(value, list) and value and isinstance(value[0], dict):
            tables[key] = value
        else:
            lines.append(f"{key} = {json.dumps(value, ensure_ascii=False)}")
    for key, steps in tables.items():
        for step in steps:
            lines += ["", f"[[{key}]]"]
            lines += [f"{k} = {json.dumps(v, ensure_ascii=False)}" for k, v in step.items()]
    return "\n".join(lines) + "\n"


def make(tmp_path: Path, name: str, **overrides) -> Library:
    """A library of one valid exercise: the duplicate-line fixture with `overrides`.

    `start` and `target` are lists of lines, `solution` and `also` lists of (keys, does).
    A move exercise lands on "two" unless `land_on` says otherwise.
    """
    data = dict(DEFAULT)
    if overrides.get("kind") == "move":
        del data["target"]
        data["land_on"] = [2, 1, 3]
    for key, value in overrides.items():
        if key in ("start", "target"):
            value = "\n".join(value) + "\n"
        elif key in ("solution", "also"):
            value = [{"keys": k, "does": d} for k, d in value]
        elif isinstance(value, tuple):
            value = list(value)
        data[key] = value
    root = tmp_path / "exercises"
    path = root / "misc" / f"{name}.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_toml(data), encoding="utf-8")
    library = load_library(root)
    assert library.problems == [] and list(library.exercises) == [name]
    return library


def one(library: Library):
    (ex,) = library.exercises.values()
    return ex


def steps(*keys: str) -> list[Step]:
    return [Step(keys=k, does="a step") for k in keys]


@pytest.fixture
def fixture_library():
    return load_library(FIXTURES)


@pytest.fixture
def real_config(monkeypatch):
    if not (Path.home() / ".config" / "nvim" / "lazyvim.json").is_file():
        pytest.skip("~/.config/nvim is not a LazyVim config")
    monkeypatch.delenv("VIMGYM_NVIM_CLEAN", raising=False)


def realconfig(test):
    """Starts Neovim with Emre's real config: runs only with VIMGYM_REALCONFIG=1."""
    return pytest.mark.realconfig(pytest.mark.usefixtures("real_config")(test))


def perfect_nvim(exercises):
    """A fake Neovim replay in which every solution reaches its goal under LazyVim's options."""
    def reached(ex):
        if ex.kind == "edit":
            return {"lines": ex.target, "cursor": [1, 1]}
        return {"lines": ex.start, "cursor": [ex.land_on[0], ex.land_on[1]]}
    return {"lazyvim": True, "loaded": {name: True for name in check.REQUIRED_LOADED},
            "results": {ex.id: {"solution": reached(ex), "also": reached(ex) if ex.also else None,
                                "options": LAZYVIM_FORMAT} for ex in exercises}}


# --- With the real config (opt-in) -------------------------------------------------------------

@realconfig
def test_fixtures_pass(fixture_library):
    results = check.run(fixture_library, [])
    assert [r.id for r in results if not r.ok] == []

@realconfig
def test_wrong_solution_fails_with_a_diff_of_expectation(tmp_path):
    lib = make(tmp_path, "bad", solution=[("yy", "yank"), ("P", "put above"), ("x", "oops")])
    (r,) = check.run(lib, [])
    assert not r.ok and "solution" in " ".join(r.messages)

@realconfig
def test_core_exercise_must_also_pass_in_vim(tmp_path):
    # f crossing lines works with flash, fails in Vim
    lib = make(tmp_path, "crosses", kind="move", start=["abc def", "milk x"], cursor=(1, 1),
               land_on=(2, 6, 1), solution=[("fx", "find x")], label="core")
    (r,) = check.run(lib, [])
    assert not r.ok and "Vim" in " ".join(r.messages)

@realconfig
def test_same_exercise_passes_when_labelled_lazyvim(tmp_path):
    lib = make(tmp_path, "crosses", kind="move", start=["abc def", "milk x"], cursor=(1, 1),
               land_on=(2, 6, 1), solution=[("fx", "find x")], label="lazyvim")
    (r,) = check.run(lib, [])
    assert r.ok

@realconfig
def test_formatting_options_are_copied_to_vim(tmp_path):
    lib = make(tmp_path, "indent", start=["a"], target=["  a"], cursor=(1, 1),
               solution=[(">>", "indent")], label="core")      # 2 spaces under LazyVim, a tab in bare Vim
    (r,) = check.run(lib, [])
    assert r.ok

@realconfig
def test_search_options_are_not_copied(tmp_path):
    # lowercase pattern matches "Timeout" under LazyVim's ignorecase, not in Vim
    lib = make(tmp_path, "case", kind="move", start=["x", "Timeout"], cursor=(1, 1),
               land_on=(2, 1, 7), solution=[("/timeout", "search"), ("<CR>", "go")], label="core")
    (r,) = check.run(lib, [])
    assert not r.ok
    assert all(m.startswith("solution in Vim") for m in r.messages)   # Neovim did land on it

@realconfig
def test_alternative_is_checked_too(tmp_path):
    lib = make(tmp_path, "alt", also=[("x", "wrong")])
    (r,) = check.run(lib, [])
    assert not r.ok and "also" in " ".join(r.messages)

@realconfig
def test_replay_loads_the_config_and_leaves_no_trace(fixture_library):
    sessions = Path.home() / ".local" / "state" / "nvim" / "sessions"
    def trace():
        listing = sorted((p.name, p.stat().st_mtime_ns) for p in sessions.iterdir()) \
            if sessions.is_dir() else []
        clip = subprocess.run(["wl-paste", "--no-newline"], capture_output=True).stdout
        return listing, clip
    before = trace()
    replay = check.replay_nvim(list(fixture_library.exercises.values()))   # yanks, deletes, :s
    assert replay["loaded"] == {name: True for name in check.REQUIRED_LOADED}
    assert trace() == before

@realconfig
def test_cli_check_exit_status(cli_env, tmp_path):
    assert cli.main(["check"]) == 0
    cli_env.add_file("misc/broken.toml", "title = ")
    assert cli.main(["check"]) == 1


# --- Without the real config -------------------------------------------------------------------

def test_label_placeholder_is_skipped_and_listed(tmp_path):
    lib = make(tmp_path, "flashy", kind="move", label="lazyvim", solution=[("smi<label>", "flash jump")])
    (r,) = check.run(lib, [])
    assert r.skipped and r.ok

@pytest.fixture
def own_config(tmp_path, monkeypatch):
    """An empty Neovim config of its own instead of the user's (nor their plugins or state)."""
    for name in ("CONFIG", "DATA", "STATE", "CACHE"):
        monkeypatch.setenv(f"XDG_{name}_HOME", str(tmp_path / name.lower()))
    monkeypatch.delenv("NVIM_APPNAME", raising=False)
    monkeypatch.delenv("VIMGYM_NVIM_CLEAN")
    config = tmp_path / "config" / "nvim"
    config.mkdir(parents=True)
    return config

def test_a_lazyvim_that_does_not_fully_load_fails_everything(tmp_path, own_config):
    (own_config / "lazyvim.json").write_text("{}")      # a LazyVim config whose LazyVim is broken
    lib = make(tmp_path, "any")
    (r,) = check.run(lib, [])
    assert not r.ok and "not fully loaded" in " ".join(r.messages)
    assert "missing lazy, flash, mini.ai, f mapped, n mapped" in r.messages[0]

def test_a_config_without_lazyvim_can_check(tmp_path, own_config):
    good = make(tmp_path / "a", "good")
    bad = make(tmp_path / "b", "bad", solution=[("x", "oops")])
    assert [r.ok for r in check.run(good, [])] == [True]
    assert [r.ok for r in check.run(bad, [])] == [False]

def test_factory_default_neovim_can_check(tmp_path, clean_nvim):
    assert [r.ok for r in check.run(make(tmp_path, "good"), [])] == [True]

# `>>` follows the user's 'shiftwidth' unless the exercise's file type sets its own.
def test_indent_line_passes_under_default_settings(clean_nvim, monkeypatch):
    monkeypatch.delenv("VIMGYM_EXERCISES", raising=False)
    (r,) = check.run(load_library(paths.exercises_dir()), ["indent-line"])
    assert r.ok, r.messages

def test_unknown_id_is_an_error_result(fixture_library, monkeypatch):
    monkeypatch.setattr(check, "replay_nvim", perfect_nvim)
    results = check.run(fixture_library, ["nope", "duplicate-line"])
    assert [(r.id, r.ok) for r in results] == [("nope", False), ("duplicate-line", True)]
    assert "no exercise" in results[0].messages[0]

def test_empty_ids_check_everything(fixture_library, monkeypatch):
    monkeypatch.setattr(check, "replay_nvim", perfect_nvim)
    results = check.run(fixture_library, [])
    assert sorted(r.id for r in results) == sorted(fixture_library.exercises)
    assert all(r.ok and not r.skipped for r in results)

# The Neovim side as if flash had carried `fx` to line 2; the real Vim replay must still fail it.
def test_core_exercise_fails_when_only_vim_misses(tmp_path, monkeypatch):
    monkeypatch.setattr(check, "replay_nvim", perfect_nvim)
    lib = make(tmp_path, "crosses", kind="move", start=["abc def", "milk x"], cursor=(1, 1),
               land_on=(2, 6, 1), solution=[("fx", "find x")], label="core")
    (r,) = check.run(lib, [])
    assert not r.ok
    assert r.messages == ["solution in Vim: cursor at 1:1, expected 2:6"]

def test_lazyvim_exercise_skips_the_vim_replay(tmp_path, monkeypatch):
    monkeypatch.setattr(check, "replay_nvim", perfect_nvim)
    monkeypatch.setattr(check, "replay_vim", lambda *a: pytest.fail("Vim replay ran"))
    lib = make(tmp_path, "crosses", kind="move", start=["abc def", "milk x"], cursor=(1, 1),
               land_on=(2, 6, 1), solution=[("fx", "find x")], label="lazyvim")
    (r,) = check.run(lib, [])
    assert r.ok

def test_alternative_is_replayed_in_vim_too(tmp_path, monkeypatch):
    monkeypatch.setattr(check, "replay_nvim", perfect_nvim)
    lib = make(tmp_path, "alt", also=[("x", "wrong")])
    (r,) = check.run(lib, [])
    assert r.messages == ['also in Vim: text ["ne", "two"], expected ["one", "one", "two"]']


# Result comparison

def test_edit_goal_is_met_by_exact_lines(tmp_path):
    ex = one(make(tmp_path, "dup"))
    assert check.missed(ex, {"lines": ["one", "one", "two"], "cursor": [2, 1]}) is None
    assert check.missed(ex, {"lines": ["one", "one ", "two"], "cursor": [2, 1]}) == \
        'text ["one", "one ", "two"], expected ["one", "one", "two"]'

def test_move_goal_is_met_on_the_first_character(tmp_path):
    ex = one(make(tmp_path, "mv", kind="move", start=["x", "Timeout"], land_on=(2, 1, 7)))
    assert check.missed(ex, {"lines": ["x", "Timeout"], "cursor": [2, 1]}) is None
    assert check.missed(ex, {"lines": ["x", "Timeout"], "cursor": [2, 2]}) == \
        "cursor at 2:2, expected 2:1"
    assert check.missed(ex, {"lines": ["x", "Timeout"], "cursor": None}) == \
        "the cursor left the exercise buffer"


# Key files

def test_vim_keys_file():
    assert check.vim_keys(steps("yy", "p")) == (
        b"yyp\x1b:call writefile([line('.') . ' ' . charcol('.')], 'pos')\r:w! out\r:qa!\r")

def test_neovim_keys_keep_names_and_escape_a_lone_less_than():
    assert check.nvim_keys(steps("<C-v>jI- <Esc>", "<<", "<lt>")) == "<C-v>jI- <Esc><LT><LT><lt>"


# The Vim replay

def test_vim_replay_reaches_the_target():
    ex = load_exercise(FIXTURES / "yank-put" / "duplicate-line.toml")
    assert check.replay_vim(ex, ex.solution, {})["lines"] == ["one", "one", "two"]

def test_vim_replay_cursor_counts_characters():
    ex = load_exercise(FIXTURES / "line-motion" / "find-arrow.toml")      # "aşb → target here"
    assert check.replay_vim(ex, ex.solution, {})["cursor"] == [1, 7]

def test_vim_replay_starts_at_the_character_cursor(tmp_path):
    ex = one(make(tmp_path, "start", start=["aşb → c"], target=["aşb  c"], cursor=(1, 5)))
    assert check.replay_vim(ex, steps("x"), {})["lines"] == ["aşb  c"]

def test_vim_replay_backspace_deletes_in_insert_mode(tmp_path):
    ex = one(make(tmp_path, "bs", start=["ab"], target=["abx"]))
    assert check.replay_vim(ex, steps("A", "xy<BS>", "<Esc>"), {})["lines"] == ["abx"]

def test_vim_replay_uses_the_copied_formatting_options(tmp_path):
    ex = one(make(tmp_path, "indent", start=["a"], target=["  a"]))
    assert check.replay_vim(ex, steps(">>"), {})["lines"] == ["\ta"]
    assert check.replay_vim(ex, steps(">>"), LAZYVIM_FORMAT)["lines"] == ["  a"]

def test_vim_replay_ignores_search_options(tmp_path):
    ex = one(make(tmp_path, "case", kind="move", start=["x", "Timeout"], land_on=(2, 1, 7)))
    options = {**LAZYVIM_FORMAT, "ignorecase": True, "smartcase": True}
    assert check.replay_vim(ex, steps("/timeout", "<CR>"), options)["cursor"] == [1, 1]

def test_vim_replay_sets_the_filetype(tmp_path):
    ex = one(make(tmp_path, "ft", start=["x = 1"], target=["x = 2"], filetype="python"))
    keys = steps(":call setline(1, &filetype)<CR>")
    assert check.replay_vim(ex, keys, {})["lines"] == ["python"]


# The Neovim replay, under factory-default Neovim

@pytest.fixture
def clean_nvim(monkeypatch):
    monkeypatch.setenv("VIMGYM_NVIM_CLEAN", "1")

def test_neovim_replay_mechanics(tmp_path, clean_nvim):
    ex = one(make(tmp_path, "dup", also=[("Yp", "yank to the end and put")]))
    replay = check.replay_nvim([ex])
    assert replay["loaded"] == {name: False for name in check.REQUIRED_LOADED}
    result = replay["results"]["dup"]
    assert result["solution"] == {"lines": ["one", "one", "two"], "cursor": [2, 1]}
    assert result["also"]["lines"] == ["oonene", "two"]           # Neovim's Y yanks to the end
    assert set(result["options"]) == set(check.FORMAT_OPTIONS)

def test_neovim_replay_isolates_exercises(tmp_path, clean_nvim):
    first = one(make(tmp_path / "a", "first", solution=[("yy", "yank")]))
    second = one(make(tmp_path / "b", "second", solution=[("p", "put")], start=["a"],
                      target=["a", "one"]))
    results = check.replay_nvim([first, second])["results"]
    assert results["second"]["solution"]["lines"] == ["a"]        # nothing left in the register


FAKE = """
local log = os.getenv('VIMGYM_TEST_LOG')
local function note(text)
  local f = assert(io.open(log, 'a')); f:write(text .. '\\n'); f:close()
end
-- A clipboard that only writes to the log, so even a broken replay cannot reach the real one.
local function copy() note('copy') end
local function paste() return { {}, 'v' } end
vim.g.clipboard = { name = 'fake', copy = { ['+'] = copy, ['*'] = copy },
  paste = { ['+'] = paste, ['*'] = paste } }
vim.on_key(function(key) if key ~= '' then note('key ' .. vim.fn.keytrans(key)) end end)
local mode = os.getenv('VIMGYM_TEST_PERSISTENCE')
-- Loaded already, as by the config: vimgym itself never loads persistence.nvim.
package.loaded['persistence'] = (function()
  local M = { _active = true }
  function M.active() return M._active end
  function M.stop()
    if mode == 'stuck' then return end                 -- refuses to stop
    M._active = false
    if mode == 'clipboard' then vim.o.clipboard = 'unnamedplus' end   -- and puts it back
  end
  return M
end)()
"""

@pytest.fixture
def fake_persistence(tmp_path, monkeypatch, clean_nvim):
    """Factory-default Neovim plus a fake persistence.nvim and a logging fake clipboard."""
    script = tmp_path / "fake.lua"
    script.write_text(FAKE, encoding="utf-8")
    log = tmp_path / "log"
    log.touch()
    monkeypatch.setenv("VIMGYM_TEST_LOG", str(log))
    original = check.nvim_command
    monkeypatch.setattr(check, "nvim_command",
                        lambda work: ["nvim", "--cmd", f"luafile {script}", *original(work)[1:]])
    def use(mode):
        monkeypatch.setenv("VIMGYM_TEST_PERSISTENCE", mode)
        return log
    return use

def test_neovim_replay_feeds_keys_when_protected(tmp_path, fake_persistence):
    log = fake_persistence("cooperative")                # the control: the log does see keys
    ex = one(make(tmp_path, "dup"))
    assert check.replay_nvim([ex])["results"]["dup"]["solution"]["lines"] == ["one", "one", "two"]
    assert "key y" in log.read_text() and "copy" not in log.read_text()

@pytest.mark.parametrize("mode, problem", [("stuck", "persistence"), ("clipboard", "clipboard")])
def test_neovim_replay_refuses_to_feed_keys_when_unprotected(tmp_path, fake_persistence, mode,
                                                              problem):
    log = fake_persistence(mode)
    ex = one(make(tmp_path, "dup"))
    with pytest.raises(check.ReplayError, match=problem):
        check.replay_nvim([ex])
    assert log.read_text() == ""                          # not one key, no clipboard write
    (r,) = check.run(make(tmp_path / "again", "dup"), [])
    assert not r.ok and problem in r.messages[0] and log.read_text() == ""

def test_neovim_replay_that_cannot_load_vimgym_fails_at_once(tmp_path, clean_nvim, monkeypatch):
    monkeypatch.setattr(paths, "nvim_runtime", lambda: tmp_path / "nothing-here")
    assert "--clean" in check.nvim_command(tmp_path / "w")
    with pytest.raises(check.ReplayError, match="did not start.*vimgym.replay"):
        check.replay_nvim([one(make(tmp_path, "dup"))])

# LazyVim loads persistence.nvim on BufReadPre; the replay's placeholder file does not exist.
def test_neovim_replay_does_not_load_a_session_saver(tmp_path, clean_nvim, monkeypatch):
    script, log = nvim_fakes.persistence(tmp_path, "cooperative", load_on="BufReadPre")
    original = check.nvim_command
    monkeypatch.setattr(check, "nvim_command",
                        lambda work: ["nvim", "--cmd", f"luafile {script}", *original(work)[1:]])
    assert "--clean" in check.nvim_command(tmp_path / "w")
    assert check.replay_nvim([one(make(tmp_path, "dup"))])["results"]["dup"]["solution"]
    assert "loaded" not in log.read_text().split()

def test_neovim_replay_timeout_fails_everything(tmp_path, monkeypatch):
    monkeypatch.setattr(check, "nvim_command", lambda work: ["sleep", "30"])
    monkeypatch.setattr(check, "nvim_timeout", lambda replays: 0.5)
    lib = make(tmp_path, "dup")
    (r,) = check.run(lib, [])
    assert not r.ok and "timed out" in r.messages[0]


# The command line, with the replays faked or factory-default Neovim

def test_cli_check_exit_status_with_faked_replay(cli_env, monkeypatch, capsys):
    monkeypatch.setattr(check, "replay_nvim", perfect_nvim)
    monkeypatch.setattr(check, "replay_vim",
                        lambda ex, steps, options: perfect_nvim([ex])["results"][ex.id]["solution"])
    assert cli.main(["check"]) == 0
    cli_env.add_file("misc/broken.toml", "title = ")
    assert cli.main(["check"]) == 1
    assert "broken.toml" in capsys.readouterr().err

def test_cli_check_lists_failures_and_skipped(cli_env, monkeypatch, capsys):
    monkeypatch.setenv("VIMGYM_NVIM_CLEAN", "1")
    flashy = (FIXTURES / "yank-put" / "duplicate-line.toml").read_text().replace(
        'label = "core"', 'label = "lazyvim"').replace('keys = "p"', 'keys = "<label>"')
    cli_env.add_file("lazyvim/flashy.toml", flashy)
    cli_env.add_file("misc/bad.toml", (FIXTURES / "yank-put" / "duplicate-line.toml").read_text()
                     .replace('keys = "p"', 'keys = "P"').replace('keys = "yy"', 'keys = "dd"'))
    assert cli.main(["check", "bad", "flashy"]) == 1
    out = capsys.readouterr().out
    assert "bad: solution in Neovim" in out
    assert "skipped" in out and "flashy" in out

def test_cli_check_unknown_id(cli_env, monkeypatch, capsys):
    monkeypatch.setattr(check, "replay_nvim", perfect_nvim)
    assert cli.main(["check", "nope"]) == 1
    assert "nope" in capsys.readouterr().out

# A core exercise that slipped past loading with a key Vim cannot be sent fails on its own.
def test_unencodable_key_fails_one_exercise_not_the_check(tmp_path, monkeypatch):
    monkeypatch.setattr(check, "replay_nvim", perfect_nvim)
    good = one(make(tmp_path / "a", "good"))
    bad = dataclasses.replace(one(make(tmp_path / "b", "bad")), solution=steps("<Del>"))
    library = Library(exercises={"good": good, "bad": bad})
    results = {r.id: r for r in check.run(library, [])}
    assert results["good"].ok
    assert not results["bad"].ok and "<Del>" in results["bad"].messages[0]

def test_neovim_replay_skips_lazyvims_news_check(tmp_path, clean_nvim, monkeypatch):
    log = tmp_path / "news.log"
    script = tmp_path / "news.lua"
    script.write_text(f"""
package.loaded['lazy'] = {{}}
package.loaded['lazyvim.util'] = {{}}
package.loaded['lazyvim.util.news'] = {{ setup = function()
  local f = assert(io.open({json.dumps(str(log))}, 'a')); f:write('news\\n'); f:close() end }}
vim.api.nvim_create_autocmd('User', {{ pattern = 'VeryLazy',
  callback = function() require('lazyvim.util.news').setup() end }})
""", encoding="utf-8")
    original = check.nvim_command
    monkeypatch.setattr(check, "nvim_command",
                        lambda work: ["nvim", "--cmd", f"luafile {script}", *original(work)[1:]])
    assert "--clean" in check.nvim_command(tmp_path / "w")
    check.replay_nvim([one(make(tmp_path, "dup"))])
    assert not log.exists()
