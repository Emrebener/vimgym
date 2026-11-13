-- Keep vimgym from touching the user's real editor state (see "Protecting the real editor" in the
-- design). Used by practice sessions and by `vimgym check`. Call apply() after LazyVim's VeryLazy,
-- which would otherwise restore `clipboard`.
local M = {}

function M.apply()
  vim.o.clipboard = '' -- yanks and deletes stay out of the system clipboard
  -- persistence.nvim saves a session for the working directory on exit. LazyVim loads it on
  -- BufReadPre, which vimgym's placeholder file (it does not exist) never fires; never load it
  -- here, only stop it if something else did.
  local persistence = package.loaded['persistence']
  if type(persistence) == 'table' then
    pcall(persistence.stop)
  end
end

-- LazyVim's news check runs at VeryLazy: when NEWS.md changed it records that in
-- ~/.config/nvim/lazyvim.json and opens the news in a float. Call this before VeryLazy (from
-- Neovim's start command): vimgym's Neovim must not write the user's config nor use up his
-- "what's new" notice. Under factory-default Neovim there is no LazyVim, and nothing to do.
function M.skip_news()
  if package.loaded['lazyvim.util'] == nil then
    return
  end
  local ok, news = pcall(require, 'lazyvim.util.news')
  if ok and type(news) == 'table' then
    news.setup = function() end -- LazyVim.news is this same table
  end
end

-- What is not protected, or nil when everything is.
function M.problem()
  if vim.o.clipboard ~= '' then
    return "clipboard is '" .. vim.o.clipboard .. "', not empty"
  end
  local persistence = package.loaded['persistence'] -- not loaded is fine: it saves nothing
  if type(persistence) == 'table' then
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
