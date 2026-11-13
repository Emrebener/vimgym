import pytest
pytestmark = pytest.mark.e2e

def test_f1_shows_steps_resets_and_records_with_solution(gym):
    t = gym.run("prepend-list")
    t.wait_for("GOAL")
    t.send("d", "d", "i"); t.type("zz")              # make a mess, stay in insert mode
    t.send("F1")
    screen = t.wait_for("SOLUTION")
    assert "select the whole current line" in screen and "Enter" in screen
    assert "zz" not in screen and "Shopping" in screen   # text is back at the start
    t.send("V", "j", ":"); t.type("s/^/- /"); t.send("Enter")
    t.wait_gone()
    entry = gym.journal()[0]
    assert entry["outcome"] == "with_solution"
    assert entry["keys"][0] == "V" and "<F1>" not in entry["keys"]   # count restarted after F1

def test_f2_drops_and_moves_on(gym):
    t = gym.run("prepend-list", "duplicate-line")
    t.wait_for("GOAL")
    t.send("F2")
    screen = t.wait_for("2/2")
    assert "✗ 1 dropped" in screen and "vimgym restore prepend-list" in screen
    t.send("y", "y", "p")
    t.wait_gone()
    assert [(e["id"], e["outcome"]) for e in gym.journal()] == [("prepend-list", "dropped"), ("duplicate-line", "clean")]

def strip_height(screen: str) -> int:
    """Screen rows above the strip's status line."""
    return next(i for i, row in enumerate(screen.splitlines()) if row.startswith("[Scratch]"))

def test_f1_on_a_move_exercise_puts_the_cursor_back(gym):
    t = gym.run("find-timeout", "duplicate-line")
    strip_rows = strip_height(t.wait_for("GOAL"))
    t.send("j", "j", "w", "v", "j")                  # away from the start, in visual mode
    t.wait_for("VISUAL")
    t.send("F1")
    screen = t.wait_for("SOLUTION")
    assert "search forward for the first letters of the word" in screen
    status = screen.rstrip().splitlines()[-1]        # the work pane's status line, with its ruler
    assert status.split()[-2] == "1,1" and "VISUAL" not in screen
    t.type("/tim"); t.send("Enter")
    screen = t.wait_for("2/2")                       # the strip is back to its own lines
    assert "SOLUTION" not in screen and strip_height(screen) == strip_rows
    t.send("y", "y", "p")
    t.wait_gone()
    entry = gym.journal()[0]
    assert entry["outcome"] == "with_solution" and entry["keys"][0] == "/"

def test_f2_on_the_last_exercise_ends_the_session(gym):
    t = gym.run("duplicate-line")
    t.wait_for("GOAL")
    t.send("i"); t.send("F2")                        # from insert mode
    t.wait_gone()
    assert [(e["id"], e["outcome"], e["keys"], e["seconds"]) for e in gym.journal()] == [
        ("duplicate-line", "dropped", [], 0)]

def test_f1_in_the_pause_does_nothing(gym):
    t = gym.run("duplicate-line", "prepend-list")   # a repeated id would run only once
    t.wait_for("GOAL")
    t.send("y", "y", "p", "F1")                      # F1 lands in the pause after the exercise
    screen = t.wait_for("2/2")
    assert "SOLUTION" not in screen and "help.txt" not in screen
    t.send("V", "j", ":"); t.type("s/^/- /"); t.send("Enter")
    t.wait_gone()
    assert [e["outcome"] for e in gym.journal()] == ["clean", "clean"]
