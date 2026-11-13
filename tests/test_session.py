from pathlib import Path

from vimgym.exercise import load_library
from vimgym.session import build_spec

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
