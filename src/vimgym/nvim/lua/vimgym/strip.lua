-- The three-line strip above the work pane. `render` is a pure function of its view, so it can be
-- tested without a window.
local format = require('vimgym.format')

local M = {}

local BAR_CELLS = 24

local SYMBOL = { clean = '✓', long = '~', ['with solution'] = '◐', dropped = '✗' }

local function progress(index, total)
  local finished = index - 1
  local share = total > 0 and finished / total or 0
  local filled = math.floor(BAR_CELLS * share)
  local bar = string.rep('█', filled) .. string.rep('░', BAR_CELLS - filled)
  return string.format(' %d/%d  %s  %d%%', index, total, bar, math.floor(100 * share))
end

local function counts(c)
  return string.format('✓ %d clean   ~ %d long   ◐ %d with solution   ✗ %d dropped',
    c.clean, c.long, c.with_solution, c.dropped)
end

local function last_result(last)
  if last == nil then
    return ' LAST  —'
  end
  local n = #last.keys
  return string.format(' LAST  %s %s · %d %s · %.1fs    you: %s', SYMBOL[last.outcome] or '',
    last.outcome, n, n == 1 and 'key' or 'keys', last.seconds, format.typed(last.keys))
end

-- view = { index, total, counts = { clean, long, with_solution, dropped },
--          last = { outcome, keys, seconds } | nil, label, goal }
function M.render(view)
  return {
    progress(view.index, view.total) .. '    ' .. counts(view.counts),
    last_result(view.last),
    string.format(' GOAL  %s   [%s]     F1 solution · F2 drop · :q quit', view.goal, view.label),
  }
end

return M
