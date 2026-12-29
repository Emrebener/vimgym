# vimgym

Short Vim practice sessions inside your real Neovim.

vimgym opens your own editor, with your own config, on a small piece of text and a goal. You make
the edit (or get the cursor to the right place), the exercise ends by itself, and the next one
loads. It remembers how each one went and brings back what is fading, so things you nail disappear
for weeks and things you fumble stay close.

It was built for one setup (Neovim with LazyVim on Linux) and one person, and it is meant to stay
small: 50 exercises on the techniques that pay off daily, sessions of a few minutes, no streaks and
no backlog.

## Screenshots

Taken in factory-default Neovim (`VIMGYM_NVIM_CLEAN=1`) with a temporary state directory, not in
the real config, so the colours and status lines are Neovim's defaults.
`scripts/screenshots/make.sh` regenerates them (it needs tmux, Chromium and the JetBrainsMono Nerd
Font); check each image before committing.

An exercise: the strip with the goal, your text on the left and the target on the right:

![An exercise with the strip, the text to edit and the target](docs/screenshots/session.png)

The same exercise after `F1`, with the taught solution as steps:

![The solution shown as steps with an explanation each](docs/screenshots/solution.png)

The summary printed when Neovim closes:

![The summary of a two-exercise session](docs/screenshots/summary.png)

## Install

