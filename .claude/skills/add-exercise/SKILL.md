---
name: add-exercise
description: Write a new vimgym exercise from the user's plain-words description of a Vim technique, check it with vimgym check and show it. Use when the user wants to add, write or create an exercise.
---

# Add a vimgym exercise

vimgym runs Vim practice exercises in the user's real Neovim (LazyVim). Each is one TOML file,
`exercises/<topic>/<id>.toml` (the file name is the id); no code changes. `src/vimgym/exercise.py`
holds the rules a file must pass.

## 1. Pin down the technique, topic, id and label

- Turn the description into **one** technique: the keys taught, even if another way is shorter.
  If it fits several or the keys are unclear, ask one short question naming the candidates; do
  not guess. If `vimgym list` or `exercises/` shows it is already taught, say so.
- **Topic** is the directory: `ls exercises/` and reuse one that fits (planned: `line-motion`,
  `word-motion`, `file-motion`, `operators`, `text-objects`, `line-tricks`, `visual`, `repeat`,
  `substitution`, `yank-put`, `macros`, `marks`, `lazyvim`). Make a new one only if none fits.
- **Id** and any new topic: only `a-z`, `0-9`, `-`; never `list`, `check` or `restore`. The id is
  short, unique across topics and not a topic name. **Label**: `core` if the solution and
  alternative work the same in plain Vim; `lazyvim` if they need Neovim or LazyVim (flash, `gc`).

## 2. Write the file

A complete example, `exercises/substitution/append-to-lines.toml`:

```toml
title = "Append text to several lines with :s"
label = "core"
kind = "edit"
goal = "Put a comma after each colour."
cursor = [2, 5]
start = '''
colours = [
    "red"
    "blue"
]
'''
target = '''
colours = [
    "red",
    "blue",
]
'''

[[solution]]
keys = "V"
does = "select the whole current line"

[[solution]]
keys = "j"
does = "stretch the selection one line down"

[[solution]]
keys = ":"
does = "open the command line; vim fills in '<,'> meaning \"the selected lines\""

[[solution]]
keys = "s/$/,/<CR>"
does = "replace the end of each line ($) with a comma, and run it"

[[also]]
keys = "<C-v>j$A,<Esc>"
does = "block-select down to the line ends, then type the comma once for both lines"
```

- Fields: those above, and optional `filetype` (syntax highlighting). `kind = "move"` takes
  `land_on = [line, column, length]` instead of `target`: the cursor must end on that line and
  column; `length` is only how many characters are highlighted. Anything else is an error.
- `goal`: one short sentence saying what to achieve, never which keys. `start`: at most 12 lines.
  `cursor`: 1-based, characters not bytes. `target` must match exactly, trailing spaces included;
  the newline before the closing `'''` is not part of the text.
- Write `keys` containing `\` or `"` as a literal string, `keys = 's/\d\+/n/'`: in `"..."`, `\d`
  or `\+` is a TOML error. Use `'''` for `start` and `target` for the same reason.
- **Stepped solution**: several `[[solution]]` blocks, each a meaningful piece of the keys with a
  plain-words `does` that someone who cannot read Vim notation can follow. One technique per
  exercise; at most one `[[also]]` (optional), and on `core` it must work in plain Vim too.
- **Keys** are Vim notation: plain characters, `<CR>`, `<Esc>`, `<Tab>`, `<BS>`, `<Space>`,
  `<C-a>` to `<C-z>`, `<lt>`, `<bar>`, `<bslash>`; the Vim replay knows no other names. Any
  `<word>` is read as a key name, so literal text like `<div>` must be written `<lt>div>`.
  `<label>` (the label flash shows on the target) is for `lazyvim` exercises only.
- **Never** use `"+`, `"*`, `@+` or `@*`: they reach the real system clipboard, even in `check`.
- Nothing carries over: a `.`, `&`, `;`, `n`, `@a` or put must use an earlier step of the solution.
- Do not add the id to `exercises/order.toml`; the user's own additions are scheduled first anyway.

**Rules for `core`** (where LazyVim differs from plain Vim):

- Do not teach `s`, `S`, `H` or `L`; LazyVim repurposes them (flash, buffer switching).
- `/`, `?`, `*`, `#` ignore case under LazyVim: the text must not hold the pattern in another case.
- `f`, `t`, `;` are flash under LazyVim and cross lines: the target character must appear later
  on the cursor's own line, often enough for every `;`.
- `n` / `N` are always forward / backward under LazyVim: none after a backward search (`?`, `#`).
- Text objects (`ciw`, `ci"`, `da(` ...): start with the cursor inside the object.
- `<` / `>` on a selection: do not rely on the selection being kept or dropped afterwards.
- `>>` indents 2 spaces by default, but by the user's settings elsewhere: give the exercise a
  `filetype` that sets its own indent, such as `yaml`. `J` puts 1 space after a full
  stop, `o`/`O` keep the indent and continue comment leaders. Write `target` as LazyVim does it;
  avoid a full stop at a `J` join and comments before `o`/`O`.

## 3. Check it

Run `vimgym check <id>` (`uv run vimgym check <id>` if `vimgym` is not on PATH). It replays the
keys headless under the user's real Neovim config, and `core` ones also in `vim --clean` with the
same formatting options. It is safe: it clears `clipboard` and stops the session saver before any
key. Success ends `1 checked: 1 passed, 0 failed, 0 skipped`; with `<label>` it is
`1 checked: 0 passed, 0 failed, 1 skipped`, as a flash label cannot be replayed.

- `vimgym: <path>: <message>` lines: fix your file; mention other files' problems, do not fix them.
- `FAIL <id>: solution in Neovim: ...`: the keys do not do what you thought. Fix the keys or the
  text; never copy the replayed text into `target` without understanding the difference.
- A `core` exercise failing **only in Vim**: rewrite it to work in both, drop the `[[also]]` if
  only the alternative fails, or relabel it `lazyvim` if the technique needs LazyVim. Say which.
- `config not fully loaded`, a refusal, or a timeout: **stop** and tell the user what it printed.
  Do not work around it (no `VIMGYM_NVIM_CLEAN`, no config changes).

## 4. Finish

Show the user the whole file and the check's summary line (for a skipped exercise, say it was not
replayed), and how to try it: `vimgym <id>`. Do not commit; end by saying which file was added and
that it is uncommitted.
