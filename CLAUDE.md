# vimgym

A personal terminal tool for practising Vim: `vimgym` runs short exercises inside real Neovim with
Emre's own LazyVim config, counts keys and time, and schedules each exercise by how it went.
Exercises are plain TOML files; `vimgym check` replays their solutions to keep them honest.

## Install

`uv tool install --editable .` puts `vimgym` on PATH; being editable, repo changes apply at once.

## Tests

- `uv run pytest` runs the suite. Markers: `e2e` (driven through tmux) and `realconfig` (needs
  the real LazyVim config).
- `realconfig` tests are opt-in: they run only with `VIMGYM_REALCONFIG=1`, because they start
  Emre's own editor (it appends to his Neovim logs and can trigger lazy.nvim's update check).
- After a plugin update (`:Lazy update`), run `VIMGYM_REALCONFIG=1 uv run pytest -m realconfig`:
  key counting relies on which-key internals.
- Tests never touch real data: they set `VIMGYM_STATE_DIR` and `VIMGYM_EXERCISES` to temporary or
  fixture directories (`tests/fixtures/exercises/`).

## Protect the real editor

Nothing may write to the system clipboard or to Emre's Neovim state: no `wl-copy`, no `"+` or `"*`
registers, no shada or session files, nothing in `~/.config/nvim`. Neovim always starts with
`-n -i NONE` in a temporary directory; use `VIMGYM_NVIM_CLEAN=1` (factory-default Neovim) unless a
real-config run is the point.

## Where things live

- `exercises/<topic>/<id>.toml`: the exercise library; `exercises/order.toml`: the starter order.
- `src/vimgym/`: the Python package; `src/vimgym/nvim/lua/vimgym/`: the Lua code run inside Neovim.
- `.claude/skills/`: `add-exercise` and `remove-exercise`.
- `docs/superpowers/specs/2026-11-13-vimgym-design.md`: the design;
  `docs/superpowers/plans/2026-11-13-vimgym.md`: the implementation plan.
- Saved progress lives outside the repo, in `~/.local/state/vimgym/` (or `$XDG_STATE_HOME/vimgym`).

## Git

Personal repo: commit straight to `main`, no branches.
