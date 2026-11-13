package.path = arg[1] .. '/lua/?.lua;' .. package.path

local f = require('vimgym.format')
local raw = vim.api.nvim_replace_termcodes('V4j:s/^/- <CR>', true, false, true)
assert(vim.deep_equal(f.tokens(raw), { 'V', '4', 'j', ':', 's', '/', '^', '/', '-', '<Space>', '<CR>' }))
assert(f.typed(f.tokens(raw)) == 'V4j:s/^/- [Enter]')
local block = vim.api.nvim_replace_termcodes('<C-v>3jIa<Esc>', true, false, true)
assert(f.typed(f.tokens(block)) == '[Ctrl-v]3jIa[Esc]')
