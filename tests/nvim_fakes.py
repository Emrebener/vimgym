"""Lua fakes loaded with `nvim --clean --cmd 'luafile ...'`, for tests of how vimgym protects the
real editor without starting it."""

from pathlib import Path

# persistence.nvim as the real one works (persistence/init.lua): start() registers a VimLeavePre
# save in the augroup `persistence`, which saves when a named normal buffer is left; stop()
# deletes that group. It is loaded on the event `load_on`, as LazyVim loads the real one on
# BufReadPre, and `hold_ms` then keeps Neovim busy, as other plugins loading would: a kill
# meanwhile is acted on right after, before vimgym's `-c` commands, through the normal exit
# (VimLeavePre).
# Behaviours: `cooperative`; `stuck` (stop() does nothing); `clipboard` (stop() puts `clipboard`
# back); `no-lazy-start` (lazy.nvim looks loaded, so vimgym waits for a VeryLazy that never comes).
# The log gets: loaded, stop, callback (the save callback ran), save (it would have saved),
# leave, copy (the clipboard was written).
PERSISTENCE = """
local log, mode, load_on, hold = %(log)s, %(mode)s, %(load_on)s, %(hold)d
local function note(text)
  local f = assert(io.open(log, 'a')); f:write(text .. '\\n'); f:close()
end
local function copy() note('copy') end
local function paste() return { {}, 'v' } end
vim.g.clipboard = { name = 'fake', copy = { ['+'] = copy, ['*'] = copy },
  paste = { ['+'] = paste, ['*'] = paste } }
local P = { _active = false }
function P.active() return P._active end
function P.start()
  P._active = true
  vim.api.nvim_create_autocmd('VimLeavePre', {
    group = vim.api.nvim_create_augroup('persistence', { clear = true }),
    callback = function()
      note('callback')
      local named = vim.tbl_filter(function(b)
        return vim.bo[b].buftype == '' and vim.api.nvim_buf_get_name(b) ~= '' end,
        vim.api.nvim_list_bufs())
      if #named > 0 then note('save') end
    end })
end
function P.stop()
  note('stop')
  if mode == 'stuck' then return end
  P._active = false
  pcall(vim.api.nvim_del_augroup_by_name, 'persistence')
  if mode == 'clipboard' then vim.o.clipboard = 'unnamedplus' end
end
vim.api.nvim_create_autocmd(load_on, { once = true, callback = function()
  package.loaded['persistence'] = P
  P.start()
  note('loaded')
  local busy_until = os.clock() + hold / 1000  -- like plugins loading: no events handled meanwhile
  while os.clock() < busy_until do end
end })
vim.api.nvim_create_autocmd('VimLeave', { callback = function() note('leave') end })
if mode == 'no-lazy-start' then package.loaded['lazy'] = {} end
"""


def persistence(directory: Path, mode: str, load_on: str = "BufNewFile",
                hold_ms: int = 0) -> tuple[Path, Path]:
    """Write the fake; returns (the Lua file, its log). `BufNewFile` fires for vimgym's
    placeholder (it does not exist) after the `--cmd` arguments and before the `-c` ones."""
    log = directory / f"persistence-{mode}.log"
    log.touch()
    script = directory / f"persistence-{mode}.lua"
    script.write_text(PERSISTENCE % {"log": _lua(str(log)), "mode": _lua(mode),
                                     "load_on": _lua(load_on), "hold": hold_ms},
                      encoding="utf-8")
    return script, log


def _lua(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
