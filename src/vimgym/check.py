"""`vimgym check`: replay every exercise's taught solution and alternative and confirm each one
reaches the goal.

Every exercise is replayed in one headless Neovim with the user's full config
(`nvim/lua/vimgym/replay.lua`). A `core` exercise is replayed a second time in real Vim
(`vim --clean`), with the formatting options the Neovim buffer had; search options are not copied,
as they change where a motion lands. Exercises whose keys use the flash `<label>` placeholder
cannot be replayed and are skipped.
"""

import json
import os
import shutil
import signal
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from vimgym import keys, paths
from vimgym.exercise import Exercise, Library, Step

# Loaded and mapped by LazyVim at start-up: without them a replay under it proves nothing.
REQUIRED_LOADED = ("lazy", "flash", "mini.ai", "f mapped", "n mapped")
FORMAT_OPTIONS = ("shiftwidth", "tabstop", "expandtab", "joinspaces", "autoindent", "smartindent",
                  "formatoptions")

SETTLE_MS = 200           # Neovim: wait after the keys, and again after the closing <Esc>
NVIM_START_SECONDS = 60   # Neovim: time allowed for start-up, on top of each replay's share
VIM_TIMEOUT_SECONDS = 20


class ReplayError(Exception):
    """A replay that produced no result to judge."""


@dataclass
class CheckResult:
    id: str
    ok: bool
    skipped: bool = False
    messages: list[str] = field(default_factory=list)


# --- Neovim ------------------------------------------------------------------------------------

def nvim_keys(steps: list[Step]) -> str:
    """The steps as one string for `nvim_input()`: names kept, a lone `<` written `<LT>`."""
    return "".join("<LT>" if token == "<" else token
                   for step in steps for token in keys.tokenize(step.keys))


def nvim_command(work_file: Path) -> list[str]:
    """The headless Neovim command line for a replay; `--clean` when `VIMGYM_NVIM_CLEAN=1`."""
    command = ["nvim", "--headless", "-n", "-i", "NONE"]
    if os.environ.get("VIMGYM_NVIM_CLEAN") == "1":
        command.append("--clean")
    return command + paths.nvim_start("vimgym.replay", "run") + [str(work_file)]


def nvim_timeout(replays: int) -> float:
    """Seconds the whole Neovim replay may take before it is killed."""
    return NVIM_START_SECONDS + replays * (2 * SETTLE_MS / 1000 + 1)


def _request(exercises: list[Exercise]) -> dict:
    return {
        "settle_ms": SETTLE_MS,
        "format_options": list(FORMAT_OPTIONS),
        "exercises": [{
            "id": ex.id,
            "start": ex.start,
            "cursor": list(ex.cursor),
            "filetype": ex.filetype,
            "solution": nvim_keys(ex.solution),
            "also": nvim_keys(ex.also) if ex.also else None,
        } for ex in exercises],
    }


def replay_nvim(exercises: list[Exercise]) -> dict:
    """Replay every exercise in one headless Neovim under the user's config.

    Returns `{"lazyvim": bool, "loaded": {name: bool}, "results": {id: {"solution": result,
    "also": result | None, "options": {...}}}}`, each result being `{"lines": [...], "cursor": [line, char_column]}`
    (`cursor` is None when the keys left the exercise buffer). Raises ReplayError on a timeout, a
    missing result, a Lua error, or a refusal to feed keys because the editor was not protected.
    """
    replays = sum(1 + bool(ex.also) for ex in exercises)
    timeout = nvim_timeout(replays)
    with tempfile.TemporaryDirectory(prefix="vimgym-check-") as temp:
        temp = Path(temp)
        request, result = temp / "request.json", temp / "result.json"
        request.write_text(json.dumps(_request(exercises)), encoding="utf-8")
        # A file argument keeps LazyVim's dashboard from taking the first window. It is not
        # created: Neovim fires no BufReadPre for a missing file, and LazyVim loads
        # persistence.nvim (which saves a session on exit) on BufReadPre.
        work_file = temp / "vimgym.txt"
        failure = temp / "failure"
        env = {**os.environ, "VIMGYM_REPLAY_REQUEST": str(request),
               "VIMGYM_REPLAY_RESULT": str(result), "VIMGYM_FAILURE": str(failure)}
        process = subprocess.Popen(nvim_command(work_file), cwd=temp, env=env,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.PIPE, start_new_session=True)
        try:
            _, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)   # with anything it started
            process.communicate()
            raise ReplayError(f"Neovim replay timed out after {timeout:g} s and was killed") \
                from None
        if failure.is_file():
            reason = failure.read_text(encoding="utf-8", errors="replace").strip().splitlines()
            raise ReplayError(f"Neovim replay did not start: "
                              f"{reason[0] if reason else 'no reason given'}")
        if not result.is_file():
            detail = stderr.decode(errors="replace").strip().splitlines()[-1:] or ["no output"]
            raise ReplayError(f"Neovim replay wrote no result ({detail[0]})")
        data = json.loads(result.read_text(encoding="utf-8"))
    if data.get("refused"):
        raise ReplayError(f"Neovim replay fed no keys, the editor was not protected: "
                          f"{data['refused']}")
    if data.get("error"):
        raise ReplayError(f"Neovim replay failed: {data['error'].splitlines()[0]}")
    return {name: data[name] for name in ("lazyvim", "loaded", "results")}


# --- Vim ---------------------------------------------------------------------------------------

