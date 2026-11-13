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
assert(lines[3]:find('F1 solution', 1, true) and lines[3]:find('F2 drop', 1, true) and lines[3]:find(':q quit', 1, true))
local first = strip.render({ index = 1, total = 1, counts = { clean = 0, long = 0, with_solution = 0, dropped = 0 }, label = 'lazyvim', goal = 'g' })
assert(first[1]:find('0%', 1, true) and first[2]:find('LAST', 1, true))
-- outcomes arrive as data words; the strip shows them as words
local helped = strip.render({ index = 2, total = 2, counts = { clean = 0, long = 0, with_solution = 1, dropped = 0 },
  last = { outcome = 'with_solution', keys = { 'y', 'y', 'p' }, seconds = 1 }, label = 'core', goal = 'g' })
assert(helped[1]:find('◐ 1 with solution', 1, true))
assert(helped[2]:find('◐ with solution · 3 keys', 1, true) and not helped[2]:find('with_solution', 1, true))
