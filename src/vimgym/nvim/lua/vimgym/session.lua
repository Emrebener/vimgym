-- A practice session inside Neovim: runs the exercises in the spec (path in env VIMGYM_SPEC)
-- back to back, appends each outcome to the journal the moment it happens, then quits.
local format = require('vimgym.format')
local isolate = require('vimgym.isolate')
local protection = require('vimgym.protect')
local strip = require('vimgym.strip')

local M = {}

local STRIP_LINES = 3 -- strip.render's lines; the solution goes under them after F1
local WHICH_KEY_WARNING = 'key counts may be too high: the which-key hook could not be installed'
local FAILED_STATUS = 3 -- paths.FAILED_STATUS
local TOOL_KEYS = { ['<F1>'] = true, ['<F2>'] = true } -- bound to vimgym itself, never counted
local target_ns = vim.api.nvim_create_namespace('vimgym_target')

local S = {
  spec = nil,
  index = 0,
  current = nil, -- the exercise being shown
  strip_buf = nil,
  strip_win = nil,
  work_win = nil,
  work_buf = nil,
  target_win = nil,
  target_buf = nil,
  keys = {}, -- counted keys of the current exercise, as format.tokens gives them
  refed = {}, -- keys which-key has fed back as typed and on_key is still to see; not counted
  on_key_ran = false, -- on_key ran since a plugin last started reading a key (watch_getchar)
  expr_typed = '', -- typed keys of the expression mapping that is running (watch_expr_mappings)
  started_at = nil, -- vim.uv.hrtime() of the first counted key
  active = false, -- an exercise is shown and not yet finished
  helped = false, -- F1 was pressed during the current exercise
  strip_lines = STRIP_LINES, -- strip text lines shown; more while a solution is shown
  base_lines = STRIP_LINES, -- strip.render's lines (one more with a note)
  which_key_hooked = false,
  which_key_warning = nil, -- shown in the strip and the summary when the hook failed
  last = nil, -- the journal entry of the previous exercise
  counts = { clean = 0, long = 0, with_solution = 0, dropped = 0 }, -- keyed by outcome
  land_on = nil, -- move exercises: { line, byte column } of the target's first character
  quitting = false,
  set_up = false, -- setup() has started; the watchdog in M.start() checks it
}

local function read_spec()
  local path = vim.env.VIMGYM_SPEC
  local file = assert(io.open(path or '', 'r'), 'vimgym: cannot read VIMGYM_SPEC ' .. tostring(path))
  local text = file:read('*a')
  file:close()
  return vim.json.decode(text, { luanil = { object = true, array = true } })
end

-- Append one line to the journal in a single write. If an earlier write was cut off (the file
-- does not end with a newline), the line starts with one so it is not glued to the broken line.
-- One open file serves the check and the write: another `vimgym` command may move the journal
-- aside to ingest it at any moment (state.py, Store.ingest), and the next append starts a new one.
local function append_journal(entry)
  local path = S.spec.journal
  local line = vim.json.encode(entry) .. '\n'
  vim.fn.mkdir(vim.fs.dirname(path), 'p')
  local fd = assert(vim.uv.fs_open(path, 'a+', 420))
  local stat = assert(vim.uv.fs_fstat(fd))
  if stat.size > 0 and vim.uv.fs_read(fd, 1, stat.size - 1) ~= '\n' then
    line = '\n' .. line
  end
  assert(vim.uv.fs_write(fd, line))
  vim.uv.fs_fsync(fd)
  vim.uv.fs_close(fd)
end

-- The one way out. A second quit while one is in progress would leave Neovim stuck at
-- "Press ENTER", so it runs once.
local function quit()
  if S.quitting then
    return
  end
  S.quitting = true
  S.active = false
  vim.cmd('qall!')
end

-- Refuse to run: say why in $VIMGYM_FAILURE (session.py reports it), make sure the session saver
-- is stopped, wipe every buffer so it would find nothing to save anyway, and exit non-zero.
local function fail(reason)
  if S.quitting then
    return
  end
  S.quitting = true
  S.active = false
  pcall(vim.fn.writefile, vim.split(reason, '\n'), vim.env.VIMGYM_FAILURE or '')
  pcall(protection.apply)
  vim.cmd('silent! %bwipeout!')
  vim.cmd('cquit ' .. FAILED_STATUS)
