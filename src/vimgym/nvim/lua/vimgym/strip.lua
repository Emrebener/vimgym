-- The three-line strip above the work pane (lines wrap there, so long ones stay readable).
-- `render` is a pure function of its view, so it can be tested without a window.
local format = require('vimgym.format')

local M = {}

local BAR_CELLS = 24
local KEYS = 'F1 solution · F2 drop · :q quit' -- on the progress line: the goal has its own

-- Outcomes arrive as data words (`with_solution`); the strip shows them as words.
local SYMBOL = { clean = '✓', long = '~', with_solution = '◐', dropped = '✗' }
local WORD = { clean = 'clean', long = 'long', with_solution = 'with solution', dropped = 'dropped' }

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
  if last.outcome == 'dropped' then
    return string.format(' LAST  %s dropped %s · undo: vimgym restore %s', SYMBOL.dropped, last.id, last.id)
  end
  local n = #last.keys
  return string.format(' LAST  %s %s · %d %s · %.1fs    you: %s', SYMBOL[last.outcome] or '',
    WORD[last.outcome] or last.outcome, n, n == 1 and 'key' or 'keys', last.seconds, format.typed(last.keys))
end

-- view = { index, total, counts = { clean, long, with_solution, dropped },
--          last = { id, outcome, keys, seconds } | nil, label, goal, note = text | nil }
function M.render(view)
  local lines = {
    progress(view.index, view.total) .. '    ' .. counts(view.counts) .. '    ' .. KEYS,
    last_result(view.last),
    string.format(' GOAL  %s   [%s]', view.goal, view.label),
  }
  if view.note then
    lines[#lines + 1] = ' NOTE  ' .. view.note
  end
  return lines
end

-- The taught solution, shown under the strip after F1: the keys on one line, then one step per
-- line with the keys in a column and the explanation after them.
-- exercise = { solution_line, steps = { { keys, does } } }, keys already in words.
function M.solution(exercise)
  local width = 0
  for _, step in ipairs(exercise.steps) do
    width = math.max(width, vim.api.nvim_strwidth(step.keys))
  end
  local lines = { ' SOLUTION   ' .. exercise.solution_line, '' }
  for _, step in ipairs(exercise.steps) do
    local pad = string.rep(' ', width - vim.api.nvim_strwidth(step.keys) + 4)
    lines[#lines + 1] = '   ' .. step.keys .. pad .. step.does
  end
  return lines
end

return M
