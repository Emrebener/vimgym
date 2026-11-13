"""Exercise files: the model, loading and checking one TOML file, and the whole library.

An exercise lives at `<root>/<topic>/<id>.toml`; `<root>/order.toml` holds the starter order.
Lines and columns are 1-based and columns count characters, not bytes.
"""

import math
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from vimgym import keys

RESERVED = {"list", "check", "restore"}
LABELS = ("core", "lazyvim")
KINDS = ("edit", "move")

_ID = re.compile(r"[a-z0-9-]+")
_FIELDS = {"title", "label", "kind", "goal", "cursor", "start", "target", "land_on",
           "solution", "also", "filetype"}
_STEP_FIELDS = {"keys", "does"}


class ExerciseError(Exception):
    """A problem with one file in the library."""

    def __init__(self, path: Path, message: str):
        super().__init__(f"{path}: {message}")
        self.path = path
        self.message = message


@dataclass(frozen=True)
class Step:
    keys: str
    does: str


@dataclass(frozen=True)
class Exercise:
    id: str
    topic: str
    path: Path
    title: str
    label: str
    kind: str
    goal: str
    cursor: tuple[int, int]
    start: list[str]
    target: list[str] | None
    land_on: tuple[int, int, int] | None
    solution: list[Step]
    also: list[Step]
    filetype: str | None

    @property
    def taught_keys(self) -> str:
        """The taught solution as one key string."""
        return "".join(step.keys for step in self.solution)

    @property
    def taught_count(self) -> int:
        """How many keys the taught solution takes."""
        return sum(keys.count(step.keys) for step in self.solution)

    @property
    def clean_limit(self) -> int:
        """The most keys an attempt may take and still count as clean."""
        return math.ceil(1.5 * self.taught_count)

    @property
    def has_label(self) -> bool:
        """Whether the taught solution or the alternative uses a flash label."""
        return _uses_label(self.solution + self.also)


@dataclass
class Library:
    exercises: dict[str, Exercise] = field(default_factory=dict)
    problems: list[ExerciseError] = field(default_factory=list)
    order: list[str] = field(default_factory=list)

    def topics(self) -> list[str]:
        return sorted({ex.topic for ex in self.exercises.values()})


class _Problem(Exception):
    """A validation failure; `load_exercise` adds the file path."""


def _read_toml(path: Path) -> dict:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError as err:
        raise ExerciseError(path, f"cannot read the file: {err.strerror or err}") from err
    except UnicodeDecodeError as err:
        raise ExerciseError(path, "the file is not UTF-8 text") from err
    except tomllib.TOMLDecodeError as err:
        raise ExerciseError(path, f"invalid TOML: {err}") from err


def load_exercise(path: Path) -> Exercise:
    """Load and check one exercise file. Raises ExerciseError naming the problem."""
    path = Path(path)
    data = _read_toml(path)
    try:
        return _build(path, data)
    except _Problem as problem:
        raise ExerciseError(path, str(problem)) from None


def _build(path: Path, data: dict) -> Exercise:
    unknown = sorted(set(data) - _FIELDS)
    if unknown:
        raise _Problem(f"unknown field: {', '.join(unknown)}")
    ex_id = path.stem
    if not _ID.fullmatch(ex_id):
        raise _Problem(f'id "{ex_id}" (the file name) may use only a-z, 0-9 and "-"')

    title = _words(data, "title")
    goal = _words(data, "goal")
    label = _choice(data, "label", LABELS)
    kind = _choice(data, "kind", KINDS)
    filetype = _string(data, "filetype", required=False)

    start = _lines(_string(data, "start"))
    cursor = _numbers(data, "cursor", 2)
    if cursor is None:
        raise _Problem("missing cursor = [line, column]")
    if not _inside(start, cursor[0], cursor[1], 1):
        raise _Problem(f"cursor {list(cursor)} is not inside the start text")

    solution = _steps(data, "solution")
    if not solution:
        raise _Problem("needs at least one [[solution]] step")
    also = _steps(data, "also")
    if len(also) > 1:
        raise _Problem("allows at most one [[also]] step")
    if label != "lazyvim" and _uses_label(solution + also):
        raise _Problem(f"{keys.LABEL} in keys is allowed only on lazyvim exercises")
    _refuse_clipboard(solution, also)
    if label == "core":
        _check_vim_keys(solution, also)

    target = land_on = None
    if kind == "edit":
        if "land_on" in data:
            raise _Problem("land_on is only for move exercises; an edit exercise has target")
        target = _lines(_string(data, "target"))
        if target == start:
            raise _Problem("the start text already matches target")
    else:
        if "target" in data:
            raise _Problem("target is only for edit exercises; a move exercise has land_on")
        land_on = _numbers(data, "land_on", 3)
        if land_on is None:
            raise _Problem("missing land_on = [line, column, length]")
        line, column, length = land_on
        if not _inside(start, line, column, length):
            raise _Problem(f"land_on {list(land_on)} is not inside the start text")
        if cursor[0] == line and column <= cursor[1] < column + length:
            raise _Problem("the cursor already starts on land_on")

    return Exercise(
        id=ex_id, topic=path.parent.name, path=path, title=title, label=label, kind=kind,
        goal=goal, cursor=cursor, start=start, target=target, land_on=land_on,
        solution=solution, also=also, filetype=filetype,
    )


def _string(data: dict, name: str, required: bool = True) -> str | None:
    value = data.get(name)
    if value is None:
        if required:
            raise _Problem(f"missing {name}")
        return None
    if not isinstance(value, str):
        raise _Problem(f"{name} must be a string")
    return value


