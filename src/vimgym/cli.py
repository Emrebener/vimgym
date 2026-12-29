"""The `vimgym` command: run a practice session, list the exercises, restore a dropped one,
check the exercises.

Every command first loads the library and the saved state and folds any journal left by an
earlier or a running session into the state, so nothing a session finished is ever left unsaved.
"""

import argparse
import difflib
import random
import shutil
import sys
from datetime import date

from vimgym import check, paths, schedule, session
from vimgym.exercise import Library, load_library
from vimgym.schedule import Progress, UnknownSelector
from vimgym.state import Store

DEFAULT_COUNT = 8
USAGE = """\
vimgym [selector ...] [-n COUNT]
       vimgym list
       vimgym restore <id>
       vimgym check [id ...]"""
_EPILOG = """\
commands:
  vimgym list           every exercise by topic, with its state and when it is next due
  vimgym restore <id>   put a dropped exercise back into rotation
  vimgym check [id ...] replay the exercises' solutions to confirm they still work

keys in a session:
  F1   show the solution and start the exercise again (it ends "with solution")
  F2   drop the exercise for good (undo with vimgym restore) and go on
  :q   end the session; the exercise in progress is not recorded

outcomes:
  clean           done in at most 1.5 times the taught keys; back in 14 days the first
                  time, then after growing gaps
  long            done, with more keys than that; back in 3 to 14 days
  with solution   done after F1; back tomorrow
  dropped         left out with F2 until restored

Progress is saved in $VIMGYM_STATE_DIR, else $XDG_STATE_HOME/vimgym, else ~/.local/state/vimgym
(here: {state})."""


def _count(text: str) -> int:
    try:
        n = int(text)
    except ValueError:
        n = 0
    if n < 1:
        raise argparse.ArgumentTypeError(f"must be a positive whole number, not {text!r}")
    return n


def _parser(command: str | None) -> argparse.ArgumentParser:
    if command == "list":
        return argparse.ArgumentParser(
            prog="vimgym list",
            description="Every exercise by topic: label, state and when it is next due.")
    if command == "restore":
        parser = argparse.ArgumentParser(
            prog="vimgym restore", description="Put a dropped exercise back into rotation.")
        parser.add_argument("id", help="the exercise id")
        return parser
    if command == "check":
        parser = argparse.ArgumentParser(
            prog="vimgym check",
            description="Replay each exercise's solution and alternative in Neovim with your "
                        "config, and core exercises in Vim too, and confirm they reach the goal.")
        parser.add_argument("ids", nargs="*", metavar="id",
                            help="exercise ids to check (default: all)")
        return parser
    parser = argparse.ArgumentParser(
        prog="vimgym", usage=USAGE, formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Practise Vim in real Neovim. With no selector, the exercises that most\n"
                    "need refreshing; a topic limits the choice to that topic, an exercise id\n"
                    "always runs that exercise.",
        epilog=_EPILOG.format(state=paths.state_dir()))
    parser.add_argument("selectors", nargs="*", metavar="selector",
                        help="a topic or an exercise id; mix and repeat freely")
    parser.add_argument("-n", dest="count", type=_count, default=DEFAULT_COUNT,
                        help=f"how many exercises (default {DEFAULT_COUNT})")
    return parser


def main(argv: list[str] | None = None, *, today: date | None = None,
         rng: random.Random | None = None) -> int:
    """Run one command; returns the exit status. `today` and `rng` are for tests."""
    argv = sys.argv[1:] if argv is None else list(argv)
    command = argv[0] if argv and argv[0] in ("list", "restore", "check") else None
    args = _parser(command).parse_args(argv[1:] if command else argv)
    today = today or date.today()
    rng = rng or random.Random()

    if not paths.exercises_dir().is_dir():
        print(f"vimgym: no exercises folder at {paths.exercises_dir()}; install vimgym from a clone "
              'with "uv tool install --editable ."', file=sys.stderr)
        return 1
    library = load_library(paths.exercises_dir())
    for problem in library.problems:
        print(f"vimgym: {problem}", file=sys.stderr)
    store = Store(paths.state_dir())
    progress = store.load()
    _ingest(store, progress, library)
    shown: set[str] = set()
    _print_warnings(store, shown)

    if command == "list":
        print(_listing(library, _known(progress, library)))
        return 0
    if command == "restore":
        return _restore(store, progress, library, args.id)
    if command == "check":
        return _check(library, args.ids)

    try:
        chosen = schedule.pick(library, _known(progress, library), args.selectors, args.count,
                               today, rng)
    except UnknownSelector as error:
        print(f"vimgym: {error}", file=sys.stderr)
        return 2
    if not chosen:
        print("vimgym: nothing to practise", file=sys.stderr)
        return 0
    if shutil.which("nvim") is None:
        print("vimgym: Neovim (nvim) is not on PATH; install it to practise", file=sys.stderr)
        return 1
    try:
        entries, notes = session.run(chosen, store)
    except session.SessionFailed as error:
        print(f"vimgym: {error}", file=sys.stderr)
        _ingest(store, store.load(), library)     # anything it finished before the error
        _print_warnings(store, shown)
        return 1
    print(session.summary(chosen, entries, notes))
    # Read again: another command may have ingested and saved while the session ran.
    _ingest(store, store.load(), library)
    _print_warnings(store, shown)
    return 0


