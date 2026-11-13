"""The which-key hook, with stub which-key modules in factory-default Neovim."""

import pytest

pytestmark = pytest.mark.e2e

WARNING = "key counts may be too high: the which-key hook could not be installed"

# which-key is loaded, but its State.execute (the hook point) is gone, as after an update.
MOVED = """
package.loaded['which-key'] = {}
package.preload['which-key.state'] = function() return {} end
"""

# which-key loads only on the first `Q` (lazy-loaded, after vimgym's setup), as lazy.nvim does
# it: then `User LazyLoad`. `Q` then reads the next key itself and feeds it back as typed, as
# which-key does after a prefix key.
LATE = """
package.preload['which-key.state'] = function()
  return { execute = function(keys) vim.api.nvim_feedkeys(keys, 'mit', false) end }
end
vim.keymap.set('n', 'Q', function()
  if not package.loaded['which-key'] then
    package.loaded['which-key'] = {}
    vim.api.nvim_exec_autocmds('User', { pattern = 'LazyLoad', data = 'which-key.nvim' })
  end
  local key = vim.fn.getcharstr()
  require('which-key.state').execute(key)
end)
"""


def squeeze(text):
    return "".join(text.split())


def stub(tmp_path, text):
    path = tmp_path / "which-key-stub.lua"
    path.write_text(text, encoding="utf-8")
    return ("--cmd", f"luafile {path}")


def test_a_missing_hook_point_is_reported_in_the_strip_and_the_summary(gym, tmp_path):
    t = gym.run("duplicate-line", nvim_args=stub(tmp_path, MOVED))
    t.wait_for("GOAL")
    assert squeeze(WARNING) in squeeze(t.screen())     # the strip wraps
    t.send("y", "y", "p")
    t.wait_gone()
    assert squeeze(WARNING) in squeeze(t.output())


def test_the_hook_is_installed_when_which_key_loads_after_setup(gym, tmp_path):
    t = gym.run("duplicate-line", nvim_args=stub(tmp_path, LATE))
    t.wait_for("GOAL")
    t.send("Q", "y")                      # which-key loads, reads `y` and feeds it back
    t.send("y", "p")
    t.wait_gone()
    assert gym.journal()[0]["keys"] == ["Q", "y", "y", "p"]
    assert WARNING not in t.output()
