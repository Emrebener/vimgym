import json

import pytest
pytestmark = pytest.mark.e2e

def test_session_runs_exercises_back_to_back(gym):
    t = gym.run("prepend-list", "age-column")
    t.wait_for("GOAL")
    assert "prepend" in t.screen() and "TARGET" in t.screen()
    t.send("V", "j", ":"); t.type("s/^/- /"); t.send("Enter")
    t.wait_for('age=')                       # second exercise loaded with no key press in between
    t.send("C-v", "j", "I"); t.type("age="); t.send("Escape")
    t.wait_gone()                            # Neovim closed by itself after the last exercise
    entries = gym.journal()
    assert [e["id"] for e in entries] == ["prepend-list", "age-column"]
    assert entries[0]["outcome"] == "clean"
    assert entries[0]["keys"] == ["V", "j", ":", "s", "/", "^", "/", "-", "<Space>", "/", "<CR>"]
    assert entries[0]["session"] == entries[1]["session"]

def test_quit_ends_session_without_recording_current(gym):
    t = gym.run("prepend-list", "age-column")
    t.wait_for("GOAL")
    t.send("V", "j", ":"); t.type("s/^/- /"); t.send("Enter")
    t.wait_for("age=")
    t.send("x", ":", "q", "Enter")
    t.wait_gone()
    assert "Press ENTER" not in t.screen()
    assert [e["id"] for e in gym.journal()] == ["prepend-list"]

def test_long_outcome_when_many_more_keys_than_taught(gym):
    t = gym.run("duplicate-line")            # taught: yy p = 3 keys, clean limit 5
    t.wait_for("GOAL")
    t.send("j", "k", "j", "k", "y", "y", "p")
    t.wait_gone()
    assert gym.journal()[0]["outcome"] == "long"

def test_outcome_is_on_disk_before_the_session_ends(gym):
    t = gym.run("prepend-list", "age-column")
    t.wait_for("GOAL")
    t.send("V", "j", ":"); t.type("s/^/- /"); t.send("Enter")
    t.wait_for("age=")
    assert [e["id"] for e in gym.journal()] == ["prepend-list"]   # Neovim is still open
    t.close()                                                      # like closing the terminal
    assert [e["id"] for e in gym.journal()] == ["prepend-list"]

def test_next_exercise_keeps_both_pane_titles(gym):
    t = gym.run("prepend-list", "age-column")
    t.wait_for("GOAL")
    t.send("V", "j", ":"); t.type("s/^/- /"); t.send("Enter")
    screen = t.wait_for("age=")
    assert "YOUR TEXT" in screen and "TARGET" in screen

def test_entry_after_a_cut_off_line_starts_on_a_new_line(gym):
    journal = gym.state_dir / "journal.jsonl"
    journal.parent.mkdir(parents=True)
    journal.write_text('{"session": "old", "id": "cut-off"')     # an earlier write was cut off
    t = gym.run("duplicate-line")
    t.wait_for("GOAL")
    t.send("y", "y", "p")
    t.wait_gone()
    text = journal.read_text()
    assert text.endswith("\n")
    lines = text.splitlines()
    assert lines[0] == '{"session": "old", "id": "cut-off"'
    assert json.loads(lines[1])["id"] == "duplicate-line"
    assert [e["id"] for e in gym.journal()] == ["duplicate-line"]
