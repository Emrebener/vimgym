from pathlib import Path

from vimgym.exercise import load_library
from vimgym.session import build_spec, summary

FIXTURES = Path(__file__).parent / "fixtures" / "exercises"


def test_build_spec_shape():
    library = load_library(FIXTURES)
    ex = library.exercises["age-column"]
    spec = build_spec([ex], "S1", Path("/state/journal.jsonl"))
    assert spec["session"] == "S1"
    assert spec["journal"] == "/state/journal.jsonl"
    assert spec["pause_ms"] == 400
    [item] = spec["exercises"]
    assert item == {
        "id": "age-column",
        "label": "core",
        "kind": "edit",
        "goal": ex.goal,
        "start": ["alice    42  berlin", "bob      37  madrid"],
        "target": ["alice    age=42  berlin", "bob      age=37  madrid"],
        "land_on": None,
        "cursor": [1, 10],
        "filetype": None,
        "clean_limit": 12,
        "steps": [{"keys": "Ctrl-v", "does": ex.solution[0].does},
                  {"keys": "j", "does": ex.solution[1].does},
                  {"keys": "I", "does": ex.solution[2].does},
                  {"keys": "age=", "does": ex.solution[3].does},
                  {"keys": "Esc", "does": ex.solution[4].does}],
        "solution_line": "Ctrl-v   j   I   age=   Esc",
    }


def test_build_spec_keeps_exercise_order_and_move_fields():
    library = load_library(FIXTURES)
    picked = [library.exercises["find-timeout"], library.exercises["duplicate-line"]]
    spec = build_spec(picked, "S2", Path("j.jsonl"))
    assert [e["id"] for e in spec["exercises"]] == ["find-timeout", "duplicate-line"]
    assert spec["exercises"][0]["land_on"] == [12, 12, 7]
    assert spec["exercises"][0]["target"] is None
    assert spec["exercises"][0]["filetype"] == "python"
    assert spec["exercises"][0]["solution_line"] == "/tim   Enter"


def _entry(id, outcome, keys=("y", "y", "p"), seconds=2.0):
    return {"session": "S1", "id": id, "outcome": outcome, "keys": list(keys),
            "seconds": seconds, "at": "2026-11-13T10:00:00"}


def test_summary_header_and_lines():
    library = load_library(FIXTURES)
    picked = [library.exercises[i] for i in ("duplicate-line", "age-column", "find-timeout")]
    text = summary(picked, [_entry("duplicate-line", "clean", seconds=1.23),
                            _entry("age-column", "dropped")])
    lines = text.splitlines()
    assert lines[0] == "2 of 3 done: 1 clean, 0 long, 0 with solution, 1 dropped"
    [dup] = [line for line in lines if "duplicate-line" in line]
    assert "clean" in dup and "3 keys" in dup and "1.2s" in dup and "you: yyp" in dup
    [age] = [line for line in lines if "age-column" in line]
    assert "dropped" in age and "vimgym restore age-column" in age
    [find] = [line for line in lines if "find-timeout" in line]
    assert "not finished" in find
    assert "SOLUTION" not in text                    # clean and dropped repeat no steps


def test_summary_repeats_steps_for_long_and_with_solution():
    library = load_library(FIXTURES)
    picked = [library.exercises["duplicate-line"], library.exercises["age-column"]]
    text = summary(picked, [_entry("duplicate-line", "long", keys=list("jkjkyyp")),
                            _entry("age-column", "with_solution",
                                   keys=["<C-v>", "j", "I", "a", "g", "e", "=", "<Esc>"])])
    assert "you: jkjkyyp" in text and "you: [Ctrl-v]jIage=[Esc]" in text
    assert text.count("SOLUTION") == 2
    assert "SOLUTION   yy   p" in text and "SOLUTION   Ctrl-v   j   I   age=   Esc" in text
    assert "copy the current line" in text and "type the text once" in text
    assert "1 key " not in text and "7 keys" in text


def test_summary_shows_the_session_notes_under_the_header():
    library = load_library(FIXTURES)
    picked = [library.exercises["duplicate-line"]]
    note = "key counts may be too high: the which-key hook could not be installed"
    lines = summary(picked, [_entry("duplicate-line", "clean")], notes=[note]).splitlines()
    assert lines[0].startswith("1 of 1 done") and lines[1] == f"note: {note}"