Requirements: Neovim (tested on 0.12.6 and 0.13.0), Python 3.12 or newer, and
[uv](https://docs.astral.sh/uv/). LazyVim is what it was built with, but it is not required.
`vimgym check` also needs plain `vim`; the test suite needs `tmux`.

```sh
git clone https://github.com/Emrebener/vimgym.git
cd vimgym
uv tool install --editable .
```

The install has to be editable: exercises are read from this folder, so keep the clone, and
anything you add shows up at once. A plain install (`uv tool install git+https://...`) has no
exercises.

## A session

```sh
vimgym
```

Use a terminal of about 100×30 or larger. Neovim opens looking roughly like this:

```
 1/8  ░░░░░░░░░░░░░░░░░░░░░░░░  0%   ✓ 0 clean  ~ 0 long  ◐ 0 with solution  ✗ 0 dropped   F1 solution · F2 drop · :q quit
 LAST  —
 GOAL  Turn the five retro topics into a list: put "- " in front of each.   [core]
──────────────────────────────────────────────────┬──────────────────────────────────────────────────
 YOUR TEXT                                        │ TARGET  (read-only)
 Retro, sprint 14                                 │ Retro, sprint 14
                                                  │
 What went well                                   │ - What went well
 What slowed us down                              │ - What slowed us down
 Flaky tests in CI                                │ - Flaky tests in CI
```

- The **strip** at the top shows where you are in the session, how the last exercise went, and the
  current goal. `[core]` means the technique works the same in plain Vim; `[lazyvim]` means it
  needs Neovim or LazyVim.
- Edit **your text** until it matches the **target**. Some exercises have no target: a word is
  highlighted and the goal is to put the cursor on its first character.
- The exercise ends the moment the goal is met. Any way of getting there counts.

Keys during a session:

| Key | What it does |
|---|---|
| `F1` | shows the solution as steps with explanations, resets the exercise, and lets you type it |
| `F2` | drops the exercise for good (undo with `vimgym restore <id>`) |
| `:q` | ends the session; the exercise in progress is not recorded |

Pressing `F1` looks like this:

```
 SOLUTION   V   4j   :   s/^/- /   Enter

   V          start selecting whole lines: the current line is highlighted
   4j         stretch the selection four lines down, over all five topics
   :          open the command line; Vim fills in '<,'> by itself, which means "the selected lines"
   s/^/- /    substitute: replace the start of each line with "- "
   Enter      run it on the selected lines
```

When Neovim closes you get a summary:

```
2 of 2 done: 1 clean, 0 long, 1 with solution, 0 dropped
  duplicate-line   clean             3 keys     1.4s   you: yyp
  swap-lines       with solution     3 keys     2.1s   you: ddp
```

## How it decides what comes back

Each finished exercise gets one outcome, and that sets when you see it again.

| Outcome | Meaning | Comes back |
|---|---|---|
| clean | done in at most 1.5 times the keys of the taught solution | in 14 days the first time, then after growing gaps (up to 180 days) |
| long | done, but with more keys than that | in 3 to 14 days |
| with solution | done after pressing `F1` | tomorrow |
| dropped | removed with `F2` | never, until restored |

A session takes, in order: exercises that are due (the ones you needed the solution for first),
then exercises you have never seen, then ones that are not due yet, to fill the session. If you stay
away for weeks you get the handful most worth doing, not a pile.

## Commands

```sh
vimgym                     # 8 exercises, chosen by what most needs refreshing
vimgym -n 15               # the same, with 15
vimgym substitution        # only that topic
vimgym prepend-list        # that exact exercise
vimgym visual macros -n 6  # topics and ids can be mixed
vimgym list                # every exercise by topic: label, state, next due date
vimgym restore <id>        # put a dropped exercise back
vimgym check [id ...]      # replay the taught solutions to prove they still work
vimgym --help
```

States in `vimgym list`: `new` (never tried), `shaky` (last time was long or with the solution),
`solid` (last time was clean), `dropped`.

## What is in it

| Topic | Exercises | Examples |
|---|---|---|
| `line-motion` | 4 | `^`, `A`, `f` and `;` |
| `word-motion` | 3 | `w`, `b`, `W` with counts |
| `file-motion` | 6 | line numbers, `G`, `}`, `%`, `/`, `*` |
| `operators` | 4 | `dw`, `ct,`, `D`, `C` |
| `text-objects` | 5 | `ciw`, `ci"`, `da(`, `dap`, `cit` |
| `line-tricks` | 5 | `J`, `>>`, `o`, `O`, `Ctrl-a` |
| `visual` | 5 | line selection, block insert, append and change, `o` |
| `repeat` | 3 | `.`, `cgn` |
| `substitution` | 4 | `:s` on a selection, `:%s`, the `g` flag, `&` |
| `yank-put` | 4 | `yyp`, `xp`, `ddp`, the `"0` register |
| `macros` | 2 | record, replay, replay with a count |
| `marks` | 2 | `ma` and `` `a ``, `Ctrl-o` |
| `lazyvim` | 3 | flash jump, `gcc`, `gcip` |

## Adding and removing exercises

An exercise is one TOML file, `exercises/<topic>/<id>.toml`: a goal, the start text, the target (or
the spot to land on), and the taught solution as steps with a plain-words explanation each.

```toml
title = "Put the same text in front of several lines with :s"
label = "core"
kind = "edit"
goal = 'Turn the five retro topics into a list: put "- " in front of each.'
cursor = [3, 1]
start = '''
Retro, sprint 14

What went well
What slowed us down
'''
target = '''
Retro, sprint 14

- What went well
- What slowed us down
'''

[[solution]]
keys = "V"
does = "start selecting whole lines: the current line is highlighted"

[[solution]]
keys = "j"
does = "stretch the selection one line down"
# ... one block per step
```

The easy way is to start Claude Code in this folder and describe what tripped you up; the
`add-exercise` skill writes the file and verifies it, and `remove-exercise` deletes one. By hand,
write the file and run `vimgym check <id>`: it replays the solution in Neovim under your config
and, for `core` exercises, in plain Vim, and fails if the result is not the target. Exercises you
add yourself are shown before the rest of the starter set.

## What it does to your editor

A session is your real Neovim with your real config. Under LazyVim, vimgym takes care to leave no
trace:

- yanks and deletes inside exercises do not reach the system clipboard;
- no Neovim history is read or written, and no editor session is saved;
- nothing is written to `~/.config/nvim`.

Two things any start of your Neovim does still happen: it appends to Neovim's log files, and
lazy.nvim may run its periodic plugin update check.

With another config, some of this may not hold:

- the clipboard is protected by clearing Neovim's `clipboard` option, so a mapping that names the
  clipboard register itself (such as `y` mapped to `"+y`) still copies to it;
- persistence.nvim, LazyVim's session saver, is the only one vimgym stops. Any other runs as usual,
  in the temporary folder the session starts in;
- whatever else your config does when Neovim starts or exits, it does here too.

Progress is saved in `~/.local/state/vimgym/` (or `$XDG_STATE_HOME/vimgym`, or `$VIMGYM_STATE_DIR`).
Delete that folder to start over.

## Good to know

- On a very small terminal (80×24) the `F1` solution can crowd out the text.
- Key counting hooks into the which-key plugin. After updating plugins, run
  `VIMGYM_REALCONFIG=1 uv run pytest -m realconfig` in this folder; if the hook ever breaks, the
  session says so in the strip.
- Without LazyVim everything works except `flash-jump`, which needs the flash plugin: drop it with
  `F2`. An exercise can also behave differently if your config remaps the keys it teaches.
- `vimgym check` replays under whatever config you have. If that is LazyVim, it first verifies that
  flash and mini.ai are loaded.

## Working on it

`uv run pytest` runs the tests against factory-default Neovim and temporary folders, so it is safe
at any time. `CLAUDE.md` describes how the code is laid out and the rules for touching anything that
runs under the real config.

## License

[MIT](LICENSE)
