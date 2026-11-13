import json
from datetime import date
from pathlib import Path

import pytest

from vimgym import schedule as s
from vimgym.state import Store

def line(id, outcome, at="2026-11-13T10:00:00", keys=("a", "b")):
    return json.dumps({"session": "S1", "id": id, "outcome": outcome, "keys": list(keys), "seconds": 1.5, "at": at})

def test_round_trip(tmp_path):
    store = Store(tmp_path)
    p = s.record(s.Progress(), s.CLEAN, date(2026, 11, 13), keys=2, seconds=1.5)
    store.save({"x": p}, known_ids={"x"})
    assert Store(tmp_path).load() == {"x": p}

def test_missing_files_mean_empty(tmp_path):
    store = Store(tmp_path / "nope")
    assert store.load() == {} and store.read_journal() == []

def test_ingest_applies_and_empties_journal(tmp_path):
    store = Store(tmp_path)
    store.journal_path.write_text(line("x", "clean") + "\n" + line("y", "with_solution") + "\n")
    progress = {}
    entries = store.ingest(progress)
    assert [e["id"] for e in entries] == ["x", "y"]
    assert progress["x"].interval == 14 and progress["x"].attempts[0]["keys"] == 2
    assert progress["y"].interval == 1
    assert store.read_journal() == []

def test_ingest_uses_the_entry_date_not_today(tmp_path):
    store = Store(tmp_path)
    store.journal_path.write_text(line("x", "clean", at="2026-10-01T09:00:00") + "\n")
    progress = {}; store.ingest(progress)
    assert progress["x"].last_attempt == date(2026, 10, 1)

def test_truncated_last_journal_line_is_skipped(tmp_path):
    store = Store(tmp_path)
    store.journal_path.write_text(line("x", "clean") + "\n" + line("y", "clean")[:25])
    progress = {}
    assert [e["id"] for e in store.ingest(progress)] == ["x"]
    assert any("journal" in w for w in store.warnings)

def test_corrupt_state_is_moved_aside(tmp_path):
    store = Store(tmp_path)
    store.state_path.write_text("{ not json")
    assert store.load() == {}
    assert list(tmp_path.glob("state.json.corrupt-*")) and store.warnings

def test_save_prunes_unknown_ids_but_never_everything(tmp_path):
    store = Store(tmp_path)
    p = s.record(s.Progress(), s.CLEAN, date(2026, 11, 13), keys=2, seconds=1.0)
    store.save({"x": p, "gone": p}, known_ids={"x"})
    assert set(store.load()) == {"x"}
    store.save({"x": p}, known_ids=set())          # library failed to load: keep what we have
    assert set(store.load()) == {"x"}

def test_save_keeps_everything_when_no_saved_id_is_known(tmp_path):
    store = Store(tmp_path)
    p = s.record(s.Progress(), s.CLEAN, date(2026, 11, 13), keys=2, seconds=1.0)
    store.save({"x": p, "y": p}, known_ids={"other"})   # wrong library loaded
    assert set(store.load()) == {"x", "y"}

def test_dropped_survives_round_trip(tmp_path):
    store = Store(tmp_path)
    store.save({"x": s.Progress(dropped=True)}, known_ids={"x"})
    assert store.load()["x"].dropped

def test_ingest_keeps_every_batch_in_history(tmp_path):
    store = Store(tmp_path)
    assert store.history_path == tmp_path / "history.jsonl"
    progress = {}
    store.journal_path.write_text(line("x", "clean", keys=("d", "w")) + "\n")
    store.ingest(progress)
    assert store.read_journal() == []
    store.journal_path.write_text(line("y", "long") + "\n" + line("x", "clean", at="2026-11-27T10:00:00") + "\n")
    store.ingest(progress)
    assert store.read_journal() == []
    history = store.read_history()
    assert [(e["id"], e["at"]) for e in history] == [
        ("x", "2026-11-13T10:00:00"), ("y", "2026-11-13T10:00:00"), ("x", "2026-11-27T10:00:00")]
    assert history[0]["keys"] == ["d", "w"] and history[0]["session"] == "S1"
    assert len(progress["x"].attempts) == 2

def test_unparseable_entries_are_skipped_and_kept_out_of_history(tmp_path):
    store = Store(tmp_path)
    no_seconds = json.dumps({"session": "S1", "id": "z", "outcome": "clean", "keys": [], "at": "2026-11-13T10:00:00"})
    store.journal_path.write_text("\n".join([
        "[1, 2]", line("bad", "great"), no_seconds, line("x", "clean"), "",
    ]) + "\n")
    progress = {}
    assert [e["id"] for e in store.ingest(progress)] == ["x"]
    assert set(progress) == {"x"}
    assert len([w for w in store.warnings if "journal" in w]) == 1
    assert [e["id"] for e in store.read_history()] == ["x"]

def test_ingest_records_a_dropped_entry(tmp_path):
    store = Store(tmp_path)
    store.journal_path.write_text(line("x", "dropped", keys=()) + "\n")
    progress = {}
    store.ingest(progress)
    assert progress["x"].dropped and progress["x"].attempts == []

def test_save_writes_version_and_iso_dates(tmp_path):
    store = Store(tmp_path / "new" / "dir")
    p = s.record(s.Progress(), s.CLEAN, date(2026, 11, 13), keys=2, seconds=1.5)
    store.save({"x": p}, known_ids={"x"})
    data = json.loads(store.state_path.read_text())
    assert data["version"] == 1
    assert data["progress"]["x"]["due"] == "2026-11-27"
    assert [f.name for f in store.state_path.parent.iterdir()] == ["state.json"]

