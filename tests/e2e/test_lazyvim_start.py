"""What LazyVim does at VeryLazy must not break a session or touch the user's config: its news
check (which writes ~/.config/nvim/lazyvim.json) and a floating window that takes focus.
Factory-default Neovim with stubs."""

import pytest

pytestmark = pytest.mark.e2e

# As lazy.nvim fires VeryLazy (scheduled after UIEnter), and as LazyVim's VeryLazy handler, which
# runs before vimgym's: it calls the news check, and something opens a float that takes focus
# (as LazyVim's news window does) in a callback scheduled before vimgym's setup.
STUB = """
local log = %(log)s
local function note(text)
  local f = assert(io.open(log, 'a')); f:write(text .. '\\n'); f:close()
end
package.loaded['lazy'] = {}
package.loaded['lazyvim.util'] = {}
package.loaded['lazyvim.util.news'] = { setup = function() note('news') end }
vim.api.nvim_create_autocmd('User', { pattern = 'VeryLazy', callback = function()
  require('lazyvim.util.news').setup()
  vim.schedule(function()
    local buf = vim.api.nvim_create_buf(false, true)
    vim.api.nvim_buf_set_lines(buf, 0, -1, false, { 'A FLOATING NOTICE' })
    vim.api.nvim_open_win(buf, true, { relative = 'editor', row = 5, col = 5, width = 30,
      height = 3, border = 'single' })
    note('float')
  end)
end })
vim.api.nvim_create_autocmd('UIEnter', { callback = function()
  vim.schedule(function()
    vim.g.did_very_lazy = true
    vim.api.nvim_exec_autocmds('User', { pattern = 'VeryLazy' })
  end)
end })
"""


def stub(tmp_path):
    log = tmp_path / "lazyvim.log"
    log.touch()
    path = tmp_path / "lazyvim-stub.lua"
    path.write_text(STUB % {"log": '"' + str(log) + '"'}, encoding="utf-8")
    return ("--cmd", f"luafile {path}"), log


def test_a_float_at_start_and_the_news_check_do_not_reach_the_session(gym, tmp_path):
    nvim_args, log = stub(tmp_path)
    t = gym.run("duplicate-line", nvim_args=nvim_args)
    screen = t.wait_for("GOAL")
    assert "A FLOATING NOTICE" not in screen and "YOUR TEXT" in screen
    t.send("y", "y", "p")
    t.wait_gone()
    assert gym.journal()[0]["outcome"] == "clean"
    assert log.read_text().split() == ["float"]          # the float came; the news check did not
