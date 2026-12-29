# vimgym

A personal terminal tool for practising Vim. `vimgym` runs short exercises inside real Neovim with
Emre's own LazyVim config, counts keys and time, and schedules each exercise by how it went. It has
one user, and its stated failure condition is being "too much work": keep it small.

## Using it

```
vimgym [selector ...] [-n COUNT]   a session; a selector is a topic or an exercise id (default 8)
vimgym list                        every exercise by topic, its state, when it is next due
vimgym restore <id>                put a dropped exercise back
vimgym check [id ...]              replay taught solutions to prove they still work
```

In a session: `F1` shows the solution, `F2` drops the exercise, `:q` ends the session.
Install with `uv tool install --editable .` (editable, so repo changes apply at once).

## How it works

1. `cli.py` loads the library (`exercise.py`) and saved progress (`state.py`), and `schedule.py`
   picks the exercises: due ones first, then new ones, then not-yet-due ones to fill the session.
2. `session.py` writes a spec file and starts **one** Neovim for the whole session.
3. `nvim/lua/vimgym/session.lua` draws the strip, loads each exercise into a fresh scratch buffer,
   counts typed keys, ends an exercise the instant its goal is met, and appends the outcome to
   `journal.jsonl` right then. Keys come from `vim.on_key`, plus wrappers around `getchar()` and
   `getcharstr()` and expression mappings: since Neovim 0.13 `on_key` misses keys read there.
4. Back in Python, the journal is folded into `state.json` and kept in `history.jsonl`.

| File | Job |
|---|---|
| `src/vimgym/keys.py` | key notation: counting, readable words, bytes for Vim |
| `src/vimgym/exercise.py` | the TOML format, validation, the library |
| `src/vimgym/schedule.py` | outcomes, intervals, session selection (pure) |
| `src/vimgym/state.py` | saved progress, journal ingest, history |
| `src/vimgym/session.py`, `cli.py` | launching Neovim, the summary, the commands |
| `src/vimgym/check.py` | replay in headless Neovim (full config) and in `vim --clean` |
| `src/vimgym/paths.py` | where things live, and the protected Neovim start command |
| `nvim/lua/vimgym/` | `session` (the session), `strip` (pure rendering), `isolate` (reset between exercises), `protect` (clipboard, session saver), `replay` (for `check`), `format` (typed keys) |

## Protect the real editor

A session runs Emre's real config, so these rules are not negotiable. Each exists because the
failure happened or nearly did.

- **Nothing may reach his clipboard, Neovim history, saved sessions or `~/.config/nvim`.** No
  `wl-copy`, no `"+`/`"*` registers, no shada or session files.
- **Start Neovim only through `paths.nvim_start()`**, with `-n -i NONE`, in a temporary directory.
  It adds an exit guard before the config, clears `clipboard` and stops the session saver as the
  first command after it, and fails closed if vimgym's module does not load.
- **The placeholder file argument must not exist on disk.** It keeps LazyVim's dashboard away, but
  an existing file fires `BufReadPre`, which loads persistence.nvim before any vimgym code runs. A
  test killed in that window wrote junk into his sessions folder.
- **Protection is applied again after `User VeryLazy`**, because LazyVim restores
  `clipboard=unnamedplus` there. `check` and sessions refuse to feed or accept keys while
  `protect.problem()` reports one.
- **Never return `''` from `vim.on_key`** (it deadlocks at a "Press ENTER" prompt), and quit through
  the one guarded quit function.
- **Never run `vimgym` against his real progress to try something.** Set
  `VIMGYM_STATE_DIR=$(mktemp -d)`; otherwise exercises get recorded as solved before he sees them.

## Tests

- `uv run pytest -q` is safe to run at any time: an autouse fixture gives every test a temporary
  state directory and factory-default Neovim (`VIMGYM_NVIM_CLEAN=1`).
- Tests marked `realconfig` start Emre's own editor and run only with `VIMGYM_REALCONFIG=1`. Each
  such run appends to his Neovim logs and can trigger lazy.nvim's plugin update check, so run them
  deliberately: after touching `session.lua`, `protect.lua`, `replay.lua` or `paths.py`, and after
  a plugin update (`:Lazy update`), because key counting hooks into which-key's internals.
- End-to-end tests drive a real Neovim through tmux on its own server (`tmux -L vimgym-test`).
  Environment for the command goes through `env` **inside the command line**; tmux ignores some
  variables passed with `-e`, which is how a test once started the real config by accident.
- A test that kills a real-config session early must redirect `XDG_STATE_HOME` to a temporary
  directory, so a failure cannot write into his Neovim state.
- `tests/lua/*_test.lua` are Lua unit tests, run by `tests/test_lua.py` with `nvim --clean -l`.
- `uv run python tests/e2e/play.py <id ...>` (or `--topic <name>`) plays exercises with their
  taught keys in a real-config session, with a temporary state directory, and reports each outcome.

## Exercises

- One TOML file per exercise: `exercises/<topic>/<id>.toml`; `exercises/order.toml` is the order in
  which the starter set is introduced. Exercises Emre adds himself are not listed there, so they
  come first.
- Each teaches **one** technique, as steps with a plain-words explanation; he found compact key
  notation (`<CR>`, `<C-V>`) hard to read. Label `core` means the taught keys work the same in
  plain Vim, `lazyvim` means they need Neovim or LazyVim.
- Add and remove them with the skills in `.claude/skills/` (`add-exercise`, `remove-exercise`);
  the format and every authoring rule are in `add-exercise/SKILL.md`.
- `vimgym check` must pass for anything new. It replays under the full config and, for `core`, in
  real Vim, so a solution that only works under LazyVim cannot keep a `core` label. It also works
  without LazyVim, but a LazyVim config that did not fully load fails every exercise.

## Conventions

- Python standard library only at runtime; pytest is the one dev dependency.
- Personal repo: commit straight to `main`.
- Deleting a file is its own visible step, never part of a chained command.
- Saved progress lives outside the repo: `$VIMGYM_STATE_DIR`, else `$XDG_STATE_HOME/vimgym`, else
  `~/.local/state/vimgym/`.

## Known limits

- Exercise keys that write the clipboard through a command (`:y +`, `setreg('+', …)`) are not
  rejected; only `"+`, `"*`, `@+`, `@*` are.
- At 80×24 the `F1` solution can crowd out the work pane; about 100×30 is comfortable.
- Two `vimgym` commands folding results in within milliseconds of each other can raise an error
  and duplicate a history line (saved progress stays correct).
- The flash-jump exercise cannot be replayed, so `check` skips and lists it.
- Not in the starter set: the normal-mode `&`, a named register, flash inside an operator.
