"""Counting keys that a mapping reads itself with getcharstr(), as flash's `f` and mini.ai's text
objects do under LazyVim. Since Neovim 0.13 `vim.on_key` no longer sees those keys."""

import pytest

pytestmark = pytest.mark.e2e

# `f` as flash maps it: it reads the character to find itself.
FIND = """
vim.keymap.set('n', 'f', function()
  vim.fn.search(vim.fn.getcharstr(), 'W', vim.fn.line('.'))
end)
"""

# `Q` looks at the next key without taking it, as which-key does before it opens, and logs it.
PEEK = """
vim.keymap.set('n', 'Q', function()
  vim.wait(500, function() return vim.fn.getcharstr(1) ~= '' end)
  vim.fn.writefile({ vim.fn.getcharstr(1) }, %r)
end)
"""

# `i` after an operator as mini.ai maps it: an expression mapping that reads the object's name, in
# a function it tail-calls. Neovim 0.13 then does not report the `i` as typed either.
TEXT_OBJECT = """
local function object() return 'i' .. vim.fn.getcharstr() end
vim.keymap.set('o', 'i', function() return object() end, { expr = true })
"""

# `Q` reads two keys and feeds them back as typed, as which-key does; the first of them, `Z`, is
# an expression mapping that reads the second.
FED_BACK = """
package.loaded['which-key'] = {}
package.loaded['which-key.state'] =
  { execute = function(keys) vim.api.nvim_feedkeys(keys, 'mit', false) end }
vim.keymap.set('n', 'Q', function()
  local keys = vim.fn.getcharstr() .. vim.fn.getcharstr()
  require('which-key.state').execute(keys)
end)
vim.keymap.set('n', 'Z', function() return vim.fn.getcharstr() end, { expr = true })
"""


def config(tmp_path, text):
    path = tmp_path / "getchar.lua"
    path.write_text(text, encoding="utf-8")
    return ("--cmd", f"luafile {path}")


def test_a_key_read_by_a_mapping_is_counted_once(gym, tmp_path):
    t = gym.run("find-arrow", nvim_args=config(tmp_path, FIND))
    t.wait_for("GOAL")
    t.send("f", "t")
    t.wait_gone()
    assert gym.journal()[0]["keys"] == ["f", "t"]


def test_keys_replayed_by_a_macro_are_not_counted(gym, tmp_path):
    t = gym.run("duplicate-line", nvim_args=config(tmp_path, FIND))
    t.wait_for("GOAL")
    t.send("q", "a", "f", "n", "q", "0", "@", "a", "y", "y", "p")
    t.wait_gone()
    assert gym.journal()[0]["keys"] == list("qafnq0@ayyp")


def test_a_key_a_mapping_only_looks_at_is_counted_once(gym, tmp_path):
    seen = tmp_path / "peeked"
    t = gym.run("duplicate-line", nvim_args=config(tmp_path, PEEK % str(seen)))
    t.wait_for("GOAL")
    t.send("Q", "y", "y", "p")
    t.wait_gone()
    assert seen.read_text() == "y\n"        # it did look at a waiting key
    assert gym.journal()[0]["keys"] == ["Q", "y", "y", "p"]


def test_an_expression_mapping_that_reads_a_key_is_counted_itself(gym, tmp_path):
    t = gym.run("duplicate-line", nvim_args=config(tmp_path, TEXT_OBJECT))
    t.wait_for("GOAL")
    t.send("y", "i", "w", "y", "y", "p")
    t.wait_gone()
    assert gym.journal()[0]["keys"] == list("yiwyyp")


def test_an_expression_mapping_fed_back_by_which_key_is_counted_once(gym, tmp_path):
    t = gym.run("duplicate-line", nvim_args=config(tmp_path, FED_BACK))
    t.wait_for("GOAL")
    t.send("Q", "Z", "l", "y", "y", "p")
    t.wait_gone()
    assert gym.journal()[0]["keys"] == list("QZlyyp")