def _words(data: dict, name: str) -> str:
    value = _string(data, name)
    if not value.strip():
        raise _Problem(f"{name} is empty")
    return value


def _choice(data: dict, name: str, allowed: tuple[str, ...]) -> str:
    value = _string(data, name)
    if value not in allowed:
        choices = " or ".join(f'"{a}"' for a in allowed)
        raise _Problem(f'{name} must be {choices}, not "{value}"')
    return value


def _lines(text: str) -> list[str]:
    """Text lines of a block; the one newline that ends the block is not part of the text."""
    if text.endswith("\n"):
        text = text[:-1]
    return text.split("\n")


def _numbers(data: dict, name: str, size: int) -> tuple[int, ...] | None:
    value = data.get(name)
    if value is None:
        return None
    if (not isinstance(value, list) or len(value) != size
            or not all(isinstance(n, int) and not isinstance(n, bool) for n in value)):
        raise _Problem(f"{name} must be a list of {size} whole numbers")
    return tuple(value)


def _inside(text: list[str], line: int, column: int, length: int) -> bool:
    """Whether `length` characters from (line, column) lie in the text.

    An empty line still holds one position, as the cursor can stand on it.
    """
    if not 1 <= line <= len(text) or column < 1 or length < 1:
        return False
    return column + length - 1 <= max(1, len(text[line - 1]))


def _steps(data: dict, name: str) -> list[Step]:
    value = data.get(name, [])
    if not isinstance(value, list) or not all(isinstance(s, dict) for s in value):
        raise _Problem(f"{name} must be [[{name}]] tables")
    steps = []
    for number, table in enumerate(value, 1):
        where = f"[[{name}]] step {number}"
        unknown = sorted(set(table) - _STEP_FIELDS)
        if unknown:
            raise _Problem(f"{where}: unknown field: {', '.join(unknown)}")
        for part in ("keys", "does"):
            if not isinstance(table.get(part), str) or not table[part].strip():
                raise _Problem(f"{where}: {part} must be a non-empty string")
        steps.append(Step(keys=table["keys"], does=table["does"]))
    return steps


def _refuse_clipboard(solution: list[Step], also: list[Step]) -> None:
    """`"+`, `"*`, `@+` and `@*` reach the system clipboard even with 'clipboard' empty, and
    `check` replays the keys in the user's own editor."""
    for name, steps in (("solution", solution), ("also", also)):
        tokens = [(number, token) for number, step in enumerate(steps, 1)
                  for token in keys.tokenize(step.keys)]       # a pair may span two steps
        for (number, first), (_, second) in zip(tokens, tokens[1:]):
            if first in ('"', "@") and second in ("+", "*"):
                raise _Problem(f"[[{name}]] step {number}: {first}{second} is the system "
                               f"clipboard; exercises must not touch it (use a named "
                               f"register such as {first}a)")


def _check_vim_keys(solution: list[Step], also: list[Step]) -> None:
    """A core exercise is replayed in Vim as well (`check`), which gets only the keys
    `keys.to_bytes` can encode."""
    for name, steps in (("solution", solution), ("also", also)):
        for number, step in enumerate(steps, 1):
            try:
                keys.to_bytes(step.keys)
            except ValueError as error:
                raise _Problem(f"[[{name}]] step {number}: {error}; a core exercise is also "
                               f"replayed in Vim, which can be sent only <Esc>, <CR>, <Tab>, "
                               f"<Space>, <BS>, <C-a> to <C-z>, <lt>, <bar> and <bslash>") \
                    from None


def _uses_label(steps: list[Step]) -> bool:
    return any(token.lower() == keys.LABEL
               for step in steps for token in keys.tokenize(step.keys))


def load_library(root: Path) -> Library:
    """Load every exercise under root. Bad files and name collisions become problems."""
    root = Path(root)
    files = sorted(p for p in root.glob("*/*.toml") if p.is_file())
    loaded: list[Exercise] = []
    problems: list[ExerciseError] = []
    for path in files:
        try:
            loaded.append(load_exercise(path))
        except ExerciseError as err:
            problems.append(err)

    topics = {path.parent.name for path in files}
    by_id: dict[str, list[Exercise]] = {}
    for ex in loaded:
        by_id.setdefault(ex.id, []).append(ex)
    reserved = ", ".join(sorted(RESERVED))

    exercises: dict[str, Exercise] = {}
    for ex in loaded:
        reasons = []
        if ex.id in RESERVED:
            reasons.append(f'id "{ex.id}" is a reserved word ({reserved})')
        if ex.topic in RESERVED:
            reasons.append(f'topic "{ex.topic}" is a reserved word ({reserved})')
        if ex.id in topics:
            reasons.append(f'id "{ex.id}" is also the name of a topic')
        others = [o.path.relative_to(root).as_posix() for o in by_id[ex.id] if o is not ex]
        if others:
            reasons.append(f'duplicate id "{ex.id}", also used by {", ".join(others)}')
        if reasons:
            problems.append(ExerciseError(ex.path, "; ".join(reasons)))
        else:
            exercises[ex.id] = ex

    order = _load_order(root / "order.toml", problems)
    problems.sort(key=lambda err: str(err.path))
    return Library(exercises=exercises, problems=problems, order=order)


def _load_order(path: Path, problems: list[ExerciseError]) -> list[str]:
    """The starter order from `order.toml`; a missing file means an empty list."""
    if not path.is_file():
        return []
    try:
        data = _read_toml(path)
    except ExerciseError as err:
        problems.append(err)
        return []
    order = data.get("order")
    if not isinstance(order, list) or not all(isinstance(i, str) for i in order):
        problems.append(ExerciseError(path, "must hold order = [...], a list of exercise ids"))
        return []
    return order
