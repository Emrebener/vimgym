package.path = arg[1] .. '/lua/?.lua;' .. package.path

local strip = require('vimgym.strip')
local lines = strip.render({
  index = 3, total = 8, counts = { clean = 2, long = 0, with_solution = 0, dropped = 0 },
  last = { outcome = 'clean', keys = { 'V', 'j', ':', 's', '<CR>' }, seconds = 4.21 },
  label = 'core', goal = 'Put "age=" in front of every number.',
})
assert(#lines == 3)
assert(lines[1]:find('3/8', 1, true) and lines[1]:find('25%', 1, true))
assert(lines[1]:find('✓ 2 clean', 1, true) and lines[1]:find('~ 0 long', 1, true))
assert(lines[1]:find('◐ 0 with solution', 1, true) and lines[1]:find('✗ 0 dropped', 1, true))
assert(lines[2]:find('LAST', 1, true) and lines[2]:find('clean · 5 keys · 4.2s', 1, true))
assert(lines[2]:find('you: Vj:s[Enter]', 1, true))
assert(lines[3]:find('GOAL', 1, true) and lines[3]:find('[core]', 1, true))
-- the keys are on the progress line, so the goal has its line to itself
assert(lines[1]:find('F1 solution', 1, true) and lines[1]:find('F2 drop', 1, true) and lines[1]:find(':q quit', 1, true))
assert(lines[3] == ' GOAL  Put "age=" in front of every number.   [core]')
local first = strip.render({ index = 1, total = 1, counts = { clean = 0, long = 0, with_solution = 0, dropped = 0 }, label = 'lazyvim', goal = 'g' })
assert(first[1]:find('0%', 1, true) and first[2]:find('LAST', 1, true))
-- outcomes arrive as data words; the strip shows them as words
local helped = strip.render({ index = 2, total = 2, counts = { clean = 0, long = 0, with_solution = 1, dropped = 0 },
  last = { outcome = 'with_solution', keys = { 'y', 'y', 'p' }, seconds = 1 }, label = 'core', goal = 'g' })
assert(helped[1]:find('◐ 1 with solution', 1, true))
assert(helped[2]:find('◐ with solution · 3 keys', 1, true) and not helped[2]:find('with_solution', 1, true))
local sol = strip.solution({ solution_line = 'V   j   Enter', steps = {
  { keys = 'V', does = 'select the whole current line' },
  { keys = 'j', does = 'stretch the selection one line down' },
  { keys = 'Enter', does = 'run it' } } })
assert(sol[1]:find('SOLUTION', 1, true) and sol[1]:find('V   j   Enter', 1, true))
assert(sol[2] == '')
assert(sol[3]:find('V', 1, true) and sol[3]:find('select the whole current line', 1, true))
assert(#sol == 5)
-- the keys line up in a column, as in the spec's "Showing solutions"
assert(sol[3]:find('select', 1, true) == sol[5]:find('run it', 1, true))
-- a dropped exercise says how to undo the drop
local dropped = strip.render({ index = 2, total = 2, counts = { clean = 0, long = 0, with_solution = 0, dropped = 1 },
  last = { id = 'prepend-list', outcome = 'dropped', keys = {}, seconds = 0 }, label = 'core', goal = 'g' })
assert(dropped[2]:find('dropped prepend-list · undo: vimgym restore prepend-list', 1, true))
-- a note (the which-key hook failed) gets a line of its own under the goal
local noted = strip.render({ index = 1, total = 1, counts = { clean = 0, long = 0, with_solution = 0, dropped = 0 },
  label = 'core', goal = 'g', note = 'key counts may be too high' })
assert(#noted == 4 and noted[4] == ' NOTE  key counts may be too high')
