"""Drive a command in a detached tmux session on the private `vimgym-test` server."""

import subprocess
import time
import uuid

SERVER = "vimgym-test"
POLL = 0.05


def _escape(arg: str) -> str:
    """tmux reads an argument ending in `;` as a command separator; `\\;` there is a literal `;`.

    Only the end of an argument matters: a `\\;` anywhere else would be sent as two characters.
    """
    return arg[:-1] + "\\;" if arg.endswith(";") else arg


class Tmux:
    """One tmux session running one command. The pane stays after the command exits."""

    def __init__(self):
        self.name = f"vimgym-{uuid.uuid4().hex[:12]}"
        self.started = False

    def _tmux(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(["tmux", "-L", SERVER, "-f", "/dev/null", *args],
                              capture_output=True, text=True, check=check)

    def start(self, command: str, env: dict, width: int = 120, height: int = 40) -> None:
        """Run `command` (through /bin/sh) in a new session of the given size."""
        env_args = [arg for key, value in env.items() for arg in ("-e", f"{key}={value}")]
        # One tmux invocation runs these in order before the server handles the command's exit,
        # so remain-on-exit is in place even if the command ends at once.
        self._tmux("start-server", ";",
                   "set-option", "-g", "default-shell", "/bin/sh", ";",
                   "new-session", "-d", "-s", self.name, "-x", str(width), "-y", str(height),
                   *env_args, _escape(command), ";",
                   "set-option", "-w", "-t", self.name, "remain-on-exit", "on")
        self.started = True

    def send(self, *keys: str) -> None:
        """Send tmux key names (`Enter`, `C-v`, `Escape`) or single characters."""
        self._tmux("send-keys", "-t", self.name, *(_escape(k) for k in keys))

    def type(self, text: str) -> None:
        """Send text literally, character by character."""
        self._tmux("send-keys", "-l", "-t", self.name, "--", _escape(text))

    def screen(self) -> str:
        """What the pane shows now (still readable after the command exited)."""
        return self._tmux("capture-pane", "-p", "-t", self.name).stdout

    def styled_screen(self) -> str:
        """Like `screen()`, with the escape sequences for colours and attributes kept."""
        return self._tmux("capture-pane", "-p", "-e", "-t", self.name).stdout

    def output(self) -> str:
        """The pane with its scrollback. Use it after the command exited: tmux scrolls the pane
        one line to print "Pane is dead", so the top line is then gone from `screen()`."""
        return self._tmux("capture-pane", "-p", "-S", "-", "-t", self.name).stdout

    def wait_for(self, text: str, timeout: float = 10) -> str:
        """Wait until `text` is on screen; return the screen."""
        deadline = time.monotonic() + timeout
        while True:
            screen = self.screen()
            if text in screen:
                return screen
            if time.monotonic() > deadline:
                raise AssertionError(f"{text!r} did not appear within {timeout}s. Screen:\n{screen}")
            time.sleep(POLL)

    def gone(self) -> bool:
        """Whether the command has exited."""
        out = self._tmux("display-message", "-p", "-t", self.name, "#{pane_dead}").stdout
        return out.strip() == "1"

    def wait_gone(self, timeout: float = 10) -> None:
        """Wait until the command has exited."""
        deadline = time.monotonic() + timeout
        while not self.gone():
            if time.monotonic() > deadline:
                raise AssertionError(f"the command did not exit within {timeout}s. Screen:\n"
                                     f"{self.screen()}")
            time.sleep(POLL)

    def close(self) -> None:
        """Remove the session (hanging up the command if it still runs). Safe to repeat."""
        if self.started:
            self._tmux("kill-session", "-t", self.name, check=False)
            self.started = False
