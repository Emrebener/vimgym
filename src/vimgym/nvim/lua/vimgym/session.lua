-- A practice session inside Neovim: runs the exercises in the spec (path in env VIMGYM_SPEC)
-- back to back, appends each outcome to the journal the moment it happens, then quits.
local format = require('vimgym.format')

local M = {}

local STRIP_HEIGHT = 3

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
  started_at = nil, -- vim.uv.hrtime() of the first counted key
  active = false, -- an exercise is shown and not yet finished
  last = nil, -- { outcome, keys, seconds } of the previous exercise
  quitting = false,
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
local function append_journal(entry)
  local path = S.spec.journal
  local line = vim.json.encode(entry) .. '\n'
  local stat = vim.uv.fs_stat(path)
  if stat and stat.size > 0 then
    local fd = assert(vim.uv.fs_open(path, 'r', 420))
    local last = vim.uv.fs_read(fd, 1, stat.size - 1)
    vim.uv.fs_close(fd)
    if last ~= '\n' then
      line = '\n' .. line
    end
  end
  vim.fn.mkdir(vim.fs.dirname(path), 'p')
  local fd = assert(vim.uv.fs_open(path, 'a', 420))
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

local function valid_win(win)
  return win ~= nil and vim.api.nvim_win_is_valid(win)
end

local function wipe(buf)
  if buf ~= nil and vim.api.nvim_buf_is_valid(buf) then
    vim.api.nvim_buf_delete(buf, { force = true })
  end
end

local function fix_strip_height()
  if valid_win(S.strip_win) then
    vim.api.nvim_win_set_height(S.strip_win, STRIP_HEIGHT)
  end
end

local function strip_lines()
  local ex = S.current
  local last = ''
  if S.last then
    last = string.format(' LAST  %s · %d keys · %.1fs    you: %s', S.last.outcome, #S.last.keys,
      S.last.seconds, format.typed(S.last.keys))
  end
  return {
    string.format(' %d/%d  %s', S.index, #S.spec.exercises, ex.id),
    last,
    string.format(' GOAL  %s   [%s]     :q quit', ex.goal, ex.label),
  }
end

local function render_strip()
  vim.bo[S.strip_buf].modifiable = true
  vim.api.nvim_buf_set_lines(S.strip_buf, 0, -1, false, strip_lines())
  vim.bo[S.strip_buf].modifiable = false
end

local function open_strip()
  S.strip_buf = vim.api.nvim_create_buf(false, true)
  S.strip_win = vim.api.nvim_open_win(S.strip_buf, false,
    { split = 'above', win = -1, height = STRIP_HEIGHT })
  local wo = vim.wo[S.strip_win]
  wo.winfixheight = true
  wo.wrap = false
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
  local buf = vim.api.nvim_create_buf(false, true)
  vim.api.nvim_buf_set_lines(buf, 0, -1, false, ex.target)
  if ex.filetype then
    vim.bo[buf].filetype = ex.filetype
  end
  vim.bo[buf].modifiable = false
  vim.bo[buf].readonly = true
  if valid_win(S.target_win) then
    vim.api.nvim_win_set_buf(S.target_win, buf)
  else
    S.target_win = vim.api.nvim_open_win(buf, false, { split = 'right', win = S.work_win })
  end
  vim.wo[S.target_win].winbar = 'TARGET  (read-only)' -- window options follow the buffer
  S.target_buf = buf
  wipe(old)
end

local load

local function finish()
  if not S.active then
    return
  end
  S.active = false
  local ex = S.current
  local seconds = S.started_at and (vim.uv.hrtime() - S.started_at) / 1e9 or 0
  local entry = {
    session = S.spec.session,
    id = ex.id,
    outcome = #S.keys <= ex.clean_limit and 'clean' or 'long',
    keys = S.keys,
    seconds = math.floor(seconds * 100 + 0.5) / 100,
    at = os.date('%Y-%m-%dT%H:%M:%S'),
  }
  append_journal(entry)
  S.last = entry
  vim.defer_fn(function()
    if S.quitting then
      return
    end
    if S.index < #S.spec.exercises then
      load(S.index + 1)
    else
      quit()
    end
  end, S.spec.pause_ms)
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

load = function(index)
  local ex = S.spec.exercises[index]
  S.index, S.current = index, ex
  S.keys, S.started_at = {}, nil

  local buf = vim.api.nvim_create_buf(false, true)
  vim.api.nvim_buf_set_lines(buf, 0, -1, false, ex.start)
  if ex.filetype then
    vim.bo[buf].filetype = ex.filetype
  end
  -- The first time, the work pane still shows the placeholder file from the command line.
  local old = vim.api.nvim_win_get_buf(S.work_win)
  vim.api.nvim_win_set_buf(S.work_win, buf)
  vim.wo[S.work_win].winbar = 'YOUR TEXT' -- window options follow the buffer; set it again
  wipe(old)
  S.work_buf = buf

  local line, column = ex.cursor[1], ex.cursor[2]
  local byte = math.max(0, vim.fn.byteidx(ex.start[line], column - 1))
  vim.api.nvim_win_set_cursor(S.work_win, { line, byte })

  show_target(ex)
  render_strip()
  fix_strip_height()
  vim.api.nvim_set_current_win(S.work_win)

  vim.api.nvim_create_autocmd({ 'TextChanged', 'TextChangedI', 'TextChangedP' },
    { buffer = buf, callback = check_goal })
  S.active = true
end

-- The second argument of on_key is the key as typed, before mappings.
-- Never return '' here: that would swallow the key.
local function on_key(_, typed)
  if not S.active or typed == nil or typed == '' then
    return
  end
  if S.started_at == nil then
    S.started_at = vim.uv.hrtime()
  end
  vim.list_extend(S.keys, format.tokens(typed))
end

local function setup()
  S.spec = read_spec()
  S.work_win = vim.api.nvim_get_current_win()
  open_strip()

  local group = vim.api.nvim_create_augroup('vimgym_session', { clear = true })
  vim.api.nvim_create_autocmd({ 'WinNew', 'WinClosed', 'WinResized', 'VimResized' },
    { group = group, callback = function() vim.schedule(fix_strip_height) end })
  vim.api.nvim_create_autocmd('QuitPre',
    { group = group, callback = function() vim.schedule(quit) end })
  vim.on_key(on_key, vim.api.nvim_create_namespace('vimgym_keys'))

  if #S.spec.exercises == 0 then
    quit()
  else
    load(1)
  end
end

function M.start()
  if vim.v.vim_did_enter == 1 then
    vim.schedule(setup)
  else
    vim.api.nvim_create_autocmd('VimEnter', { once = true, callback = function() vim.schedule(setup) end })
  end
end

return M
