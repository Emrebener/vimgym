"""Where exercises, saved state and the Neovim runtime live."""

import os
from pathlib import Path

_PACKAGE = Path(__file__).resolve().parent


def exercises_dir() -> Path:
    """The exercise library: `$VIMGYM_EXERCISES`, else `exercises/` at the repository root."""
    env = os.environ.get("VIMGYM_EXERCISES")
    if env:
        return Path(env)
    return _PACKAGE.parents[1] / "exercises"


def state_dir() -> Path:
    """Saved progress: `$VIMGYM_STATE_DIR`, else `$XDG_STATE_HOME/vimgym`, else `~/.local/state/vimgym`."""
    env = os.environ.get("VIMGYM_STATE_DIR")
    if env:
        return Path(env)
    xdg = os.environ.get("XDG_STATE_HOME")
    if xdg:
        return Path(xdg) / "vimgym"
    return Path.home() / ".local" / "state" / "vimgym"


def nvim_runtime() -> Path:
    """The Lua runtime added to Neovim's runtimepath for a session."""
    return _PACKAGE / "nvim"
