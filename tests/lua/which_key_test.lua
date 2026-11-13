-- The key counter's which-key bookkeeping, with stub which-key modules (factory-default Neovim).
package.path = arg[1] .. '/lua/?.lua;' .. package.path

local session = require('vimgym.session')
local T = session._test
local S = T.state
local warnings = vim.fn.tempname()
S.spec = { warnings = warnings }

local function fresh()
  S.active, S.keys, S.refed = true, {}, {}
end

local function stub_which_key(state)
  package.loaded['which-key'] = {}
  package.loaded['which-key.state'] = state
end

-- which-key absent: no hook, no warning, every key counted.
fresh()
T.watch_which_key()
T.on_key(nil, 'g')
T.on_key(nil, 'g')
assert(vim.deep_equal(S.keys, { 'g', 'g' }))
assert(S.which_key_warning == nil and vim.fn.filereadable(warnings) == 0)

-- Skip: the copy which-key feeds back as typed is passed over.
local fed = {}
local feedkeys = vim.api.nvim_feedkeys
vim.api.nvim_feedkeys = function(keys, flags) fed[#fed + 1] = keys .. '|' .. flags end
local state = { execute = function(keys) vim.api.nvim_feedkeys(keys, 'mit', false) end }
stub_which_key(state)
T.watch_which_key()
T.watch_which_key() -- a second install (LazyLoad after setup) must not wrap twice
fresh()
T.on_key(nil, 'g')    -- typed
T.on_key(nil, 'g')    -- typed, read by which-key itself
state.execute('gg')   -- which-key feeds both back
assert(vim.deep_equal(S.refed, { 'g', 'g' }), vim.inspect(S.refed))
T.on_key(nil, 'g')
T.on_key(nil, 'g')
assert(vim.deep_equal(S.keys, { 'g', 'g' }) and #S.refed == 0)
assert(vim.deep_equal(fed, { 'gg|mit' }))

-- Mismatch: a copy that never comes must not swallow a later key.
fresh()
state.execute('x')
T.on_key(nil, 'y')
T.on_key(nil, 'x')
assert(vim.deep_equal(S.keys, { 'y', 'x' }), vim.inspect(S.keys))

-- An error in the bookkeeping never stops which-key's own feed.
fresh()
S.refed = nil
fed = {}
state.execute('z')
assert(vim.deep_equal(fed, { 'z|mit' }))
vim.api.nvim_feedkeys = feedkeys

-- which-key loaded, but its hook point gone: a warning, in the session and for the summary.
package.loaded['vimgym.session'] = nil
local again = require('vimgym.session')._test
again.state.spec = { warnings = warnings }
stub_which_key({})
again.watch_which_key()
local text = 'key counts may be too high: the which-key hook could not be installed'
assert(again.state.which_key_warning == text, tostring(again.state.which_key_warning))
assert(vim.deep_equal(vim.fn.readfile(warnings), { text }))
