-- Reset the editor state that outlives a buffer, so nothing from one exercise leaks into the next.
-- Undo history and lowercase marks need nothing here: every exercise gets a fresh buffer.
--
-- Not resettable from Lua in Neovim 0.12, so left as they are:
-- - the last change, repeated by `.`;
-- - the last substitution, repeated by `&`, `g&` and `:&&` (`:s` with no pattern also reuses
--   it). Its pattern is a separate one from the search pattern, and with no search pattern `n`
--   and `N` fall back to it (search.c, do_search), so after a `:s` exercise `n` still finds the
--   old `:s` pattern. Only another `:s`/`:g` with a non-empty pattern or a ShaDa read replace it;
--   nothing sets it back to empty;
-- - the read-only registers `:` (last command line, replayed by `@:`) and `.` (last inserted
--   text); `setreg()` refuses both with E354.
local M = {}

local REGISTERS = { '"', '-', '/' }
for r in ('0123456789abcdefghijklmnopqrstuvwxyz'):gmatch('.') do
  REGISTERS[#REGISTERS + 1] = r
end

-- Insert, visual, pending operator, command line: back to normal mode. The keys run when the
-- caller returns to the main loop; they are not typed, so the key counter never sees them.
local function leave_modes()
  if vim.api.nvim_get_mode().mode ~= 'n' then
    vim.api.nvim_feedkeys(vim.keycode('<C-\\><C-n>'), 'n', false)
  end
end

-- flash.nvim (under LazyVim) keeps the last f/t/F/T itself, for `;` and `,`.
local function reset_flash_char()
  local char = package.loaded['flash.plugins.char']
  if type(char) ~= 'table' then
    return
  end
  if char.state then
    pcall(char.state.hide, char.state)
  end
  char.char = nil
  char.state = nil
end

-- Call with the work window current: the jump list is per window.
function M.reset()
  leave_modes()
  for _, r in ipairs(REGISTERS) do
    vim.fn.setreg(r, {}) -- `/` too: the search pattern, so `n` has nothing to find
  end
  vim.v.hlsearch = 0
  vim.fn.histdel(':')
  vim.fn.histdel('/')
  vim.cmd('delmarks A-Z0-9')
  vim.cmd('clearjumps')
  vim.fn.setcharsearch({ char = '' }) -- Vim's own last f/t for `;` and `,`
  reset_flash_char()
end

return M