end

local function valid_win(win)
  return win ~= nil and vim.api.nvim_win_is_valid(win)
end

local function wipe(buf)
  if buf ~= nil and vim.api.nvim_buf_is_valid(buf) then
    vim.api.nvim_buf_delete(buf, { force = true })
  end
end

-- A new buffer holding `lines`. Filled with undo off, so `u` cannot take the text away.
local function new_buffer(lines, filetype)
  local buf = vim.api.nvim_create_buf(false, true)
  vim.bo[buf].undolevels = -1
  vim.api.nvim_buf_set_lines(buf, 0, -1, false, lines)
  vim.bo[buf].undolevels = -123456 -- back to the global value
  if filetype then
    vim.bo[buf].filetype = filetype
  end
  return buf
end

-- Byte column (0-based, for the API) of a 1-based character column; one past the end allowed.
local function byte_column(text, column)
  return vim.str_byteindex(text, 'utf-32', column - 1)
end

-- The strip wraps, so its height is the screen lines its shown text takes at the current width.
local function fix_strip_height()
  if valid_win(S.strip_win) then
    local height = vim.api.nvim_win_text_height(S.strip_win,
      { start_row = 0, end_row = S.strip_lines - 1 }).all
    vim.api.nvim_win_set_height(S.strip_win, height)
  end
end

-- The strip lines, and the solution under them after F1.
local function render_strip()
  local lines = strip.render({
    index = S.index,
    total = #S.spec.exercises,
    counts = S.counts,
    last = S.last,
    label = S.current.label,
    goal = S.current.goal,
    note = S.which_key_warning,
  })
  S.base_lines = #lines
  if S.helped then
    vim.list_extend(lines, strip.solution(S.current))
  end
  S.strip_lines = #lines
  vim.bo[S.strip_buf].modifiable = true
  vim.api.nvim_buf_set_lines(S.strip_buf, 0, -1, false, lines)
  vim.bo[S.strip_buf].modifiable = false
end

-- The strip and the target pane are not focusable, so flash labels nothing in them and `<C-w>w`
-- skips them; a WinEnter autocmd (setup) sends the cursor back if `<C-w>k` gets in anyway.
local function open_strip()
  S.strip_buf = vim.api.nvim_create_buf(false, true)
  S.strip_win = vim.api.nvim_open_win(S.strip_buf, false,
    { split = 'above', win = -1, height = STRIP_LINES, focusable = false })
  local wo = vim.wo[S.strip_win]
  wo.winfixheight = true
  wo.wrap = true -- a long goal or solution step is wrapped, not cut off
  wo.linebreak = true
  wo.breakindent = true
  wo.number = false
  wo.relativenumber = false
  wo.signcolumn = 'no'
  wo.cursorline = false
end

-- The read-only target pane, right of the work pane; edit exercises only.
local function show_target(ex)
  local old = S.target_buf
  if ex.kind ~= 'edit' then
    if valid_win(S.target_win) then
      vim.api.nvim_win_close(S.target_win, true)
    end
    S.target_win, S.target_buf = nil, nil
    wipe(old)
    return
  end
  local buf = new_buffer(ex.target, ex.filetype)
  vim.bo[buf].modifiable = false
  vim.bo[buf].readonly = true
  if valid_win(S.target_win) then
    vim.api.nvim_win_set_buf(S.target_win, buf)
  else
    S.target_win = vim.api.nvim_open_win(buf, false,
      { split = 'right', win = S.work_win, focusable = false })
  end
  -- Window options follow the buffer, so set them again. Wrapped, so a target line wider than
  -- the pane is seen whole (it cannot be scrolled: the pane is not focusable). Not the work pane:
  -- LazyVim maps j and k to gj and gk, so wrapping there would change what motions do.
  local wo = vim.wo[S.target_win]
  wo.winbar = 'TARGET  (read-only)'
  wo.wrap = true
  wo.linebreak = true
  S.target_buf = buf
  wipe(old)
