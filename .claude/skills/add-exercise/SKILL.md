---
name: add-exercise
description: Write a new vimgym exercise from the user's plain-words description of a Vim technique, check it with vimgym check and show it. Use when the user wants to add, write or create an exercise.
---

# Add a vimgym exercise

vimgym runs Vim practice exercises inside the user's real Neovim (LazyVim). Each exercise is one
TOML file, `exercises/<topic>/<id>.toml`; the file name is the id. Adding one never touches code.
`src/vimgym/exercise.py` holds the rules a file must pass; read it if a load error is unclear.

## 1. Pin down the technique, topic, id and label

- Turn the user's description into **one** technique: the keys the exercise teaches, even when
  another way takes fewer keys. If it fits more than one technique or you cannot tell which keys
  they mean, ask one short question naming the candidates. Do not guess.
- Run `vimgym list` and search `exercises/` for the same keys. If an exercise already teaches it,
  say which and ask before adding a near-duplicate.
- **Topic** is the directory: `ls exercises/` and reuse one that fits (planned: `line-motion`,
  `word-motion`, `file-motion`, `operators`, `text-objects`, `line-tricks`, `visual`, `repeat`,
  `substitution`, `yank-put`, `macros`, `marks`, `lazyvim`). Make a new one only if none fits.
- **Id**: short, only `a-z`, `0-9`, `-`; unique across topics, not a topic name, not `list`,
  `check` or `restore`.
- **Label**: `core` if the solution and alternative work the same in plain Vim; `lazyvim` if they
  need Neovim or LazyVim (flash jumps, `gc` comments).

## 2. Write the file

A complete example, `exercises/substitution/append-to-lines.toml`:

```toml
title = "Append text to several lines with :s"
label = "core"
kind = "edit"
goal = "Put a comma after each colour."
cursor = [2, 5]
filetype = "python"
start = '''
colours = [
    "red"
    "green"
    "blue"
]
'''
target = '''
colours = [
    "red",
    "green",
    "blue",
]
'''

[[solution]]
keys = "V"
does = "select the whole current line"

[[solution]]
keys = "2j"
does = "stretch the selection two lines down"

[[solution]]
keys = ":"
does = "open the command line; vim fills in '<,'> meaning \"the selected lines\""

[[solution]]
keys = "s/$/,/"
does = "replace the end of each line ($) with a comma"

[[solution]]
keys = "<CR>"
does = "run it"

[[also]]
keys = "<C-v>2j$A,<Esc>"
does = "block-select down to the line ends, then type the comma once for all three lines"
```

- Allowed fields: those above, with `kind = "move"` taking `land_on` instead of `target`;
  `filetype` (syntax highlighting) is optional. Steps hold only `keys` and `does`.
- `goal`: one short sentence saying what to achieve, never which keys. `start`: small and
  realistic, at most 12 lines. Use `'''` literal strings so `\` stays literal.
- `cursor = [line, column]`, 1-based; columns count characters, not bytes (`ş`, `→` are one).
- `target` must match exactly, line by line, trailing spaces included; the newline before the
  closing `'''` is not part of the text. `land_on = [line, column, length]`: the cursor must end on
  that line and column; `length` is only how many characters are highlighted.
- **Stepped solution**: several `[[solution]]` blocks, each a meaningful piece of the keys with a
  plain-words `does` that someone who cannot read Vim notation can follow.
- One taught technique per exercise. At most one `[[also]]`, holding the whole alternative; leave it
  out if none is worth knowing. On a `core` exercise it must work in plain Vim too.
- **Keys** are in Vim notation: plain characters, `<CR>`, `<Esc>`, `<Tab>`, `<BS>`, `<Space>`,
  `<C-a>` to `<C-z>`, `<lt>`, `<bar>`, `<bslash>`; the Vim replay knows no other names. Any
  `<word>` is read as a key name, so literal text like `<div>` must be written `<lt>div>`.
- `<label>` stands for the label flash shows on the target: `lazyvim` exercises only, and `vimgym
  check` skips them because it cannot replay it.
- **Never** use the `"+` or `"*` registers, `@+` or `@*`: they write to the user's real system
  clipboard, also during `vimgym check`.
- Nothing carries over from before the exercise: a `.`, `&`, `;`, `n`, `@a` or put must use
  something done earlier in the same solution.
- Do not add the id to `exercises/order.toml`: it orders the starter set, and the user's own
  additions are scheduled ahead of it anyway.

**Rules for `core`** (where LazyVim differs from plain Vim):

- Do not teach `s`, `S`, `H` or `L`; LazyVim repurposes them (flash, buffer switching).
- `/`, `?`, `*`, `#` ignore case under LazyVim: the text must not hold the pattern in another case.
- `f`, `t`, `;` are flash under LazyVim and carry on to later lines: the target character must
  appear later on the cursor's own line, often enough for every `;`.
- `n` / `N` are always forward / backward under LazyVim: none after a backward search (`?`, `#`).
- Text objects (`ciw`, `ci"`, `da(` ...): start with the cursor inside the object.
- `>>` indents 2 spaces (with no `filetype`), `J` puts 1 space after a full stop, `o`/`O` keep the
  indent and continue comment leaders. `check` copies the formatting options into Vim; write
  `target` as LazyVim produces it, and avoid a full stop at a `J` join and comments before `o`/`O`.
- `<` / `>` on a selection: do not rely on the selection being kept or dropped afterwards.

## 3. Check it

Run `vimgym check <id>` (`uv run vimgym check <id>` if `vimgym` is not on PATH). It replays the
solution and alternative headless under the user's real Neovim config, and a `core` exercise also
in `vim --clean`. It is safe: it clears the `clipboard` option and stops the session saver before
feeding any key. Success ends with `1 checked: 1 passed, 0 failed, 0 skipped`.

- `vimgym: <path>: <message>` for your file: fix it and check again. Problems in other files are
  listed too; mention them, do not fix them unasked.
- `FAIL <id>: solution in Neovim: ...`: the keys do not do what you thought. Fix the keys or the
  text; never copy the replayed text into `target` without understanding the difference.
- A `core` exercise failing **only in Vim**: rewrite it to work in both (see the rules above), or
  relabel it `lazyvim` if the technique really needs LazyVim. Tell the user which and why.
- `config not fully loaded`, a refusal, or a timeout: **stop** and tell the user what it printed.
  Do not work around it (no `VIMGYM_NVIM_CLEAN`, no config changes).

## 4. Finish

Show the user the whole file and say how to try it: `vimgym <id>`. Do not commit. End by saying
which file was added and that it is uncommitted.
