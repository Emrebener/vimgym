-- Typed keys as tokens and as shown text. `typed` gives the same results as Python's
-- `vimgym.keys.typed`; keep the two in step.
local M = {}

local NAMED = { cr = 'Enter', esc = 'Esc', tab = 'Tab', space = 'Space', bs = 'Backspace' }
local LITERAL = { lt = '<', bar = '|', bslash = '\\' }

-- Raw typed bytes (as `vim.on_key` gives them) as keys in `keytrans()` notation:
-- "V\r" -> { 'V', '<CR>' }. A literal `<` comes out as '<lt>'.
function M.tokens(raw)
  local shown = vim.fn.keytrans(raw)
  local out = {}
  local i = 1
  while i <= #shown do
    local token = shown:match('^<[^<>]+>', i)
      or shown:match('^[^\128-\191][\128-\191]*', i)
      or shown:sub(i, i)
    out[#out + 1] = token
    i = i + #token
  end
  return out
end

local function name_of(token)
  if #token > 2 and token:sub(1, 1) == '<' and token:sub(-1) == '>' then
    return token:sub(2, -2):lower()
  end
end

-- Keys as the user sees them: { 'V', '<Space>', '<CR>' } -> 'V [Enter]'.
function M.typed(tokens)
  local shown = {}
  for _, token in ipairs(tokens) do
    local name = name_of(token)
    local piece
    if not name then
      piece = token
    elseif LITERAL[name] then
      piece = LITERAL[name]
    elseif name == 'space' then
      piece = ' '
    elseif NAMED[name] then
      piece = '[' .. NAMED[name] .. ']'
    else
      local letter = name:match('^c%-([a-z])$')
      piece = letter and ('[Ctrl-' .. letter .. ']') or ('[' .. token:sub(2, -2) .. ']')
    end
    shown[#shown + 1] = piece
  end
  return table.concat(shown)
end

return M
