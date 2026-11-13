"""Scheduling: when an exercise comes back, and which exercises make up a session.

Pure logic over dates and the loaded library; nothing here reads or writes files.
"""

import difflib
import random
from dataclasses import dataclass, field, replace
from datetime import date, timedelta

from vimgym.exercise import Exercise, Library

CLEAN = "clean"
LONG = "long"
WITH_SOLUTION = "with_solution"
DROPPED = "dropped"

FIRST_CLEAN = 14
FIRST_LONG = 3
WITH_SOLUTION_DAYS = 1
GROWTH = 2.5
MAX_INTERVAL = 180
LONG_MIN, LONG_MAX = 3, 14


@dataclass
class Progress:
    interval: int | None = None
    due: date | None = None
    last_attempt: date | None = None
    last_outcome: str | None = None
    dropped: bool = False
    attempts: list[dict] = field(default_factory=list)


class UnknownSelector(Exception):
    """A selector that names neither a topic nor an exercise."""

    def __init__(self, selector: str, suggestions: list[str]):
        message = f'no topic or exercise named "{selector}"'
        if suggestions:
            message += f"; did you mean {', '.join(suggestions)}?"
        super().__init__(message)
        self.selector = selector
        self.suggestions = suggestions


def next_interval(p: Progress, outcome: str, today: date) -> int:
    """Days until the exercise comes back after an attempt with this outcome."""
    first = p.interval is None or p.last_attempt is None
    if outcome == CLEAN:
        if first:
            return FIRST_CLEAN
        days = (today - p.last_attempt).days
        return min(MAX_INTERVAL, max(p.interval, round(GROWTH * days)))
    if outcome == LONG:
        if first:
            return FIRST_LONG
        return min(LONG_MAX, max(LONG_MIN, p.interval // 2))
    if outcome == WITH_SOLUTION:
        return WITH_SOLUTION_DAYS
    raise ValueError(f"not an attempt outcome: {outcome!r}")


def record(p: Progress, outcome: str, today: date, keys: int, seconds: float) -> Progress:
    """The progress after an attempt; `p` itself is left unchanged."""
    if outcome == DROPPED:
        return replace(p, dropped=True, attempts=list(p.attempts))
    interval = next_interval(p, outcome, today)
    attempt = {"at": today.isoformat(), "outcome": outcome, "keys": keys, "seconds": seconds}
    return replace(p, interval=interval, due=today + timedelta(days=interval), last_attempt=today,
                   last_outcome=outcome, attempts=[*p.attempts, attempt])


def status(p: Progress | None) -> str:
    """One word for how an exercise stands: new, shaky, solid or dropped."""
    if p is not None and p.dropped:
        return "dropped"
    if p is None or p.last_outcome is None:
        return "new"
    return "solid" if p.last_outcome == CLEAN else "shaky"


def pick(library: Library, progress: dict[str, Progress], selectors: list[str], count: int,
         today: date, rng: random.Random) -> list[Exercise]:
    """The exercises for one session.

    Each selector is a topic or an exercise id. Named ids are always included. With only ids
    named, the result is exactly those ids in the order given. Otherwise the named topics (or the
    whole library, with no selectors) fill the session up to `count`, most urgent first, skipping
    dropped exercises, and the result is shuffled.
    """
    topics = set(library.topics())
    named_topics: set[str] = set()
    named_ids: list[str] = []
    for selector in selectors:
        if selector in topics:
            named_topics.add(selector)
        elif selector in library.exercises:
            if selector not in named_ids:
                named_ids.append(selector)
        else:
            choices = sorted(topics) + sorted(library.exercises)
            raise UnknownSelector(selector, difflib.get_close_matches(selector, choices))

    named = [library.exercises[i] for i in named_ids]
    if selectors and not named_topics:
        return named

    pool = [ex for ex in library.exercises.values()
            if (not named_topics or ex.topic in named_topics)
            and ex.id not in named_ids
            and not (ex.id in progress and progress[ex.id].dropped)]
    pool.sort(key=lambda ex: _urgency(ex.id, progress.get(ex.id), library.order, today))
    chosen = named + pool[:max(0, count - len(named))]
    rng.shuffle(chosen)
    return chosen


def _urgency(ex_id: str, p: Progress | None, order: list[str], today: date) -> tuple:
    """Sort key: due after needing the solution, other due by most overdue, never attempted
    (own additions alphabetically, then the starter order), then not due by soonest due date."""
    if p is None or p.due is None:
        if ex_id in order:
            return (3, order.index(ex_id), ex_id)
        return (2, 0, ex_id)
    if p.due <= today:
        group = 0 if p.last_outcome == WITH_SOLUTION else 1
        return (group, -(today - p.due).days, ex_id)
    return (4, (p.due - today).days, ex_id)
