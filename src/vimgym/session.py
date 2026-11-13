"""A practice session: one Neovim process runs the chosen exercises back to back.

Python writes a spec file for the Lua side (`nvim/lua/vimgym/session.lua`), starts Neovim and
waits. Neovim appends one journal line per finished exercise as it goes.
"""

import json
import os
import subprocess
import tempfile
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path

from vimgym import keys, paths, schedule
from vimgym.exercise import Exercise
from vimgym.state import Store

PAUSE_MS = 400
SETUP_TIMEOUT_MS = 15000   # from Neovim's start command to vimgym's setup, before giving up


class SessionFailed(Exception):
    """Neovim refused to run the session, or ended with an error."""


def build_spec(exercises: list[Exercise], session_id: str, journal: Path,
               warnings: Path | None = None) -> dict:
    """What the Lua session needs, as JSON-ready data. The session appends anything the summary
    must say (one line each) to `warnings`."""
    return {
        "session": session_id,
        "journal": str(journal),
        "warnings": str(warnings) if warnings else None,
        "pause_ms": PAUSE_MS,
        "setup_timeout_ms": SETUP_TIMEOUT_MS,
        "exercises": [_exercise_spec(ex) for ex in exercises],
    }


def _steps(ex: Exercise) -> list[dict]:
    """The taught solution as steps, keys in words."""
    return [{"keys": keys.words(step.keys), "does": step.does} for step in ex.solution]


def _solution_line(steps: list[dict]) -> str:
    return "   ".join(step["keys"] for step in steps)


def _exercise_spec(ex: Exercise) -> dict:
    steps = _steps(ex)
    return {
        "id": ex.id,
        "label": ex.label,
        "kind": ex.kind,
        "goal": ex.goal,
        "start": ex.start,
        "target": ex.target,
        "land_on": list(ex.land_on) if ex.land_on else None,
        "cursor": list(ex.cursor),
        "filetype": ex.filetype,
        "clean_limit": ex.clean_limit,
        "steps": steps,
        "solution_line": _solution_line(steps),
    }


def nvim_command(spec_path: Path, work_file: Path) -> list[str]:
    """The Neovim command line for a session; `--clean` when `VIMGYM_NVIM_CLEAN=1`."""
    command = ["nvim", "-n", "-i", "NONE"]
    if os.environ.get("VIMGYM_NVIM_CLEAN") == "1":
        command.append("--clean")
    return command + paths.nvim_start("vimgym.session", "start") + [str(work_file)]


def run(exercises: list[Exercise], store: Store) -> tuple[list[dict], list[str]]:
    """Run a session in Neovim and wait for it to end.

    Returns the journal entries this session wrote, whether still in the journal or already
    ingested by another command that ran meanwhile, and the notes it left for the summary. Raises SessionFailed when Neovim refused to
    start the session (it then quits at once, protected) or exited with an error.
    """
    session_id = f"{datetime.now():%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:6]}"
    store.directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="vimgym-") as temp:
        temp = Path(temp)
        spec_path = temp / "spec.json"
        warnings = temp / "warnings"
        spec_path.write_text(json.dumps(build_spec(exercises, session_id, store.journal_path,
                                                   warnings)), encoding="utf-8")
        # A file argument keeps LazyVim's dashboard from taking the first window. It is not
        # created: Neovim fires no BufReadPre for a missing file, and LazyVim loads
        # persistence.nvim (which saves a session on exit) on BufReadPre.
        work_file = temp / "vimgym.txt"
        failure = temp / "failure"
        process = subprocess.run(nvim_command(spec_path, work_file), cwd=temp,
                                 env={**os.environ, "VIMGYM_SPEC": str(spec_path),
                                      "VIMGYM_FAILURE": str(failure)})
        if failure.is_file():
            reason = failure.read_text(encoding="utf-8", errors="replace").strip().splitlines()
            raise SessionFailed(f"the session did not start: "
                                f"{reason[0] if reason else 'no reason given'}")
        if process.returncode != 0:
            raise SessionFailed(f"Neovim exited with status {process.returncode}")
        notes = (warnings.read_text(encoding="utf-8", errors="replace").splitlines()
                 if warnings.is_file() else [])
    entries = [e for e in store.read_history() + store.read_journal()
               if e.get("session") == session_id]
    return entries, notes


# Outcomes arrive as data words (`with_solution`); the summary shows them as words.
OUTCOME_WORDS = {
    schedule.CLEAN: "clean",
    schedule.LONG: "long",
    schedule.WITH_SOLUTION: "with solution",
    schedule.DROPPED: "dropped",
}
_TEACH = {schedule.LONG, schedule.WITH_SOLUTION}  # outcomes after which the steps are repeated


def summary(exercises: list[Exercise], entries: list[dict], notes: list[str] = ()) -> str:
    """What the terminal shows after a session: a header with counts and any notes the session
    left, then one line per exercise, with the taught steps repeated under a long or
    with-solution result."""
    results = {e["id"]: e for e in entries}
    finished = [results[ex.id] for ex in exercises if ex.id in results]
    counts = ", ".join(f"{sum(e['outcome'] == outcome for e in finished)} {word}"
                       for outcome, word in OUTCOME_WORDS.items())
    lines = [f"{len(finished)} of {len(exercises)} done: {counts}",
             *(f"note: {note}" for note in notes), ""]
    id_width = max((len(ex.id) for ex in exercises), default=0)
    word_width = max(len(word) for word in OUTCOME_WORDS.values())
    for ex in exercises:
        entry = results.get(ex.id)
        name = f"  {ex.id.ljust(id_width)}   "
        if entry is None:
            lines.append(name + "not finished")
        elif entry["outcome"] == schedule.DROPPED:
            lines.append(name + f"{'dropped'.ljust(word_width)}   undo: vimgym restore {ex.id}")
        else:
            n = len(entry["keys"])
            count = f"{n} {'key' if n == 1 else 'keys'}"
            lines.append(name + f"{OUTCOME_WORDS[entry['outcome']].ljust(word_width)}   "
                         f"{count:>8}   {entry['seconds']:5.1f}s   "
                         f"you: {keys.typed(entry['keys'])}")
            if entry["outcome"] in _TEACH:
                lines += [*_solution_block(ex, "      "), ""]
    return "\n".join(lines).rstrip("\n")


def _solution_block(ex: Exercise, indent: str) -> list[str]:
    """The taught solution laid out like the in-editor one (`strip.solution` in Lua)."""
    steps = _steps(ex)
    width = max(_width(step["keys"]) for step in steps)
    lines = [f"{indent}SOLUTION   {_solution_line(steps)}", ""]
    for step in steps:
        pad = " " * (width - _width(step["keys"]) + 4)
        lines.append(f"{indent}  {step['keys']}{pad}{step['does']}")
    return lines


def _width(text: str) -> int:
    """Terminal cells the text takes: wide characters take two, combining marks none."""
    return sum(0 if unicodedata.combining(c) else
               2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)
