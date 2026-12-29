package.path = arg[1] .. '/lua/?.lua;' .. package.path

local f = require('vimgym.format')
local raw = vim.api.nvim_replace_termcodes('V4j:s/^/- <CR>', true, false, true)
assert(vim.deep_equal(f.tokens(raw), { 'V', '4', 'j', ':', 's', '/', '^', '/', '-', '<Space>', '<CR>' }))
assert(f.typed(f.tokens(raw)) == 'V4j:s/^/- [Enter]')
local block = vim.api.nvim_replace_termcodes('<C-v>3jIa<Esc>', true, false, true)
assert(f.typed(f.tokens(block)) == '[Ctrl-v]3jIa[Esc]')

-- Typed bytes for a literal <, |, \, Tab, the Backspace key and a multi-byte character.
local mixed = '<|\\\t' .. vim.api.nvim_replace_termcodes('<BS>', true, false, true) .. 'ş'
-- (keytrans() gives | and \ as they are up to Neovim 0.12, as <Bar> and <Bslash> since 0.13)
assert(#f.tokens(mixed) == 6 and f.tokens(mixed)[1] == '<lt>', vim.inspect(f.tokens(mixed)))
assert(f.typed(f.tokens(mixed)) == '<|\\[Tab][Backspace]ş')
-- Same tokens and expected text as Python: keys.typed(['<lt>', '<Bar>', '<Bslash>', '<Tab>', '<BS>', 'ş'])
assert(f.typed({ '<lt>', '<Bar>', '<Bslash>', '<Tab>', '<BS>', 'ş' }) == '<|\\[Tab][Backspace]ş')
