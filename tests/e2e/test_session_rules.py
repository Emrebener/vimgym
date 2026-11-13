import pytest
pytestmark = pytest.mark.e2e

def test_move_exercise_finishes_on_target(gym):
    t = gym.run("find-timeout")
    t.wait_for("GOAL")
    assert "TARGET" not in t.screen()
    t.type("/tim"); t.send("Enter")
    t.wait_gone()
    assert gym.journal()[0]["outcome"] == "clean"

def test_move_exercise_text_cannot_be_modified(gym):
    t = gym.run("find-timeout")
    t.wait_for("GOAL")
    t.send("d", "d", "x")
    screen = t.wait_for("E21")               # "Cannot make changes, 'modifiable' is off"
    assert "def load_config(path):" in screen
    t.type("/tim"); t.send("Enter"); t.wait_gone()

# Lines 3 and 5 of empty-line-target are both empty; only line 3 is the target. The highlight
# over an empty line has no characters to colour, so it must still draw something there.
def test_target_on_an_empty_line_is_marked(gym):
    t = gym.run("empty-line-target")
    plain = t.wait_for("GOAL").splitlines()
    styled = t.styled_screen().splitlines()
    first = next(row for row, line in enumerate(plain) if line.strip() == "alpha")
    assert plain[first + 2].strip() == plain[first + 4].strip() == ""
    assert styled[first + 2] != styled[first + 4]
    t.send("}"); t.wait_gone()
    assert gym.journal()[0]["outcome"] == "clean"

def test_strip_shows_progress_and_last_result(gym):
    t = gym.run("prepend-list", "age-column")
    assert "1/2" in t.wait_for("GOAL") and "0%" in t.screen()
    t.send("V", "j", ":"); t.type("s/^/- /"); t.send("Enter")
    screen = t.wait_for("2/2")
    assert "50%" in screen and "✓ 1 clean" in screen and "you: Vj:s/^/- /[Enter]" in screen

def test_keys_in_the_pause_and_a_leading_escape_are_not_counted(gym):
    t = gym.run("age-column", "duplicate-line")
    t.wait_for("GOAL")
    t.send("C-v", "j", "I"); t.type("age="); t.send("Escape")
    t.send("Escape")                         # habitual extra Esc, lands in the pause or the next exercise
    t.wait_for("2/2")
    t.send("Escape")                         # leading Esc in normal mode
    t.send("y", "y", "p")
    t.wait_gone()
    assert gym.journal()[1]["keys"] == ["y", "y", "p"]

def test_nothing_leaks_into_the_next_exercise(gym):
    t = gym.run("prepend-list", "duplicate-line")
    t.wait_for("GOAL")
    t.send("V", "j", ":"); t.type("s/^/- /"); t.send("Enter")
    t.wait_for("2/2")
    t.send(":"); t.send("Up"); t.type("X")   # command history must be empty: Up recalls nothing
    assert t.wait_for(":X").splitlines()[-1].strip() == ":X"
    t.send("Escape")
    t.send("u")                              # undo history belongs to this exercise only
    screen = t.wait_for("Already at oldest change")
    assert "one" in screen and "- milk" not in screen

def work_cursor(screen):
    """The work pane's ruler ("1,1") from the status line it shares with the target pane."""
    status = next(line for line in screen.splitlines() if "[RO]" in line)
    return status.split("[Scratch] [-][RO]")[0].split()[-2]

# Neovim cannot empty the last substitution; isolate.reset() overwrites it with a pattern that
# never matches. With no search pattern `n` falls back to it, so `n` gives E486 for that pattern
# rather than E35.
def test_last_substitution_does_not_carry_over(gym):
    t = gym.run("prepend-list", "duplicate-line")
    t.wait_for("GOAL")
    t.send("V", "j", ":"); t.type("s/^/- /"); t.send("Enter")
    t.wait_for("2/2")
    t.send("n")
    screen = t.wait_for("E486")              # "Pattern not found", and not the old `^`
    assert work_cursor(screen) == "1,1" and "Pattern not found: ^" not in screen
    t.send("&")
    t.send("u")                              # had `&` changed anything, `u` would undo it
    screen = t.wait_for("Already at oldest change")
    assert "- one" not in screen and "- two" not in screen