def _ingest(store: Store, progress: dict[str, Progress], library: Library) -> None:
    """Fold the journal into `progress` and save at once. While any exercise file fails to load,
    nothing is pruned: a broken file must not cost its saved progress."""
    store.ingest(progress, _known_ids(library))


def _known_ids(library: Library) -> set[str]:
    return set() if library.problems else set(library.exercises)


def _save(store: Store, progress: dict[str, Progress], library: Library) -> None:
    store.save(progress, known_ids=_known_ids(library))


def _print_warnings(store: Store, shown: set[str]) -> None:
    """Print each warning once: the journal is read more than once, and may warn each time."""
    for warning in store.warnings:
        if warning not in shown:
            print(f"vimgym: {warning}", file=sys.stderr)
            shown.add(warning)


def _known(progress: dict[str, Progress], library: Library) -> dict[str, Progress]:
    """Progress for exercises in the library; anything else is ignored."""
    return {i: p for i, p in progress.items() if i in library.exercises}


def _listing(library: Library, progress: dict[str, Progress]) -> str:
    if not library.exercises:
        return f"no exercises in {paths.exercises_dir()}"
    id_width = max(len(i) for i in library.exercises)
    label_width = max(len(ex.label) for ex in library.exercises.values())
    lines = []
    for topic in library.topics():
        lines.append(topic)
        for ex in sorted((e for e in library.exercises.values() if e.topic == topic),
                         key=lambda e: e.id):
            p = progress.get(ex.id)
            state = schedule.status(p)
            due = p.due.isoformat() if state in ("shaky", "solid") and p.due else "-"
            lines.append(f"  {ex.id.ljust(id_width)}   {ex.label.ljust(label_width)}   "
                         f"{state.ljust(7)}   {due}")
    return "\n".join(lines)


def _restore(store: Store, progress: dict[str, Progress], library: Library, ex_id: str) -> int:
    if ex_id not in library.exercises:
        message = f'no exercise named "{ex_id}"'
        close = difflib.get_close_matches(ex_id, sorted(library.exercises))
        if close:
            message += f"; did you mean {', '.join(close)}?"
        print(f"vimgym: {message}", file=sys.stderr)
        return 2
    p = progress.get(ex_id)
    if p is None or not p.dropped:
        print(f"{ex_id} is not dropped; nothing to restore")
        return 0
    p.dropped = False
    _save(store, progress, library)
    print(f"{ex_id} is back in rotation")
    return 0


def _check(library: Library, ids: list[str]) -> int:
    """Exit status 0 only when no exercise failed and the library has no problems (printed by
    `main` already, one per line)."""
    if shutil.which("nvim") is None:
        print("vimgym: Neovim (nvim) is not on PATH; it is needed to check exercises",
              file=sys.stderr)
        return 1
    results = check.run(library, ids)
    failed = [r for r in results if not r.ok]
    skipped = [r.id for r in results if r.skipped]
    for r in failed:
        print(f"FAIL {r.id}: {'; '.join(r.messages)}")
    if skipped:
        print(f"skipped (flash label, cannot be replayed): {', '.join(skipped)}")
    passed = len(results) - len(failed) - len(skipped)
    print(f"{len(results)} checked: {passed} passed, {len(failed)} failed, "
          f"{len(skipped)} skipped")
    if library.problems:
        print(f"{len(library.problems)} exercise file problem(s), listed above")
    return 1 if failed or library.problems else 0
