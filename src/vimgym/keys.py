"""Vim key notation: splitting a key string, counting, showing and encoding it.

A key string mixes plain characters with `<...>` names, as in Vim's own notation:
`<C-v>jI- <Esc>`. Names are case-insensitive. `<label>` stands for the label flash
shows on the target at run time; it counts as one key but has no fixed bytes.
"""

import re

LABEL = "<label>"

_TOKEN = re.compile(r"<[^<>\s]+>|.", re.DOTALL)
_CTRL = re.compile(r"c-([a-z])")

# lower-case name -> (word shown to the user, character sent to Vim)
_NAMED = {
    "cr": ("Enter", "\r"),
    "esc": ("Esc", "\x1b"),
    "tab": ("Tab", "\t"),
    "space": ("Space", " "),
    "bs": ("Backspace", "\x08"),
}
# lower-case name -> the literal character it stands for
_LITERAL = {"lt": "<", "bar": "|", "bslash": "\\"}

_LABEL_NAME = LABEL[1:-1]
_LABEL_WORDS = "(the label flash shows)"


def tokenize(keys: str) -> list[str]:
    """Split a key string into keys, each `<...>` name kept whole and as written."""
    return _TOKEN.findall(keys)


def count(keys: str) -> int:
    """How many keys the string takes to type."""
    return len(tokenize(keys))


def _name(token: str) -> str | None:
    """The lower-case name inside a `<...>` token, or None for a plain character."""
    if len(token) > 2 and token[0] == "<" and token[-1] == ">":
        return token[1:-1].lower()
    return None


def _special(name: str) -> tuple[str, str] | None:
    """(word, character) for a known non-literal key name, or None."""
    if name in _NAMED:
        return _NAMED[name]
    ctrl = _CTRL.fullmatch(name)
    if ctrl:
        letter = ctrl.group(1)
        return f"Ctrl-{letter}", chr(ord(letter) - ord("a") + 1)
    return None


def _run_words(run: str) -> list[str]:
    """A plain run as words: spaces at either end become the word `Space`."""
    core = run.strip(" ")
    if not core:
        return ["Space"] * len(run)
    leading = len(run) - len(run.lstrip(" "))
    trailing = len(run) - len(run.rstrip(" "))
    return ["Space"] * leading + [core] + ["Space"] * trailing


def words(keys: str) -> str:
    """How a solution step is shown: `<C-v>jI- <Esc>` -> `Ctrl-v jI- Space Esc`."""
    pieces: list[str] = []
    run = ""
    for token in tokenize(keys):
        name = _name(token)
        if name is None:
            run += token
            continue
        if name in _LITERAL:
            run += _LITERAL[name]
            continue
        pieces += _run_words(run)
        run = ""
        if name == _LABEL_NAME:
            pieces.append(_LABEL_WORDS)
        else:
            special = _special(name)
            pieces.append(special[0] if special else token[1:-1])
    pieces += _run_words(run)
    return " ".join(pieces)


def typed(tokens: list[str]) -> str:
    """How keys typed in Neovim (as `keytrans()` gives them) are shown: `[Esc]`."""
    shown = []
    for token in tokens:
        name = _name(token)
        if name is None:
            shown.append(token)
        elif name in _LITERAL:
            shown.append(_LITERAL[name])
        elif name == "space":
            shown.append(" ")
        else:
            special = _special(name)
            shown.append(f"[{special[0] if special else token[1:-1]}]")
    return "".join(shown)


def to_bytes(keys: str) -> bytes:
    """The bytes to feed Vim for these keys (for `vim -s`).

    Raises ValueError on `<label>` (it has no fixed bytes) or an unknown `<...>` name.
    """
    chars = []
    for token in tokenize(keys):
        name = _name(token)
        if name is None:
            chars.append(token)
        elif name in _LITERAL:
            chars.append(_LITERAL[name])
        elif name == _LABEL_NAME:
            raise ValueError(f"{LABEL} has no fixed keys and cannot be sent to Vim")
        else:
            special = _special(name)
            if special is None:
                raise ValueError(f"unknown key name {token!r} in {keys!r}")
            chars.append(special[1])
    return "".join(chars).encode()