end

local load

-- Leave insert, visual or operator-pending mode, then run `plug` in normal mode. The escape is
-- fed without remapping, so no mapping in the user's config can change it; only the `<Plug>`
-- key needs remapping. Both go in front of any typeahead ('i', so the second is fed first).
-- Fed keys are not typed, so the key counter never sees them.
local function in_normal_mode(plug)
  vim.api.nvim_feedkeys(vim.keycode(plug), 'mi', false)
  vim.api.nvim_feedkeys(vim.keycode('<C-\\><C-n>'), 'ni', false)
end

-- F1 and F2 in the work buffer, in normal, insert and visual mode. They leave insert or visual
-- mode first and then run in normal mode, so the start cursor is not shifted left by leaving
-- insert mode afterwards. In the pause after an exercise they do nothing.
local function bind_tool_keys(buf)
  for key, plug in pairs({ ['<F1>'] = '<Plug>(vimgym-solution)', ['<F2>'] = '<Plug>(vimgym-drop)' }) do
    vim.keymap.set({ 'n', 'i', 'v' }, key, function()
      if S.active then
        in_normal_mode(plug)
      end
    end, { buffer = buf })
  end
end

-- End the current exercise with `outcome`: journal it, count it, and take the strip back to its
-- three lines (hiding the solution).
local function record(outcome, keys, seconds)
  S.active = false
  local entry = {
    session = S.spec.session,
    id = S.current.id,
    outcome = outcome,
    keys = keys,
    seconds = math.floor(seconds * 100 + 0.5) / 100,
    at = os.date('%Y-%m-%dT%H:%M:%S'),
  }
  append_journal(entry)
  S.counts[outcome] = S.counts[outcome] + 1
  S.last = entry
  S.strip_lines = S.base_lines
  fix_strip_height()
end

-- The next exercise, or the end of the session after the last one.
local function advance()
  if S.quitting then
    return
  end
  if S.index < #S.spec.exercises then
    load(S.index + 1)
  else
    quit()
  end
end

