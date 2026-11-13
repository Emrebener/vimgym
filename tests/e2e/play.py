"""Play exercises once in a real vimgym session, typing each one's taught keys, and report how
each one ended.

    uv run python tests/e2e/play.py <id> [<id> ...]
    uv run python tests/e2e/play.py --topic <name> [--topic <name> ...]

Test tooling for exercise authors, not part of the product. It runs `vimgym <ids...>` inside the
test harness's tmux server under Emre's REAL Neovim config (never `VIMGYM_NVIM_CLEAN`), with a
fresh temporary `VIMGYM_STATE_DIR`, so his saved progress is never touched. The library is
`$VIMGYM_EXERCISES` if set, else the repository's `exercises/`; a topic plays its exercises in
the starter order, then the rest by id.

`<label>` is resolved from the screen: the keys before it are sent, and the label flash draws
nearest to the exercise's `land_on` (or the only label it draws) is typed.

Prints one line per exercise (id, outcome, keys recorded, taught key count, keys as recorded),
then the last screen of every exercise that did not finish. An exercise that does not finish is
dropped with F2 so the rest still play. Exits 0 only when every exercise ended `clean`.
"""

import argparse
import re
import shlex
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

try:
    from .tmux import Tmux
except ImportError:                      # run as a script: this directory is on sys.path
    from tmux import Tmux

from vimgym import keys, paths
from vimgym.exercise import Exercise, load_library
from vimgym.state import Store

LABEL = ("label", "")
WIDTH, HEIGHT = 160, 40
START_SECONDS = 30       # the real config's start-up, before the first exercise shows
FINISH_SECONDS = 5       # from the last key of an exercise to the next one (or the end)
ESC_PAUSE = 0.3          # Esc and the next key at once would read as Alt-<key>
LABEL_SECONDS = 3        # for flash to draw its labels

_NAMES = {"cr": "Enter", "esc": "Escape", "tab": "Tab", "bs": "BSpace", "space": "Space"}
_LITERAL = {"lt": "<", "bar": "|", "bslash": "\\"}


def actions(key_string: str) -> list[tuple[str, str]]:
    """Vim key notation as tmux actions: ("type", literal text), ("send", tmux key name), or
    LABEL for the flash label placeholder. Raises ValueError on a name tmux is not given here."""
    result: list[tuple[str, str]] = []
    text = ""
    for token in keys.tokenize(key_string):
        if len(token) > 2 and token[0] == "<" and token[-1] == ">":
            name = token[1:-1].lower()
            if name in _LITERAL:
                text += _LITERAL[name]
                continue
            if text:
                result.append(("type", text))
                text = ""
            if token.lower() == keys.LABEL:
                result.append(LABEL)
            elif name in _NAMES:
                result.append(("send", _NAMES[name]))
            elif re.fullmatch(r"c-[a-z]", name):
                result.append(("send", f"C-{name[2]}"))
            else:
                raise ValueError(f"unknown key name {token} in {key_string!r}")
        else:
            text += token
    if text:
        result.append(("type", text))
    return result


def _counter(index: int, total: int) -> re.Pattern:
    """The strip's progress counter while exercise `index` is shown."""
    return re.compile(rf"^ {index}/{total}  ", re.MULTILINE)


