import hashlib, json, os, subprocess, time
from pathlib import Path
import pytest
pytestmark = [pytest.mark.e2e, pytest.mark.realconfig]

def tree_digest(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(root)).encode()); h.update(p.read_bytes())
    return h.hexdigest()

def clipboard() -> bytes:
    return subprocess.run(["wl-paste", "--no-newline"], capture_output=True).stdout

def probe(t, out: Path, lua: str, timeout: float = 10):
    """Evaluate the Lua expression `lua` inside the running session, from its command line.

    The value comes back through a JSON file, not the screen: noice draws command output in a
    popup over other text.
    """
    t.send(":"); t.type(f"lua vim.fn.writefile({{vim.json.encode({lua})}}, {json.dumps(str(out))})")
    t.send("Enter")
    deadline = time.monotonic() + timeout
    while not out.exists():
        if time.monotonic() > deadline:
            raise AssertionError(f"the probe wrote nothing. Screen:\n{t.screen()}")
        time.sleep(0.05)
    return json.loads(out.read_text())

# Checked from inside a session without a single yank, delete, change or put, so a failure here
# cannot have touched the clipboard or a saved session.
def test_protections_are_in_place(real_gym, tmp_path):
    t = real_gym.run("prepend-list")
    t.wait_for("GOAL", timeout=20)
    state = probe(t, tmp_path / "probe.json", """{
        very_lazy = vim.g.did_very_lazy == true,
        flash = package.loaded['flash'] ~= nil,
        clipboard_provider = vim.fn.has('clipboard') == 1,
        clipboard = vim.o.clipboard,
        persistence = package.loaded['persistence'] ~= nil and package.loaded['persistence']._active,
        showtabline = vim.o.showtabline,
        news_skipped = debug.getinfo(LazyVim.news.setup, 'S').source:find('vimgym/protect.lua', 1, true) ~= nil,
        named_normal = #vim.tbl_filter(function(b)
          return vim.bo[b].buftype == '' and vim.api.nvim_buf_get_name(b) ~= '' end,
          vim.api.nvim_list_bufs()),
        listed = #vim.fn.getbufinfo({ buflisted = 1 }) }""".replace("\n", " "))
    assert state == {
        "very_lazy": True, "flash": True,       # the real config is fully loaded
        "clipboard_provider": True,             # so a leaked yank would reach the clipboard
        "clipboard": "", "persistence": False, "showtabline": 0,
        "news_skipped": True,                   # LazyVim's news check cannot write lazyvim.json
        "named_normal": 0, "listed": 0,
    }
    t.send(":", "q", "Enter"); t.wait_gone()

def test_session_leaves_no_trace(real_gym):
    config = Path.home() / ".config" / "nvim"
    sessions = Path.home() / ".local" / "state" / "nvim" / "sessions"
    before = (tree_digest(config), tree_digest(sessions), clipboard())
    t = real_gym.run("duplicate-line", "prepend-list")
    t.wait_for("GOAL", timeout=20)
    t.send("y", "y", "p")                               # yanks
    t.wait_for("2/2")
    t.send("d", "d", "u")                               # deletes, then undoes
    t.send("V", "j", ":"); t.type("s/^/- /"); t.send("Enter")
    t.wait_gone()
    assert (tree_digest(config), tree_digest(sessions), clipboard()) == before

def test_slow_substitute_does_not_finish_before_enter(real_gym):
    t = real_gym.run("prepend-list", "duplicate-line")
    t.wait_for("GOAL", timeout=20)
    t.send("V", "j", ":"); t.type("s/^/- /")
    import time; time.sleep(1.5)                        # live preview is showing
    assert "1/2" in t.screen()
    t.send("Enter"); t.wait_for("2/2")