def vim_keys(steps: list[Step]) -> bytes:
    """The keys file for `vim -s`: the steps, then Esc, record the cursor, write the text, quit."""
    return (b"".join(keys.to_bytes(step.keys) for step in steps)
            + b"\x1b:call writefile([line('.') . ' ' . charcol('.')], 'pos')\r"
            + b":w! out\r:qa!\r")


def _set_value(value: str) -> str:
    """An option value as `:set` reads it."""
    return value.replace("\\", "\\\\").replace(" ", "\\ ").replace("|", "\\|").replace('"', '\\"')


def vim_set(options: dict) -> str | None:
    """A `:set` command for the formatting options in `options`; anything else is left out."""
    parts = []
    for name in FORMAT_OPTIONS:
        if name not in options:
            continue
        value = options[name]
        if isinstance(value, bool):
            parts.append(name if value else f"no{name}")
        else:
            parts.append(f"{name}={_set_value(str(value))}")
    return "set " + " ".join(parts) if parts else None


def replay_vim(ex: Exercise, steps: list[Step], options: dict) -> dict:
    """Replay `steps` on `ex` in `vim --clean`, with the formatting options from `options`.

    Returns `{"lines": [...], "cursor": [line, char_column]}`. Raises ReplayError when Vim wrote
    no result. Vim's exit status means nothing here (it is 1 even on success).
    """
    with tempfile.TemporaryDirectory(prefix="vimgym-check-vim-") as temp:
        temp = Path(temp)
        (temp / "start").write_text("\n".join(ex.start) + "\n", encoding="utf-8")
        (temp / "keys").write_bytes(vim_keys(steps))
        command = ["vim", "--clean", "--not-a-term", "--cmd", "set encoding=utf-8"]
        if ex.filetype:   # as the Neovim buffer had; its ftplugin runs before the options below
            command += ["-c", f"set filetype={ex.filetype}"]
        setting = vim_set(options)
        if setting:
            command += ["-c", setting]
        command += ["-c", f"call setcursorcharpos({ex.cursor[0]}, {ex.cursor[1]})",
                    "-s", "keys", "start"]
        try:
            subprocess.run(command, cwd=temp, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=VIM_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            raise ReplayError(f"timed out after {VIM_TIMEOUT_SECONDS} s") from None
        out, pos = temp / "out", temp / "pos"
        if not out.is_file() or not pos.is_file():
            raise ReplayError("Vim wrote no result")
        text = out.read_text(encoding="utf-8")
        line, column = pos.read_text(encoding="utf-8").split()
    if text.endswith("\n"):
        text = text[:-1]
    return {"lines": text.split("\n"), "cursor": [int(line), int(column)]}


# --- Judging -----------------------------------------------------------------------------------

def _show(lines: list[str]) -> str:
    return json.dumps(lines, ensure_ascii=False)


def missed(ex: Exercise, result: dict) -> str | None:
    """How a replay result misses the goal, or None when it meets it."""
    if ex.kind == "edit":
        if result["lines"] == ex.target:
            return None
        return f"text {_show(result['lines'])}, expected {_show(ex.target)}"
    if result["cursor"] is None:
        return "the cursor left the exercise buffer"
    line, column = result["cursor"]
    if [line, column] == [ex.land_on[0], ex.land_on[1]]:
        return None
    return f"cursor at {line}:{column}, expected {ex.land_on[0]}:{ex.land_on[1]}"


def _solutions(ex: Exercise) -> list[tuple[str, list[Step]]]:
    return [("solution", ex.solution)] + ([("also", ex.also)] if ex.also else [])


def _judge(ex: Exercise, nvim: dict) -> CheckResult:
    messages = []
    for which, steps in _solutions(ex):
        problem = missed(ex, nvim[which])
        if problem:
            messages.append(f"{which} in Neovim: {problem}")
        if ex.label != "core":
            continue
        if shutil.which("vim") is None:
            messages.append(f"{which} in Vim: Vim (vim) is not on PATH")
            continue
        try:
            problem = missed(ex, replay_vim(ex, steps, nvim["options"]))
        except (ReplayError, ValueError) as error:   # ValueError: a key Vim cannot be sent
            problem = str(error)
        if problem:
            messages.append(f"{which} in Vim: {problem}")
    return CheckResult(ex.id, not messages, False, messages)


def run(library: Library, ids: list[str]) -> list[CheckResult]:
    """Check the exercises named in `ids`, or every exercise when `ids` is empty.

    Results come in the order of `ids` (by topic and id when empty); an unknown id is a failed
    result, not an exception.
    """
    if ids:
        wanted = list(dict.fromkeys(ids))
    else:
        wanted = [ex.id for ex in sorted(library.exercises.values(),
                                         key=lambda e: (e.topic, e.id))]
    results: dict[str, CheckResult] = {}
    to_replay = []
    for ex_id in wanted:
        ex = library.exercises.get(ex_id)
        if ex is None:
            results[ex_id] = CheckResult(ex_id, False, False, [f'no exercise named "{ex_id}"'])
        elif ex.has_label:
            results[ex_id] = CheckResult(ex_id, True, True, [])
        else:
            to_replay.append(ex)

    if to_replay:
        failure = None
        try:
            nvim = replay_nvim(to_replay)
        except ReplayError as error:
            failure = str(error)
        else:
            missing = [name for name in REQUIRED_LOADED if not nvim["loaded"].get(name)]
            if nvim["lazyvim"] and missing:
                failure = f"config not fully loaded: missing {', '.join(missing)}"
        for ex in to_replay:
            if failure:
                results[ex.id] = CheckResult(ex.id, False, False, [failure])
            else:
                results[ex.id] = _judge(ex, nvim["results"][ex.id])
    return [results[ex_id] for ex_id in wanted]
