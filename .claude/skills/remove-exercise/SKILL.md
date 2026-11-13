---
name: remove-exercise
description: Find a vimgym exercise by id or description, show its file and delete it as its own visible step. Use when the user wants to remove or delete an exercise for good.
---

# Remove a vimgym exercise

vimgym keeps one TOML file per exercise at `exercises/<topic>/<id>.toml`; the file name is the id.
Removing an exercise means deleting that one file. Nothing else needs cleaning up: saved progress
for an id that no longer exists is pruned automatically the next time any `vimgym` command runs
(while every exercise file loads without problems; a broken file pauses pruning so it cannot cost
saved progress).

## 1. Find it

- Run `vimgym list` (or `uv run vimgym list` if `vimgym` is not on PATH): every exercise by topic,
  with its id and label.
- Given an id, the file is `exercises/*/<id>.toml`; find the exact path with
  `ls exercises/*/<id>.toml`.
- Given a description, search the titles and goals, for example
  `grep -ri -e '^title' -e '^goal' exercises/`, and match on the technique.
- If nothing matches, or more than one exercise could be meant, show the candidates (id and title)
  and ask which one. Never guess.

## 2. Show it

Read the file and show the user its path and whole content.

- If you found it from a description rather than an exact id, ask the user to confirm it is the
  right one before deleting.
- Run `git status --short <path>`. If it prints anything, git cannot fully bring the file back
  (`??`: never committed; `M`: local edits would be lost): say so and ask before deleting.
- If the user may only want it out of rotation for a while, mention once that pressing `F2` on it
  during a session drops it without deleting anything, and `vimgym restore <id>` brings it back.

## 3. Delete it

Delete exactly that one file in a separate command that names it, and nothing else in the
command:

```
rm exercises/<topic>/<id>.toml
```

Never a glob, never `-r`, never chained with `&&`, `;` or a pipe. Leave the topic directory in
place even if it is now empty; an empty directory does nothing.

If the id is listed in `exercises/order.toml` (a starter exercise), leave it there: an id with no
file is harmless, and the removal stays a one-file change.

## 4. Confirm and finish

Run `vimgym list` again and confirm the exercise is gone and no `vimgym: ...` problem lines were
printed. Do not commit. End by telling the user which file was deleted, that its saved progress
has been pruned, and that the deletion is uncommitted: `git restore <path>` brings the file back,
but its saved progress does not come back, so it starts again as new.