def test_state_with_invalid_utf8_is_moved_aside(tmp_path):
    store = Store(tmp_path)
    store.state_path.write_bytes(b"\xff\xfe{garbage")
    assert store.load() == {}
    assert list(tmp_path.glob("state.json.corrupt-*")) and store.warnings

def test_journal_and_history_with_invalid_utf8_are_read_tolerantly(tmp_path):
    store = Store(tmp_path)
    store.journal_path.write_bytes(b"\xff\xfe{garbage\n" + line("x", "clean").encode() + b"\n")
    progress = {}
    assert [e["id"] for e in store.ingest(progress)] == ["x"]
    assert any("journal" in w for w in store.warnings)
    with store.history_path.open("ab") as f:
        f.write(b"\xff\xfe{garbage\n")
    assert [e["id"] for e in store.read_history()] == ["x"]
    assert any("history" in w for w in store.warnings)

def test_state_of_the_wrong_shape_is_moved_aside(tmp_path):
    store = Store(tmp_path)
    store.state_path.write_text(json.dumps({"version": 1, "progress": {"x": {"due": "not a date"}}}))
    assert store.load() == {}
    assert list(tmp_path.glob("state.json.corrupt-*")) and store.warnings
    assert not store.state_path.exists()


# Ingesting moves the journal aside first, so a session can keep appending while another command
# ingests; the state is saved before the moved file is deleted.

def test_ingest_saves_and_leaves_no_journal_behind(tmp_path):
    store = Store(tmp_path)
    store.journal_path.write_text(line("x", "clean") + "\n")
    store.ingest(store.load(), known_ids={"x"})
    assert Store(tmp_path).load()["x"].interval == 14
    assert sorted(p.name for p in tmp_path.iterdir()) == ["history.jsonl", "state.json"]

def test_leftover_ingesting_file_is_ingested_exactly_once(tmp_path):
    store = Store(tmp_path)
    store.ingesting_path.write_text(line("x", "clean") + "\n")   # left by an interrupted ingest
    store.journal_path.write_text(line("y", "long") + "\n")
    assert [e["id"] for e in store.ingest(store.load(), known_ids={"x", "y"})] == ["x", "y"]
    again = Store(tmp_path)
    progress = again.load()
    assert again.ingest(progress, known_ids={"x", "y"}) == []
    assert len(progress["x"].attempts) == 1 and len(progress["y"].attempts) == 1
    assert [e["id"] for e in again.read_history()] == ["x", "y"]

def test_save_failing_after_the_journal_was_moved_loses_nothing(tmp_path, monkeypatch):
    store = Store(tmp_path)
    store.journal_path.write_text(line("x", "clean") + "\n")
    def fail(*args, **kwargs):
        raise OSError("disk full")
    monkeypatch.setattr(Store, "save", fail)
    with pytest.raises(OSError):
        store.ingest(store.load(), known_ids={"x"})
    monkeypatch.undo()
    again = Store(tmp_path)
    progress = again.load()
    again.ingest(progress, known_ids={"x"})
    assert len(progress["x"].attempts) == 1 and [e["id"] for e in again.read_history()] == ["x"]

@pytest.mark.parametrize("crash_after", ["save", "history"])
def test_a_crash_after_saving_counts_nothing_twice(tmp_path, monkeypatch, crash_after):
    store = Store(tmp_path)
    store.journal_path.write_text(line("x", "clean") + "\n")
    if crash_after == "save":
        original = Store.save
        def save_then_crash(self, *args, **kwargs):
            original(self, *args, **kwargs)
            raise KeyboardInterrupt
        monkeypatch.setattr(Store, "save", save_then_crash)
    else:                                   # the history is written, the moved file not deleted
        def crash(self, *args, **kwargs):
            raise KeyboardInterrupt
        monkeypatch.setattr(Path, "unlink", crash)
    with pytest.raises(KeyboardInterrupt):
        store.ingest(store.load(), known_ids={"x"})
    monkeypatch.undo()
    again = Store(tmp_path)
    progress = again.load()
    again.ingest(progress, known_ids={"x"})
    assert len(progress["x"].attempts) == 1
    assert [e["id"] for e in again.read_history()] == ["x"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["history.jsonl", "state.json"]

def test_a_line_appended_to_the_moved_journal_is_not_lost(tmp_path, monkeypatch):
    # A session that opened the journal just before it was moved writes into the moved file.
    store = Store(tmp_path)
    store.journal_path.write_text(line("x", "clean") + "\n")
    original = Store._entries
    def parse_then_append(self, *args, **kwargs):
        entries = original(self, *args, **kwargs)
        if self.ingesting_path.exists():
            with self.ingesting_path.open("a") as f:
                f.write(line("late", "clean") + "\n")
        return entries
    monkeypatch.setattr(Store, "_entries", parse_then_append)
    store.ingest(store.load(), known_ids={"x", "late"})
    monkeypatch.undo()
    store = Store(tmp_path)
    assert [e["id"] for e in store.read_journal()] == ["late"]
    assert [e["id"] for e in store.read_history()] == ["x"]
    assert len(store.load()["x"].attempts) == 1 and "late" not in store.load()