def test_lazyvim_buffer_keys_cannot_leave_the_exercise(real_gym):
    t = real_gym.run("prepend-list")
    t.wait_for("GOAL", timeout=20)
    t.send("H", "L")                                    # LazyVim: previous / next buffer
    assert "Shopping" in t.screen() and "GOAL" in t.screen()
    t.send("C-w", "k")                                  # try to enter the strip
    t.send("V", "j", ":"); t.type("s/^/- /"); t.send("Enter")
    t.wait_gone()
    assert real_gym.journal()[0]["id"] == "prepend-list"

def test_flash_only_labels_the_work_pane(real_gym):
    t = real_gym.run("prepend-list")
    t.wait_for("GOAL", timeout=20)
    t.send("s"); t.type("mi")                           # flash jump to "milk", which is also in the target pane
    import time; time.sleep(0.5)
    labelled = t.screen()                               # captured while flash is showing its labels
    t.send("Escape")
    target_side = [line.split("│")[-1] for line in labelled.splitlines() if "│" in line]
    assert any("- milk" in part for part in target_side)   # target text is intact, no label drawn over it
    time.sleep(0.3)                                     # Esc then `:` at once would read as Alt-:
    t.send(":", "q", "Enter"); t.wait_gone()

# Under LazyVim `f` and `;` belong to flash, which keeps the last character itself.
def test_flash_char_search_does_not_carry_over(real_gym, tmp_path):
    t = real_gym.run("find-arrow", "duplicate-line")
    t.wait_for("GOAL", timeout=20)
    t.send("f", "t")                                    # flash `f` remembers "t"
    t.wait_for("2/2")
    t.send(";")                                         # with "t" remembered: onto "two", line 2
    t.send("Escape")                                    # with nothing remembered flash asks for a character
    time.sleep(0.3)                                     # Esc then `:` at once would read as Alt-:
    assert probe(t, tmp_path / "cursor.json", "vim.api.nvim_win_get_cursor(0)") == [1, 0]
    t.send(":", "q", "Enter"); t.wait_gone()

def test_f1_shows_the_solution(real_gym):
    t = real_gym.run("prepend-list")
    t.wait_for("GOAL", timeout=20)
    t.send("i"); t.type("zz")                           # insert mode, text changed
    t.send("F1")
    screen = t.wait_for("SOLUTION")
    assert "select the whole current line" in screen and "zz" not in screen
    t.send("V", "j", ":"); t.type("s/^/- /"); t.send("Enter")
    t.wait_gone()
    assert real_gym.journal()[0]["outcome"] == "with_solution"

# find-shell-word sets filetype `sh`; Emre's config attaches bashls to that (LazyVim's util.dot
# extra, server installed by Mason). The control buffer, a normal buffer of the same filetype in
# the same session, proves a server really does start, so the check on the exercise can fail.
def test_no_language_server_in_an_exercise_with_a_filetype(real_gym, tmp_path):
    t = real_gym.run("find-shell-word")
    t.wait_for("GOAL", timeout=20)
    state = probe(t, tmp_path / "lsp.json", """(function()
        local control = vim.api.nvim_create_buf(false, false)
        vim.bo[control].filetype = 'sh'
        vim.wait(15000, function() return #vim.lsp.get_clients({ bufnr = control }) > 0 end, 100)
        local servers = vim.tbl_map(function(c) return c.name end,
          vim.lsp.get_clients({ bufnr = control }))
        vim.api.nvim_buf_delete(control, { force = true })
        return { filetype = vim.bo.filetype, control = servers,
          clients = #vim.lsp.get_clients({ bufnr = 0 }), diagnostics = #vim.diagnostic.get(0) }
      end)()""".replace("\n", " "), timeout=25)
    assert state == {"filetype": "sh", "control": ["bashls"], "clients": 0, "diagnostics": 0}
    t.send(":", "q", "Enter"); t.wait_gone()

def sessions_listing():
    sessions = Path.home() / ".local" / "state" / "nvim" / "sessions"
    return sorted((p.name, p.stat().st_mtime_ns) for p in sessions.iterdir()) \
        if sessions.is_dir() else []