local function finish()
  if not S.active then
    return
  end
  local ex = S.current
  local outcome = S.helped and 'with_solution' or (#S.keys <= ex.clean_limit and 'clean' or 'long')
  local seconds = S.started_at and (vim.uv.hrtime() - S.started_at) / 1e9 or 0
  record(outcome, S.keys, seconds)
  vim.defer_fn(function()
    -- Leaving insert mode moves the cursor one left, so leave any other mode before the next
    -- exercise sets its start cursor (the same detour F1 and F2 take).
    if vim.api.nvim_get_mode().mode == 'n' then
      advance()
    else
      in_normal_mode('<Plug>(vimgym-next)')
    end
  end, S.spec.pause_ms)
end

-- F1: the exercise again from its start, with the solution shown; it ends "with solution".
local function show_solution()
  if S.active then
    load(S.index, true)
  end
end

-- F2: out of rotation for good (undone with `vimgym restore`), and on to the next one at once.
local function drop()
  if S.active then
    record('dropped', {}, 0)
    advance()
  end
end

local function check_goal()
  local ex = S.current
  if not S.active or ex.kind ~= 'edit' then
    return
  end
  if vim.deep_equal(vim.api.nvim_buf_get_lines(S.work_buf, 0, -1, false), ex.target) then
    finish()
  end
end

local function check_move()
  if not S.active or S.current.kind ~= 'move' then
    return
  end
  local cursor = vim.api.nvim_win_get_cursor(S.work_win)
  if cursor[1] == S.land_on[1] and cursor[2] == S.land_on[2] then
    finish()
  end
end

-- Mark the span to land on and lock the text, so a stray `x` cannot shift it away. An empty line
-- has no characters to colour, so there the mark is one highlighted blank drawn over the line.
local function mark_land_on(buf, ex)
  local line, column, length = ex.land_on[1], ex.land_on[2], ex.land_on[3]
  local text = ex.start[line]
  local first = byte_column(text, column)
  local last = byte_column(text, column + length)
  if last > first then
    vim.api.nvim_buf_set_extmark(buf, target_ns, line - 1, first,
      { end_col = last, hl_group = 'VimgymTarget' })
  else
    vim.api.nvim_buf_set_extmark(buf, target_ns, line - 1, first,
      { virt_text = { { ' ', 'VimgymTarget' } }, virt_text_pos = 'overlay' })
  end
  vim.bo[buf].modifiable = false
  S.land_on = { line, first }
end

-- Show exercise `index` from its start state, in a fresh buffer, with a fresh key count and
-- timer. `helped`: started again with F1, so the solution is shown.
load = function(index, helped)
  local ex = S.spec.exercises[index]
  S.index, S.current, S.helped = index, ex, helped == true
  S.keys, S.refed, S.started_at, S.land_on = {}, {}, nil, nil

  local buf = new_buffer(ex.start, ex.filetype)
  -- The first time, the work pane still shows the placeholder file from the command line. Wiping
  -- it leaves no named normal buffer, so persistence.nvim finds nothing to save a session for.
  local old = vim.api.nvim_win_get_buf(S.work_win)
  vim.api.nvim_win_set_buf(S.work_win, buf)
  vim.wo[S.work_win].winbar = 'YOUR TEXT' -- window options follow the buffer; set it again
  wipe(old)
  S.work_buf = buf
  vim.api.nvim_set_current_win(S.work_win)
  isolate.reset()
  bind_tool_keys(buf)

  local line, column = ex.cursor[1], ex.cursor[2]
  vim.api.nvim_win_set_cursor(S.work_win, { line, byte_column(ex.start[line], column) })

  show_target(ex)
  render_strip()
  fix_strip_height()

  if ex.kind == 'move' then
    mark_land_on(buf, ex)
    vim.api.nvim_create_autocmd('CursorMoved', { buffer = buf, callback = check_move })
  else
    vim.api.nvim_create_autocmd({ 'TextChanged', 'TextChangedI', 'TextChangedP' },
      { buffer = buf, callback = check_goal })
  end
  S.active = true
end

-- Whether a typed key counts: not vimgym's own keys, and not an `<Esc>` pressed in normal mode
-- before any counted key (the habitual Esc after an exercise that ended in insert mode).
local function is_counted(token, mode)
  if TOOL_KEYS[token] then
    return false
  end
  return not (token == '<Esc>' and #S.keys == 0 and mode == 'n')
end

-- The second argument of on_key is the key as typed, before mappings; it is empty for keys fed
-- by code. Keys during the pause after a finished exercise are not counted.
-- Never return '' here: that would swallow the key.
local function on_key(key, typed)
  S.on_key_ran = true
  if key ~= nil then -- Neovim's own call, not watch_getchar's: any expression mapping is done
    S.expr_typed = ''
  end
  if not S.active or typed == nil or typed == '' then
    return
  end
  local mode = vim.api.nvim_get_mode().mode
  for _, token in ipairs(format.tokens(typed)) do
    if S.refed[1] == token then
      table.remove(S.refed, 1) -- which-key's copy of a key already counted when it was typed
    elseif is_counted(token, mode) then
      S.refed = {} -- a copy that never came must not swallow a later key
      S.started_at = S.started_at or vim.uv.hrtime() -- the timer starts at the first counted key
      S.keys[#S.keys + 1] = token
    end
  end
end

-- Plugins read some keys themselves with getchar() or getcharstr(): flash's `f`, mini.ai's text
-- objects, which-key. Since Neovim 0.13 on_key does not see those keys, so wrap both functions and
-- hand it what it missed. Left out: a key that is only looked at (`getchar(1)`), which is still to
-- come, and keys replayed by a macro, which nobody typed.
local function watch_getchar()
  for _, name in ipairs({ 'getchar', 'getcharstr' }) do
    local read = vim.fn[name]
    vim.fn[name] = function(...)
      S.on_key_ran = false
      local key = read(...)
      if not S.on_key_ran and select(1, ...) ~= 1 then
        pcall(function() -- bookkeeping only: an error here must never cost the plugin its key
          if vim.fn.reg_executing() == '' then
            local typed = type(key) == 'number' and (key == 0 and '' or vim.fn.nr2char(key)) or key
            typed, S.expr_typed = S.expr_typed .. typed, ''
            on_key(nil, typed)
          end
        end)
      end
      return key
    end
  end
end

-- An expression mapping that reads a key itself (mini.ai's `i` and `a`) also hides the keys that
-- were typed for the mapping, since Neovim 0.13. So have each one note them, for watch_getchar to
-- pass on together with the key it reads. If it reads none, on_key gets them as always.
local function watch_expr_mappings()
  for _, mode in ipairs({ 'n', 'x', 'o' }) do
    for _, map in ipairs(vim.api.nvim_get_keymap(mode)) do
      if map.expr == 1 and map.callback then
        pcall(vim.api.nvim_set_keymap, mode, map.lhs, '', {
          expr = true,
          callback = function()
            S.expr_typed = map.lhsraw
            return map.callback()
          end,
          noremap = map.noremap == 1,
          silent = map.silent == 1,
          nowait = map.nowait == 1,
          replace_keycodes = map.replace_keycodes == 1,
          desc = map.desc,
        })
      end
    end
  end
end

-- which-key (under LazyVim) takes over after one of its prefix keys in normal mode (`g`, `z`,
-- `<leader>` ...) and as visual or operator-pending mode starts, unless the next key is already
-- waiting: it reads the following keys itself with getcharstr(), which are counted as typed, then
-- State.execute() feeds them back with `nvim_feedkeys(keys, 'mit')`, the prefix and any count
-- included. The `t` flag makes on_key see them as typed a second time. Wrap execute() to note
-- what it feeds as typed, so on_key can pass over that copy. which-key itself is left working:
-- without it a slow `<leader>` or `gc` would time out, unlike in Emre's own editor.
-- Called at setup and when lazy.nvim loads which-key later. If a which-key update moved
-- State.execute, keys after its prefixes would be counted twice: say so, in the strip and (through
-- the spec's `warnings` file) in the summary. After `:Lazy update`, run the realconfig tests.
local function watch_which_key()
  if S.which_key_hooked or not package.loaded['which-key'] then
    return
  end
  local ok, state = pcall(require, 'which-key.state')
  if not ok or type(state) ~= 'table' or type(state.execute) ~= 'function' then
    if not S.which_key_warning then
      S.which_key_warning = WHICH_KEY_WARNING
      pcall(vim.fn.writefile, { WHICH_KEY_WARNING }, S.spec.warnings or '', 'a')
      if S.current and S.strip_buf then
        render_strip()
        fix_strip_height()
      end
    end
    return
  end
  S.which_key_hooked = true
  local execute = state.execute
  state.execute = function(...)
    local feedkeys = vim.api.nvim_feedkeys
    vim.api.nvim_feedkeys = function(keys, flags, escape_ks)
      pcall(function() -- bookkeeping only: an error here must never stop which-key's own feed
        if S.active and flags:find('t', 1, true) then
          vim.list_extend(S.refed, format.tokens(keys))
        end
      end)
      return feedkeys(keys, flags, escape_ks)
    end
    local results = { pcall(execute, ...) }
    vim.api.nvim_feedkeys = feedkeys
    if not results[1] then
      error(results[2], 0)
    end
    return unpack(results, 2, table.maxn(results))
  end
end

-- Runs after LazyVim's VeryLazy, which would otherwise restore `clipboard`. Returns false, having
-- ended the session, when the editor could not be protected.
local function protect()
  protection.apply()
  local problem = protection.problem()
  if problem then
    fail('the editor could not be protected: ' .. problem)
    return false
  end
  vim.o.showtabline = 0 -- bufferline's tab line; there are no listed buffers to show anyway
  return true
end

-- The strip or the target pane was entered (`<C-w>k`, a mouse click): back to the work pane at
-- once. Not scheduled: keys already typed after `<C-w>k` would run in the strip first.
local function stay_in_work_pane()
  local win = vim.api.nvim_get_current_win()
  if (win == S.strip_win or win == S.target_win) and valid_win(S.work_win) then
    vim.api.nvim_set_current_win(S.work_win)
  end
end

-- The work pane is the window showing the placeholder file from the command line, not whatever
-- window is current: a float opened at start (a plugin's notice) may have taken focus. Any such
-- float is closed, so nothing covers the exercise.
local function find_work_win()
  for _, win in ipairs(vim.api.nvim_list_wins()) do
    if vim.api.nvim_win_get_config(win).relative ~= '' then
      pcall(vim.api.nvim_win_close, win, true)
    end
  end
  local placeholder = vim.fn.fnamemodify(vim.fn.argv(0), ':p')
  for _, win in ipairs(vim.api.nvim_list_wins()) do
    if vim.api.nvim_buf_get_name(vim.api.nvim_win_get_buf(win)) == placeholder then
      return win
    end
  end
  return vim.api.nvim_get_current_win()
end

local function setup()
  S.set_up = true
  if not protect() then
    return
  end
  watch_getchar()
  watch_expr_mappings()
  watch_which_key()
  S.work_win = find_work_win()
  vim.api.nvim_set_current_win(S.work_win)
  open_strip()

  vim.api.nvim_set_hl(0, 'VimgymTarget', { default = true, link = 'IncSearch' })
  local group = vim.api.nvim_create_augroup('vimgym_session', { clear = true })
  vim.api.nvim_create_autocmd('WinEnter', { group = group, callback = stay_in_work_pane })
  vim.api.nvim_create_autocmd({ 'WinNew', 'WinClosed', 'WinResized', 'VimResized' },
    { group = group, callback = function() vim.schedule(fix_strip_height) end })
  vim.api.nvim_create_autocmd('QuitPre',
    { group = group, callback = function() vim.schedule(quit) end })
  vim.api.nvim_create_autocmd('User', { group = group, pattern = 'LazyLoad', callback = function(ev)
    if ev.data == 'which-key.nvim' then
      watch_which_key()
    end
  end })
  vim.on_key(on_key, vim.api.nvim_create_namespace('vimgym_keys'))
  vim.keymap.set('n', '<Plug>(vimgym-solution)', show_solution)
  vim.keymap.set('n', '<Plug>(vimgym-drop)', drop)
  vim.keymap.set('n', '<Plug>(vimgym-next)', advance)

  if #S.spec.exercises == 0 then
    quit()
  else
    load(1)
  end
end

-- An error in setup ends the session the safe way instead of leaving a half-made one.
local function guarded_setup()
  local ok, err = xpcall(setup, debug.traceback)
  if not ok then
    fail('the session could not be set up: ' .. tostring(err))
  end
end

-- Under lazy.nvim, wait until it has fired `User VeryLazy`: LazyVim's keymaps and plugins are
-- in place then, and it has restored `clipboard`, which protect() must clear after that.
local function after_config()
  if package.loaded['lazy'] and not vim.g.did_very_lazy then
    vim.api.nvim_create_autocmd('User', { pattern = 'VeryLazy', once = true,
      callback = function() vim.schedule(guarded_setup) end })
  else
    vim.schedule(guarded_setup)
  end
end

-- Called from Neovim's start command (paths.nvim_start). If setup has not run within the spec's
-- `setup_timeout_ms` (VeryLazy never came), the session ends instead of leaving the user in an
-- unprotected editor.
function M.start()
  protection.skip_news()
  local ok, spec = pcall(read_spec)
  if not ok then
    return fail(tostring(spec))
  end
  S.spec = spec
  vim.defer_fn(function()
    if not S.set_up then
      fail(string.format('vimgym did not start: its setup did not run within %d ms',
        S.spec.setup_timeout_ms))
    end
  end, S.spec.setup_timeout_ms)
  if vim.v.vim_did_enter == 1 then
    after_config()
  else
    vim.api.nvim_create_autocmd('VimEnter', { once = true, callback = after_config })
  end
end

-- For tests/lua/which_key_test.lua: the key counter's which-key bookkeeping.
M._test = { state = S, on_key = on_key, watch_which_key = watch_which_key }

return M