def _wait(t: Tmux, pattern: re.Pattern, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while not pattern.search(t.screen()):
        if t.gone() or time.monotonic() > deadline:
            return False
        time.sleep(0.05)
    return True


def _wait_gone(t: Tmux, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while not t.gone():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.05)
    return True


def _width(text: str) -> int:
    return sum(0 if unicodedata.combining(c) else
               2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def _text_origin(screen: list[str], ex: Exercise) -> tuple[int, int] | None:
    """(row, column) on screen of the start text's first character: where the first non-empty
    start line is found below the work pane's title (the strip above wraps), shifted back to
    line 1."""
    top = next((row for row, text in enumerate(screen) if "YOUR TEXT" in text), 3)
    for number, line in enumerate(ex.start):
        if not line.strip():
            continue
        for row in range(top + 1, len(screen)):
            column = screen[row].find(line)
            if column >= 0:
                return row - number, _width(screen[row][:column])
        return None
    return None


def _read_label(before: str, after: str, ex: Exercise) -> str:
    """The label flash drew: the changed cell nearest the land_on cell, or the only one."""
    old, new = before.splitlines(), after.splitlines()
    origin = _text_origin(old, ex)
    if origin is None:
        raise LookupError("could not find the exercise text on screen")
    top, left = origin
    changed = []
    for row in range(top, min(top + len(ex.start), len(old), len(new))):
        a, b = old[row].ljust(len(new[row])), new[row]
        changed += [(row, col, ch) for col, ch in enumerate(b) if ch != a[col] and ch.strip()]
    if not changed:
        raise LookupError("flash drew no label over the exercise text")
    if ex.land_on is None:
        if len(changed) != 1:
            raise LookupError(f"{len(changed)} labels and no land_on to choose between them")
        return changed[0][2]
    line, column, _ = ex.land_on
    want = (top + line - 1, left + _width(ex.start[line - 1][:column - 1]))
    return min(changed, key=lambda c: (abs(c[0] - want[0]), abs(c[1] - want[1])))[2]


def _play_keys(t: Tmux, ex: Exercise) -> None:
    """Type the taught solution. Raises LookupError when a flash label cannot be read."""
    steps = actions(ex.taught_keys)
    before = t.screen()
    for number, (kind, value) in enumerate(steps):
        if (kind, value) == LABEL:
            deadline = time.monotonic() + LABEL_SECONDS
            while t.screen() == before and time.monotonic() < deadline:
                time.sleep(0.05)
            time.sleep(0.2)                              # let flash finish drawing
            t.type(_read_label(before, t.screen(), ex))
            before = t.screen()
            continue
        if kind == "type":
            t.type(value)
        else:
            t.send(value)
        if value == "Escape" and number < len(steps) - 1:
            time.sleep(ESC_PAUSE)


def _skip(t: Tmux) -> None:
    """Leave whatever mode the editor is in and drop the exercise (F2), so the rest can play."""
    for _ in range(2):
        t.send("Escape")
        time.sleep(ESC_PAUSE)
    t.send("F2")


def play(chosen: list[Exercise], exercises_dir: Path) -> int:
    failures: dict[str, str] = {}
    with tempfile.TemporaryDirectory(prefix="vimgym-play-") as temp:
        temp = Path(temp)
        state_dir = temp / "state"
        (temp / "tmp").mkdir()
        env = {"VIMGYM_STATE_DIR": str(state_dir), "VIMGYM_EXERCISES": str(exercises_dir),
               "TMPDIR": str(temp / "tmp")}
        # The tmux server may have been started with VIMGYM_NVIM_CLEAN set; this run must not be.
        command = shlex.join(["env", "-u", "VIMGYM_NVIM_CLEAN",
                              sys.executable, "-m", "vimgym", *(ex.id for ex in chosen)])
        t = Tmux()
        try:
            t.start(command, env, width=WIDTH, height=HEIGHT)
            total = len(chosen)
            for index, ex in enumerate(chosen, 1):
                wait = START_SECONDS if index == 1 else FINISH_SECONDS
                if not _wait(t, _counter(index, total), wait):
                    failures[ex.id] = "the exercise never showed:\n" + t.output()
                    break
                try:
                    _play_keys(t, ex)
                except LookupError as error:
                    failures[ex.id] = f"{error}; play it by hand.\n{t.screen()}"
                    _skip(t)
                    continue
                finished = (_wait(t, _counter(index + 1, total), FINISH_SECONDS)
                            if index < total else _wait_gone(t, FINISH_SECONDS))
                if not finished:
                    failures[ex.id] = "the taught keys did not finish it:\n" + t.screen()
                    _skip(t)
            _wait_gone(t, FINISH_SECONDS)       # after a break: closed below anyway
        finally:
            t.close()
        store = Store(state_dir)
        entries = {e["id"]: e for e in store.read_history() + store.read_journal()}

    id_width = max(len(ex.id) for ex in chosen)
    print(f"{'id'.ljust(id_width)}   {'outcome':<13}  keys  taught   recorded")
    all_clean = True
    for ex in chosen:
        entry = entries.get(ex.id)
        outcome = entry["outcome"] if entry else "not finished"
        recorded = entry["keys"] if entry else []
        all_clean &= outcome == "clean"
        print(f"{ex.id.ljust(id_width)}   {outcome:<13}  {len(recorded):>4}  {ex.taught_count:>6}"
              f"   {keys.typed(recorded)}")
    for ex_id, why in failures.items():
        print(f"\n--- {ex_id}: {why.rstrip()}")
    return 0 if all_clean else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="play.py", description="Play exercises with their taught keys under the real "
                                    "Neovim config, with a temporary state directory.")
    parser.add_argument("ids", nargs="*", metavar="id", help="exercise ids, played in this order")
    parser.add_argument("--topic", action="append", default=[],
                        help="also play every exercise of this topic (repeatable)")
    args = parser.parse_args(argv)
    if not args.ids and not args.topic:
        parser.error("name at least one exercise id or --topic")

    exercises_dir = paths.exercises_dir().resolve()
    library = load_library(exercises_dir)
    for problem in library.problems:
        print(f"play.py: {problem}", file=sys.stderr)
    unknown = [i for i in args.ids if i not in library.exercises]
    unknown += [f"topic {name}" for name in args.topic if name not in library.topics()]
    if unknown:
        parser.error(f"not in {exercises_dir}: {', '.join(unknown)}")

    ids = list(dict.fromkeys(args.ids))
    rank = {ex_id: n for n, ex_id in enumerate(library.order)}
    for name in args.topic:
        topic = sorted((ex.id for ex in library.exercises.values() if ex.topic == name),
                       key=lambda i: (rank.get(i, len(rank)), i))
        ids += [i for i in topic if i not in ids]
    return play([library.exercises[i] for i in ids], exercises_dir)


if __name__ == "__main__":
    sys.exit(main())
