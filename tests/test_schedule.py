from datetime import date, timedelta
import random
import pytest
from vimgym import schedule as s
from vimgym.exercise import load_library
from vimgym.schedule import Progress

D = date(2026, 11, 13)

def seen(interval, days_ago, outcome=s.CLEAN):
    last = D - timedelta(days=days_ago)
    return Progress(interval=interval, due=last + timedelta(days=interval), last_attempt=last, last_outcome=outcome)

@pytest.mark.parametrize("p, outcome, expected", [
    (Progress(), s.CLEAN, 14),
    (Progress(), s.LONG, 3),
    (Progress(), s.WITH_SOLUTION, 1),
    (seen(14, 14), s.CLEAN, 35),          # on time: 2.5 x 14
    (seen(14, 2), s.CLEAN, 14),           # practised early: no growth
    (seen(14, 40), s.CLEAN, 100),         # late: grows from the real gap
    (seen(100, 100), s.CLEAN, 180),       # capped
    (seen(40, 40), s.LONG, 14),           # half, capped at 14
    (seen(8, 8), s.LONG, 4),
    (seen(4, 4), s.LONG, 3),              # floor
    (seen(90, 90), s.WITH_SOLUTION, 1),
])
def test_next_interval(p, outcome, expected):
    assert s.next_interval(p, outcome, D) == expected

def test_record_sets_due_and_history():
    p = s.record(Progress(), s.CLEAN, D, keys=11, seconds=4.2)
    assert (p.interval, p.due, p.last_attempt, p.last_outcome) == (14, D + timedelta(days=14), D, s.CLEAN)
    assert p.attempts == [{"at": "2026-11-13", "outcome": "clean", "keys": 11, "seconds": 4.2}]

def test_record_dropped_only_flags():
    before = seen(14, 3)
    after = s.record(before, s.DROPPED, D, keys=0, seconds=0)
    assert after.dropped and after.interval == 14 and after.attempts == []

def test_record_leaves_the_given_progress_alone():
    before = seen(14, 14)
    s.record(before, s.CLEAN, D, keys=5, seconds=1.0)
    s.record(before, s.DROPPED, D, keys=0, seconds=0)
    assert before == seen(14, 14)

def test_status():
    assert s.status(None) == "new" and s.status(Progress()) == "new"
    assert s.status(seen(3, 1, s.LONG)) == "shaky" and s.status(seen(1, 1, s.WITH_SOLUTION)) == "shaky"
    assert s.status(seen(14, 1)) == "solid"
    assert s.status(Progress(dropped=True)) == "dropped"


EXERCISE = '''
title = "t"
label = "core"
kind = "edit"
goal = "g"
cursor = [1, 1]
start = """
ab
"""
target = """
abc
"""
[[solution]]
keys = "Ac<Esc>"
does = "append c"
'''

@pytest.fixture
def lib(tmp_path):
    for topic, names in {"alpha": ["a1", "a2", "a3"], "beta": ["b1", "b2", "b3"]}.items():
        (tmp_path / topic).mkdir()
        for name in names:
            (tmp_path / topic / f"{name}.toml").write_text(EXERCISE)
    (tmp_path / "order.toml").write_text('order = ["b1", "a1", "a2"]\n')
    library = load_library(tmp_path)
    assert library.problems == [] and len(library.exercises) == 6
    return library

def ids(xs): return [x.id for x in xs]

def test_pick_priority_order(lib):
    progress = {
        "a1": seen(1, 5, s.WITH_SOLUTION),   # due, needed the solution: first
        "a2": seen(14, 30),                  # due, 16 days overdue
        "b1": seen(14, 20),                  # due, 6 days overdue
        "b2": seen(14, 2),                   # not due
    }
    got = s.pick(lib, progress, [], 6, D, random.Random(0))
    assert set(ids(got)) == {"a1", "a2", "b1", "a3", "b3", "b2"}
    got3 = s.pick(lib, progress, [], 3, D, random.Random(0))
    assert set(ids(got3)) == {"a1", "a2", "b1"}
    got4 = s.pick(lib, progress, [], 4, D, random.Random(0))
    assert set(ids(got4)) == {"a1", "a2", "b1", "a3"}      # own additions before starter order

def test_pick_new_exercises_follow_starter_order_after_own_additions(lib):
    assert set(ids(s.pick(lib, {}, [], 4, D, random.Random(0)))) == {"a3", "b2", "b3", "b1"}

def test_pick_fills_with_not_due(lib):
    progress = {i: seen(14, 1) for i in lib.exercises}
    assert len(s.pick(lib, progress, [], 4, D, random.Random(0))) == 4

def test_pick_skips_dropped_unless_named(lib):
    progress = {"a1": Progress(dropped=True)}
    assert "a1" not in ids(s.pick(lib, progress, [], 6, D, random.Random(0)))
    assert ids(s.pick(lib, progress, ["a1"], 8, D, random.Random(0))) == ["a1"]

def test_pick_topic_does_not_bring_back_dropped(lib):
    progress = {"a1": Progress(dropped=True)}
    assert set(ids(s.pick(lib, progress, ["alpha"], 8, D, random.Random(0)))) == {"a2", "a3"}

def test_pick_topic_and_id_selectors(lib):
    assert set(ids(s.pick(lib, {}, ["alpha"], 8, D, random.Random(0)))) == {"a1", "a2", "a3"}
    got = s.pick(lib, {}, ["alpha", "b2"], 2, D, random.Random(0))
    assert "b2" in ids(got) and len(got) == 2      # named id always included, topic fills to the count

def test_pick_named_ids_survive_a_small_count(lib):
    assert set(ids(s.pick(lib, {}, ["alpha", "b2", "b3"], 1, D, random.Random(0)))) == {"b2", "b3"}

def test_pick_ids_alone_keep_the_order_given(lib):
    assert ids(s.pick(lib, {}, ["b2", "a1", "b3"], 8, D, random.Random(0))) == ["b2", "a1", "b3"]

def test_pick_count_larger_than_library(lib):
    assert len(s.pick(lib, {}, [], 99, D, random.Random(0))) == 6

def test_pick_unknown_selector_suggests(lib):
    with pytest.raises(s.UnknownSelector) as err:
        s.pick(lib, {}, ["alpah"], 8, D, random.Random(0))
    assert err.value.suggestions == ["alpha"]
    assert "alpah" in str(err.value) and "alpha" in str(err.value)
