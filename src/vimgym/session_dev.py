"""Run a session on exercise ids given in order: `python -m vimgym.session_dev <id>...`.

A stand-in for the command line until it exists (Task 9 removes this module).
"""

import sys

from vimgym import paths, session
from vimgym.exercise import load_library
from vimgym.state import Store


def main(ids: list[str]) -> int:
    library = load_library(paths.exercises_dir())
    unknown = [i for i in ids if i not in library.exercises]
    if not ids or unknown:
        print(f"unknown exercise id(s): {', '.join(unknown)}" if unknown
              else "usage: python -m vimgym.session_dev <id>...", file=sys.stderr)
        return 2
    session.run([library.exercises[i] for i in ids], Store(paths.state_dir()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
