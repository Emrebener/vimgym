-- Keep vimgym from touching the user's real editor state (see "Protecting the real editor" in the
-- design). Used by practice sessions and by `vimgym check`. Call apply() after LazyVim's VeryLazy,
-- which would otherwise restore `clipboard`.
local M = {}

function M.apply()
  vim.o.clipboard = '' -- yanks and deletes stay out of the system clipboard
  -- persistence.nvim saves a session for the working directory on exit; it is not there under
  -- `--clean`, hence the pcall. Under lazy.nvim the require loads it first if it is not loaded.
  pcall(function() require('persistence').stop() end)
end

-- What is not protected, or nil when everything is.
function M.problem()
  if vim.o.clipboard ~= '' then
    return "clipboard is '" .. vim.o.clipboard .. "', not empty"
  end
  local found, persistence = pcall(require, 'persistence')
  if found and type(persistence) == 'table' then
    local active = persistence._active
    if type(persistence.active) == 'function' then
      active = persistence.active()
    end
    if active ~= false then
      return 'persistence.nvim is still active'
    end
  end
  -- Its save-on-exit autocmd lives in this group; stop() deletes the group.
  local ok, autocmds = pcall(vim.api.nvim_get_autocmds, { group = 'persistence' })
  if ok and #autocmds > 0 then
    return 'persistence.nvim still saves a session on exit'
  end
  return nil
end

return M
