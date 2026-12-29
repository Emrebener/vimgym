-- `vimgym check`, the Neovim half: in headless Neovim under the user's config, replays each
-- exercise's taught solution and alternative and records where each one ended up.
--
-- The request (JSON, path in env VIMGYM_REPLAY_REQUEST) holds `settle_ms`, `format_options` and
-- `exercises` ({ id, start, cursor, filetype, solution, also }, keys in Neovim key notation, `also`
-- may be null). The result (path in env VIMGYM_REPLAY_RESULT) holds `lazyvim`, `loaded`, `results`
-- keyed by id, and `refused` or `error` when the replay stopped early.
local isolate = require('vimgym.isolate')
local protect = require('vimgym.protect')

local M = {}

local R = {
  request = nil,
  lazyvim = nil,
  loaded = nil,
  results = vim.empty_dict(),
  done = false,
}

local function read_request()
  local path = vim.env.VIMGYM_REPLAY_REQUEST
  local file = assert(io.open(path or '', 'r'), 'vimgym: cannot read VIMGYM_REPLAY_REQUEST ' .. tostring(path))
  local text = file:read('*a')
  file:close()
  return vim.json.decode(text, { luanil = { object = true, array = true } })
end

local function wipe(buf)
  if buf ~= nil and vim.api.nvim_buf_is_valid(buf) then
    vim.api.nvim_buf_delete(buf, { force = true })
  end
end

-- Write the result and quit. No named normal buffer is left, so persistence.nvim, were it still
-- running, would find nothing to save a session for.
local function finish(extra)
  if R.done then
    return
  end
  R.done = true
  local result = { lazyvim = R.lazyvim, loaded = R.loaded or vim.empty_dict(), results = R.results }
  for key, value in pairs(extra or {}) do
    result[key] = value
  end
  vim.fn.writefile({ vim.json.encode(result) }, vim.env.VIMGYM_REPLAY_RESULT)
  for _, buf in ipairs(vim.api.nvim_list_bufs()) do
    if vim.bo[buf].buftype == '' and vim.api.nvim_buf_get_name(buf) ~= '' then
      pcall(wipe, buf)
    end
  end
  vim.cmd('qall!')
end

-- Run `fn` so that a Lua error ends the replay with that error in the result, instead of leaving
-- Neovim running until Python's timeout.
local function guarded(fn)
  return function(...)
    local ok, err = xpcall(fn, debug.traceback, ...)
    if not ok then
      finish({ error = tostring(err) })
    end
  end
end

local function has_normal_mapping(lhs)
  return next(vim.fn.maparg(lhs, 'n', false, true)) ~= nil
end

-- Whether this is a LazyVim config. LazyVim keeps lazyvim.json in the config folder, so one that
-- failed to load is still recognised, and `check` can refuse to trust a replay without it.
local function is_lazyvim()
  if vim.tbl_contains(vim.v.argv, '--clean') then
    return false
  end
  return package.loaded['lazyvim.util'] ~= nil
    or vim.fn.filereadable(vim.fn.stdpath('config') .. '/lazyvim.json') == 1
end

-- What `check` needs loaded, under LazyVim, before it trusts a result (check.REQUIRED_LOADED).
local function loaded()
  return {
    lazy = package.loaded['lazy'] ~= nil,
    flash = package.loaded['flash'] ~= nil,
    ['mini.ai'] = package.loaded['mini.ai'] ~= nil,
    ['f mapped'] = has_normal_mapping('f'),
    ['n mapped'] = has_normal_mapping('n'),
  }
end

-- A fresh scratch buffer with the start text in the only window, the previous one wiped.
-- Filled with undo off, so `u` cannot take the text away (as in a session).
local function show_start(ex)
  local buf = vim.api.nvim_create_buf(false, true)
  vim.bo[buf].undolevels = -1
  vim.api.nvim_buf_set_lines(buf, 0, -1, false, ex.start)
  vim.bo[buf].undolevels = -123456 -- back to the global value
  if ex.filetype then
    vim.bo[buf].filetype = ex.filetype
  end
  local old = vim.api.nvim_get_current_buf()
  vim.api.nvim_win_set_buf(0, buf)
  wipe(old)
  return buf
end

-- Replay `keys` on exercise `ex` from its start; `done(result, options)` gets where it ended up
-- and the formatting options the buffer had.
local function replay(ex, keys, done)
  local settle = R.request.settle_ms
  local buf = show_start(ex)
  isolate.reset()
  vim.fn.setcursorcharpos(ex.cursor[1], ex.cursor[2])
  local options = {}
  for _, name in ipairs(R.request.format_options) do
    options[name] = vim.api.nvim_get_option_value(name, {})
  end
  vim.api.nvim_input(keys)
  vim.defer_fn(guarded(function()
    vim.api.nvim_input('<Esc>')
    vim.defer_fn(guarded(function()
      local cursor = vim.NIL -- the keys took the window to another buffer
      if vim.api.nvim_get_current_buf() == buf then
        cursor = { vim.fn.line('.'), vim.fn.charcol('.') }
      end
      done({ lines = vim.api.nvim_buf_get_lines(buf, 0, -1, false), cursor = cursor }, options)
    end), settle)
  end), settle)
end

-- Every replay to run, in order: each exercise's solution, then its alternative.
local function jobs()
  local list = {}
  for _, ex in ipairs(R.request.exercises) do
    list[#list + 1] = { ex = ex, which = 'solution', keys = ex.solution }
    if ex.also then
      list[#list + 1] = { ex = ex, which = 'also', keys = ex.also }
    end
  end
  return list
end

-- Run the jobs one after another. Protection is checked again before each one, and after the
-- last: no key is fed while the clipboard or persistence.nvim could see it.
local function run_jobs(list, index)
  local problem = protect.problem()
  if problem then
    local where = index == 1 and 'before the first key' or 'during the replay'
    return finish({ refused = problem .. ' (' .. where .. ')' })
  end
  local job = list[index]
  if job == nil then
    return finish()
  end
  replay(job.ex, job.keys, function(result, options)
    local entry = R.results[job.ex.id] or { also = vim.NIL }
    entry[job.which] = result
    entry.options = entry.options or options
    R.results[job.ex.id] = entry
    run_jobs(list, index + 1)
  end)
end

-- After VeryLazy: protect, give anything VeryLazy scheduled time to run, check, then replay.
local function begin()
  protect.apply()
  vim.defer_fn(guarded(function()
    R.lazyvim = is_lazyvim()
    R.loaded = loaded()
    run_jobs(jobs(), 1)
  end), R.request.settle_ms)
end

-- Headless Neovim never fires lazy.nvim's VeryLazy (lazy.nvim waits for a UI), and flash, mini.ai
-- and LazyVim's keymaps load on it. So fire it here, as lazy.nvim would.
local function after_enter()
  R.request = read_request()
  if package.loaded['lazy'] and not vim.g.did_very_lazy then
    vim.g.did_very_lazy = true
    vim.api.nvim_exec_autocmds('User', { pattern = 'VeryLazy', modeline = false })
  end
  vim.schedule(guarded(begin))
end

function M.run()
  protect.skip_news()
  if vim.v.vim_did_enter == 1 then
    guarded(after_enter)()
  else
    vim.api.nvim_create_autocmd('VimEnter', { once = true, callback = guarded(after_enter) })
  end
end

return M
