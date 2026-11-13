"""Saved progress, and the journal a practice session appends to as it goes.

`state.json` holds each exercise's `schedule.Progress`. A session writes one JSON line per
finished exercise to `journal.jsonl`; `Store.ingest` folds those lines into the progress, copies
them to `history.jsonl` for good and empties the journal.
"""

import json
import os
import tempfile
from datetime import date, datetime
from pathlib import Path

from vimgym import schedule
from vimgym.schedule import Progress

VERSION = 1
OUTCOMES = {schedule.CLEAN, schedule.LONG, schedule.WITH_SOLUTION, schedule.DROPPED}
ENTRY_FIELDS = ("id", "outcome", "at", "keys", "seconds")


class _BadShape(Exception):
    """`state.json` is valid JSON but not what `save` writes."""


class Store:
    """The files in one state directory. Problems that lose nothing are noted in `warnings`."""

    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self.state_path = self.directory / "state.json"
        self.journal_path = self.directory / "journal.jsonl"
        self.history_path = self.directory / "history.jsonl"
        self.warnings: list[str] = []

    def load(self) -> dict[str, Progress]:
        """The saved progress; empty if there is none. A corrupt file is renamed aside."""
        try:
            text = self.state_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}
        try:
            return _decode_state(json.loads(text))
        except (ValueError, _BadShape) as error:
            aside = self._move_aside()
            self.warnings.append(f"saved progress in {self.state_path} was unreadable ({error}); "
                                 f"moved it to {aside.name} and started fresh")
            return {}

    def save(self, progress: dict[str, Progress], known_ids: set[str]) -> None:
        """Write the progress atomically, leaving out exercises no longer in the library.

        Nothing is pruned when pruning would leave nothing (an empty `known_ids` means the
        library failed to load, not that every exercise is gone).
        """
        kept = {i: p for i, p in progress.items() if i in known_ids}
        if progress and not kept:
            kept = progress
        data = {"version": VERSION,
                "progress": {i: _encode_progress(p) for i, p in sorted(kept.items())}}
        self.directory.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=self.directory, prefix=".state.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
                f.write("\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp, self.state_path)
        except BaseException:
            Path(temp).unlink(missing_ok=True)
            raise

    def read_journal(self) -> list[dict]:
        """The journal's readable entries, in order; unreadable lines are skipped with a warning."""
        return self._read_entries(self.journal_path, "journal")

    def read_history(self) -> list[dict]:
        """Every entry ingested so far, in order; unreadable lines are skipped with a warning."""
        return self._read_entries(self.history_path, "history")

    def ingest(self, progress: dict[str, Progress]) -> list[dict]:
        """Apply every journal entry to `progress` (in place), then empty the journal.

        The entries are appended to the history before the journal is emptied, so a crash in
        between can repeat entries but never lose them. Saving `progress` is up to the caller.
        """
        entries = self.read_journal()
        for entry in entries:
            day = datetime.fromisoformat(entry["at"]).date()
            current = progress.get(entry["id"], Progress())
            progress[entry["id"]] = schedule.record(current, entry["outcome"], day,
                                                    keys=len(entry["keys"]),
                                                    seconds=entry["seconds"])
        if entries:
            with self.history_path.open("a", encoding="utf-8") as f:
                for entry in entries:
                    f.write(json.dumps(entry) + "\n")
                f.flush()
                os.fsync(f.fileno())
        if self.journal_path.exists():
            self.journal_path.write_text("", encoding="utf-8")
        return entries

    def _read_entries(self, path: Path, name: str) -> list[dict]:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            return []
        entries, skipped = [], 0
        for raw in text.splitlines():
            if not raw.strip():
                continue
            entry = _parse_entry(raw)
            if entry is None:
                skipped += 1
            else:
                entries.append(entry)
        if skipped:
            self.warnings.append(f"{name}: skipped {skipped} unreadable line(s) in {path}")
        return entries

    def _move_aside(self) -> Path:
        stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
        aside = self.state_path.with_name(f"{self.state_path.name}.corrupt-{stamp}")
        n = 1
        while aside.exists():
            n += 1
            aside = self.state_path.with_name(f"{self.state_path.name}.corrupt-{stamp}-{n}")
        os.replace(self.state_path, aside)
        return aside


def _parse_entry(raw: str) -> dict | None:
    """A journal line as a dict, or None if it is not a complete, usable entry."""
    try:
        entry = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(entry, dict) or any(k not in entry for k in ENTRY_FIELDS):
        return None
    if (not isinstance(entry["id"], str) or entry["outcome"] not in OUTCOMES
            or not isinstance(entry["keys"], list) or not _is_number(entry["seconds"])
            or not isinstance(entry["at"], str)):
        return None
    try:
        datetime.fromisoformat(entry["at"])
    except ValueError:
        return None
    return entry


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _encode_progress(p: Progress) -> dict:
    return {
        "interval": p.interval,
        "due": p.due.isoformat() if p.due else None,
        "last_attempt": p.last_attempt.isoformat() if p.last_attempt else None,
        "last_outcome": p.last_outcome,
        "dropped": p.dropped,
        "attempts": p.attempts,
    }


def _decode_state(data) -> dict[str, Progress]:
    if not isinstance(data, dict) or data.get("version") != VERSION:
        raise _BadShape(f"expected an object with \"version\": {VERSION}")
    entries = data.get("progress")
    if not isinstance(entries, dict):
        raise _BadShape('expected a "progress" object')
    return {ex_id: _decode_progress(ex_id, item) for ex_id, item in entries.items()}


def _decode_progress(ex_id: str, item) -> Progress:
    if not isinstance(item, dict):
        raise _BadShape(f"{ex_id}: expected an object")
    interval = item.get("interval")
    if interval is not None and (not isinstance(interval, int) or isinstance(interval, bool)):
        raise _BadShape(f"{ex_id}: interval is not a whole number")
    last_outcome = item.get("last_outcome")
    if last_outcome is not None and not isinstance(last_outcome, str):
        raise _BadShape(f"{ex_id}: last_outcome is not a string")
    dropped = item.get("dropped", False)
    if not isinstance(dropped, bool):
        raise _BadShape(f"{ex_id}: dropped is not true or false")
    attempts = item.get("attempts", [])
    if not isinstance(attempts, list) or not all(isinstance(a, dict) for a in attempts):
        raise _BadShape(f"{ex_id}: attempts is not a list of objects")
    return Progress(interval=interval, due=_decode_date(ex_id, item.get("due")),
                    last_attempt=_decode_date(ex_id, item.get("last_attempt")),
                    last_outcome=last_outcome, dropped=dropped, attempts=attempts)


def _decode_date(ex_id: str, value) -> date | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise _BadShape(f"{ex_id}: date is not a string")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise _BadShape(f"{ex_id}: {value!r} is not a date") from None
