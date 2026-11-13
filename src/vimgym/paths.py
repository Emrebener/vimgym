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


# Given with `--cmd`, before the user's config: an exit hook that runs before any the config adds.
# A kill while the config still loads (persistence.nvim may be loaded already, vimgym's `-c`
# commands not yet run) ends Neovim through VimLeavePre; this wipes every named normal buffer
# and stops persistence.nvim if it is loaded, before its save-on-exit hook can run.
EXIT_GUARD = ("lua vim.api.nvim_create_autocmd('VimLeavePre', { callback = function() "
              "pcall(function() for _, b in ipairs(vim.api.nvim_list_bufs()) do "
              "if vim.bo[b].buftype == '' and vim.api.nvim_buf_get_name(b) ~= '' then "
              "vim.api.nvim_buf_delete(b, { force = true }) end end "
              "local p = package.loaded['persistence'] if p then p.stop() end end) end })")

# The first command after the user's config, before any vimgym code: no system clipboard, no
# session saver (stopped if the config loaded it; vimgym never loads it). A crash or a failed
# require before vimgym's own protection runs (after LazyVim's VeryLazy, which restores
# `clipboard`) then leaves neither active.
PROTECT_FIRST = ("lua pcall(function() vim.o.clipboard = '' "
                 "local p = package.loaded['persistence'] if p then p.stop() end end)")

# Exit status of a Neovim that refused to run vimgym; the reason is in $VIMGYM_FAILURE.
FAILED_STATUS = 3

# Call `require(module).<function>()`. If that fails, write the reason to $VIMGYM_FAILURE, wipe
# every buffer (persistence.nvim saves nothing without a named one) and exit with FAILED_STATUS.
_START = ("lua local ok, err = pcall(function() require('{module}').{function}() end) "
          "if not ok then "
          "pcall(vim.fn.writefile, vim.split(tostring(err), '\\n'), vim.env.VIMGYM_FAILURE) "
          "vim.cmd('silent! %bwipeout!') vim.cmd('cquit {status}') end")


def nvim_start(module: str, function: str) -> list[str]:
    """The arguments that protect the editor, put vimgym's runtime on 'runtimepath' and start
    `module` (with `-c`, after the config: lazy.nvim resets 'runtimepath' while it starts)."""
    return ["--cmd", EXIT_GUARD,
            "-c", PROTECT_FIRST,
            "-c", f"set rtp^={nvim_runtime()}",
            "-c", _START.format(module=module, function=function, status=FAILED_STATUS)]
