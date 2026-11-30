#!/bin/sh
# make.sh regenerates the README's screenshots in docs/screenshots/. It plays two exercises in a
# detached tmux, captures the screen at three points, and renders each capture to a PNG with
# headless Chromium.
#
# It never touches the real editor or real progress: Neovim runs factory-default
# (VIMGYM_NVIM_CLEAN=1), progress goes to a temporary state directory, and tmux runs on a server
# of its own. The environment is passed with `env` inside the command line, because tmux ignores
# some variables given with -e.
#
# Needs: vimgym on PATH (uv tool install --editable .), tmux, python3, chromium, and the
# JetBrainsMono Nerd Font Mono font installed.
# Run from anywhere: scripts/screenshots/make.sh
#
# The keys below are the taught solutions of prepend-list and duplicate-line. If either exercise
# changes, fix them, and check every PNG before committing.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
out=$repo/docs/screenshots
cols=132
rows=30
sock=vimgym-shots

for tool in vimgym tmux python3 chromium fc-list; do
	command -v "$tool" >/dev/null || { echo "make.sh: $tool not found" >&2; exit 1; }
done
fc-list | grep -q 'JetBrainsMono Nerd Font Mono' || { echo "make.sh: JetBrainsMono Nerd Font Mono not installed" >&2; exit 1; }

# The work directory is left in place (its path is printed at the end).
work=$(mktemp -d "${TMPDIR:-/tmp}/vimgym-shots.XXXXXX")
mkdir -p "$work/state"
printf 'set -g default-terminal tmux-256color\n' >"$work/tmux.conf"

tm() {
	tmux -L "$sock" -f "$work/tmux.conf" "$@"
}

# capture NAME [ROWS]: render the screen as it is now to NAME.png, cut to ROWS rows if given.
capture() {
	tm capture-pane -e -p -t shot >"$work/$1.ansi"
	python3 -I "$here/ansi2html.py" "$work/$1.ansi" "$work/$1.html" "$cols"
	# 0.6em per column at 16px, 21px per row, plus the page's padding. TMPDIR=/tmp: Chromium puts
	# a socket in TMPDIR and aborts when its path is too long.
	TMPDIR=/tmp chromium --headless --disable-gpu --hide-scrollbars --force-device-scale-factor=2 \
		--window-size=$((cols * 96 / 10 + 32)),$((${2:-$rows} * 21 + 28)) \
		--screenshot="$out/$1.png" "file://$work/$1.html" 2>/dev/null
	echo "wrote $out/$1.png"
}

# keys KEY...: type each argument literally, with a pause between them.
keys() {
	for k in "$@"; do
		tm send-keys -t shot -l "$k"
		sleep 0.3
	done
}

mkdir -p "$out"
# `sleep` keeps the pane open after Neovim closes, so the summary can be captured.
tm new-session -d -s shot -x "$cols" -y "$rows" \
	"env TERM=xterm-256color COLORTERM=truecolor VIMGYM_STATE_DIR=$work/state VIMGYM_NVIM_CLEAN=1 vimgym prepend-list duplicate-line; sleep 30"
sleep 3
capture session
tm send-keys -t shot F1
sleep 1.5
capture solution
keys V 4 j : 's/^/- /'
tm send-keys -t shot Enter
sleep 2.5
keys y y p
sleep 3
capture summary 13
tm kill-server
echo "work directory: $work"
