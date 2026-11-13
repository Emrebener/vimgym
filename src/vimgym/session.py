"""A practice session: one Neovim process runs the chosen exercises back to back.

Python writes a spec file for the Lua side (`nvim/lua/vimgym/session.lua`), starts Neovim and
waits. Neovim appends one journal line per finished exercise as it goes.
"""

import json
import os
import subprocess
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

from vimgym import keys, paths
from vimgym.exercise import Exercise
from vimgym.state import Store

PAUSE_MS = 400


def build_spec(exercises: list[Exercise], session_id: str, journal: Path) -> dict:
    """What the Lua session needs, as JSON-ready data."""
    return {
        "session": session_id,
        "journal": str(journal),
        "pause_ms": PAUSE_MS,
        "exercises": [_exercise_spec(ex) for ex in exercises],
    }


def _exercise_spec(ex: Exercise) -> dict:
    steps = [{"keys": keys.words(step.keys), "does": step.does} for step in ex.solution]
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
        "solution_line": "   ".join(step["keys"] for step in steps),
    }


def nvim_command(spec_path: Path, work_file: Path) -> list[str]:
    """The Neovim command line for a session; `--clean` when `VIMGYM_NVIM_CLEAN=1`."""
    command = ["nvim", "-n", "-i", "NONE"]
    if os.environ.get("VIMGYM_NVIM_CLEAN") == "1":
        command.append("--clean")
    # After the config (`-c`, not `--cmd`): lazy.nvim resets 'runtimepath' while it starts.
    command += ["-c", f"set rtp^={paths.nvim_runtime()}",
                "-c", "lua require('vimgym.session').start()",
                str(work_file)]
    return command


def run(exercises: list[Exercise], store: Store) -> list[dict]:
    """Run a session in Neovim and wait for it to end.

    Returns the journal entries this session wrote; they stay in the journal (not ingested).
    """
    session_id = f"{datetime.now():%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:6]}"
    store.directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="vimgym-") as temp:
        temp = Path(temp)
        spec_path = temp / "spec.json"
        spec_path.write_text(json.dumps(build_spec(exercises, session_id, store.journal_path)),
                             encoding="utf-8")
        # A file argument keeps LazyVim's dashboard from taking the first window.
        work_file = temp / "vimgym.txt"
        work_file.touch()
        subprocess.run(nvim_command(spec_path, work_file), cwd=temp,
                       env={**os.environ, "VIMGYM_SPEC": str(spec_path)})
    return [e for e in store.read_journal() if e.get("session") == session_id]