# Killed while the real config starts (closing the terminal). Neovim's state directory is a
# temporary one here, so even a failing run cannot write into the real one; nothing may appear in
# either. The placeholder file does not exist, so LazyVim never loads persistence.nvim (it waits
# for BufReadPre), and the exit guard stops it should anything else load it.
@pytest.mark.parametrize("delay", [0.0, 0.05, 0.1, 0.3, 1.0])
def test_a_session_killed_during_start_saves_no_session(real_gym, tmp_path, delay):
    real_before = sessions_listing()
    real_gym.state_home = tmp_path / "xdg-state"
    t = real_gym.run("duplicate-line")                  # returns once Neovim runs
    time.sleep(delay)
    t.close()
    real_gym.wait_for_nvim_exit(10)                     # a stuck server is killed in teardown
    saved = real_gym.state_home / "nvim" / "sessions"
    assert not saved.exists() or list(saved.iterdir()) == []
    assert sessions_listing() == real_before

def test_a_session_shows_the_exercise_and_never_loads_the_session_saver(real_gym, tmp_path):
    t = real_gym.run("duplicate-line")
    screen = t.wait_for("GOAL", timeout=20)
    assert "YOUR TEXT" in screen and "one" in screen
    state = probe(t, tmp_path / "probe.json", """{
        persistence = package.loaded['persistence'] == nil,
        dashboards = #vim.tbl_filter(function(w)
          return vim.bo[vim.api.nvim_win_get_buf(w)].filetype == 'snacks_dashboard' end,
          vim.api.nvim_list_wins()) }""".replace("\n", " "))
    assert state == {"persistence": True, "dashboards": 0}
    t.send(":", "q", "Enter"); t.wait_gone()

LIBRARY = Path(__file__).parents[2] / "exercises"

def squeeze(text):
    return "".join(text.split())

def above_work_pane(screen):
    rows = screen.splitlines()
    return "\n".join(rows[:next(i for i, row in enumerate(rows) if "YOUR TEXT" in row)])

# The longest goal (jump-back) and the longest solution step (reuse-the-match), at 100 columns
# under LazyVim, where 'wrap' is off.
def test_long_goal_and_solution_are_readable_at_100_columns(real_gym):
    from vimgym.exercise import load_library
    library = load_library(LIBRARY)
    real_gym.exercises = LIBRARY
    t = real_gym.run("jump-back", "reuse-the-match", width=100, height=40)
    screen = t.wait_for("GOAL", timeout=20)
    strip = squeeze(above_work_pane(screen))
    assert squeeze(library.exercises["jump-back"].goal) in strip
    assert squeeze("F1 solution · F2 drop · :q quit") in strip
    t.send("F2")                                        # on to reuse-the-match
    screen = t.wait_for("2/2")
    target = squeeze("\n".join(row.split("│")[-1] for row in screen.splitlines() if "│" in row))
    for line in library.exercises["reuse-the-match"].target:
        assert squeeze(line) in target
    t.send("F1")
    strip = squeeze(above_work_pane(t.wait_for("SOLUTION")))
    for step in library.exercises["reuse-the-match"].solution:
        assert squeeze(step.does) in strip
    t.send(":", "q", "Enter"); t.wait_gone()

# The reset of `.` runs an empty insert in a throwaway buffer; under the real config too, `.` in
# the next exercise must change nothing.
def test_the_last_change_does_not_carry_over(real_gym, tmp_path):
    t = real_gym.run("age-column", "duplicate-line")
    t.wait_for("GOAL", timeout=20)
    t.send("C-v"); time.sleep(0.5)
    t.type("jIage="); time.sleep(0.3); t.send("Escape")
    t.wait_for("2/2")
    time.sleep(0.3)                                     # Esc then `.` at once would read as Alt-.
    t.send(".")
    time.sleep(0.3)
    lines = probe(t, tmp_path / "lines.json", "vim.api.nvim_buf_get_lines(0, 0, -1, false)")
    assert lines == ["one", "two"]
    t.send(":", "q", "Enter"); t.wait_gone()