# age-column ends with a change `.` would repeat (insert "age=" in a block); in the next exercise
# `.` must have nothing to repeat.
def test_the_last_change_does_not_carry_over(gym):
    t = gym.run("age-column", "duplicate-line")
    t.wait_for("GOAL")
    t.send("C-v", "j", "I"); t.type("age="); t.send("Escape")
    t.wait_for("2/2")
    t.send(".")
    t.send("u")                              # had `.` changed anything, `u` would undo it
    screen = t.wait_for("Already at oldest change")
    assert "ageone" not in screen and "age=one" not in screen

def test_no_search_pattern_is_left_for_the_next_exercise(gym):
    t = gym.run("find-timeout", "duplicate-line")
    t.wait_for("GOAL")
    t.type("/tim"); t.send("Enter")
    t.wait_for("2/2")
    t.send("n")
    screen = t.wait_for("E486")              # the neutral pattern of the reset, not "tim"
    assert work_cursor(screen) == "1,1" and "Pattern not found: tim" not in screen

def test_next_exercise_starts_in_normal_mode(gym):
    t = gym.run("duplicate-line", "prepend-list")
    t.wait_for("GOAL")
    t.send("o"); t.type("one")               # finishes while still in insert mode
    t.wait_for("2/2")
    t.send("V", "j", ":"); t.type("s/^/- /"); t.send("Enter")
    t.wait_gone()
    assert gym.journal()[1]["keys"] == ["V", "j", ":", "s", "/", "^", "/", "-", "<Space>", "/", "<CR>"]

def test_non_ascii_positions(gym):
    t = gym.run("find-arrow")
    t.wait_for("GOAL")
    t.send("f", "t")
    t.wait_gone()
    assert gym.journal()[0]["outcome"] == "clean"

# Leaving insert mode moves the cursor one left; the next exercise must still start exactly on
# its declared cursor (age-column: line 1, column 10, the "4").
def test_start_cursor_after_an_insert_mode_finish(gym):
    t = gym.run("prepend-list", "age-column")
    t.wait_for("GOAL")
    t.send("I"); t.type("- "); t.send("Escape", "j", "I"); t.type("- ")   # ends in insert mode
    t.wait_for("2/2")
    t.wait_for("1,10")
    assert work_cursor(t.screen()) == "1,10"
    t.send("C-v", "j", "I"); t.type("age="); t.send("Escape")
    t.wait_gone()
    entry = gym.journal()[1]
    assert entry["outcome"] == "clean"
    assert entry["keys"] == ["<C-V>", "j", "I", "a", "g", "e", "=", "<Esc>"]   # keytrans() spelling

def test_start_cursor_after_a_visual_mode_finish(gym):
    t = gym.run("find-arrow", "age-column")
    t.wait_for("GOAL")
    t.send("v", "f", "t")                    # reaches the target while still in visual mode
    t.wait_for("2/2")
    t.wait_for("1,10")
    assert work_cursor(t.screen()) == "1,10" and "VISUAL" not in t.screen()
    t.send("C-v", "j", "I"); t.type("age="); t.send("Escape")
    t.wait_gone()
    assert gym.journal()[1]["outcome"] == "clean"

def test_start_cursor_after_an_operator_pending_in_the_pause(gym):
    t = gym.run("duplicate-line", "age-column")
    t.wait_for("GOAL")
    t.send("y", "y", "p", "d")               # `d` lands in the pause and waits for a motion
    t.wait_for("2/2")
    t.wait_for("1,10")
    assert work_cursor(t.screen()) == "1,10"
    t.send("C-v", "j", "I"); t.type("age="); t.send("Escape")
    t.wait_gone()
    entry = gym.journal()[1]
    assert entry["outcome"] == "clean" and entry["keys"][0] == "<C-V>"
