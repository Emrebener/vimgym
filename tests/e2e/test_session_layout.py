"""Goals, solutions and target lines stay readable on narrow terminals, also with 'wrap' off
globally, as LazyVim sets it."""

import pytest

pytestmark = pytest.mark.e2e

GOAL = ("Bump the image's last version number by one, then come back and make the out-of-date "
        "version label here match the new image version, all without leaving normal mode twice.")
LONG_DOES = ("on every line (%), find a number: \\\\d is any digit and \\\\+ means one or more of "
             "them; replace it with & followed by a space and km, where & stands for the text that "
             "matched, so each number is put back with the unit after it")
TARGET = ("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi "
          "rho sigma tau upsilon phi chi psi omega")
LONG = f'''title = "A long goal"
label = "core"
kind = "edit"
goal = "{GOAL}"
cursor = [1, 1]
start = """
alpha
"""
target = """
{TARGET}
"""

[[solution]]
keys = "A"
does = "{LONG_DOES}"

[[solution]]
keys = "{TARGET[5:]}<Esc>"
does = "type the rest and go back to normal mode"
'''
NOWRAP = ("--cmd", "set nowrap")            # LazyVim's global 'wrap', in factory-default Neovim


def squeeze(text: str) -> str:
    """The text without whitespace: wrapped lines joined, wherever they were broken."""
    return "".join(text.split())


def strip_text(screen: str) -> str:
    """The strip: every row above the work pane's title."""
    rows = screen.splitlines()
    return "\n".join(rows[:next(i for i, row in enumerate(rows) if "YOUR TEXT" in row)])


def target_text(screen: str) -> str:
    """The target pane: the right-hand side of every row split by a window border."""
    return "\n".join(row.split("│")[-1] for row in screen.splitlines() if "│" in row)


@pytest.fixture
def long_gym(gym, tmp_path):
    (tmp_path / "exercises" / "misc").mkdir(parents=True)
    (tmp_path / "exercises" / "misc" / "long-goal.toml").write_text(LONG, encoding="utf-8")
    gym.exercises = tmp_path / "exercises"
    return gym


def test_a_long_goal_its_solution_and_target_fit_100_columns(long_gym):
    t = long_gym.run("long-goal", width=100, height=40, nvim_args=NOWRAP)
    screen = t.wait_for("GOAL")
    strip = squeeze(strip_text(screen))
    assert squeeze(GOAL) in strip
    assert squeeze("F1 solution · F2 drop · :q quit") in strip
    assert squeeze(TARGET) in squeeze(target_text(screen))
    t.send("F1")
    screen = t.wait_for("SOLUTION")
    strip = squeeze(strip_text(screen))
    assert squeeze(LONG_DOES.replace("\\\\", "\\")) in strip
    assert squeeze("type the rest and go back to normal mode") in strip
    assert squeeze(GOAL) in strip
    t.send(":", "q", "Enter")
    t.wait_gone()


def test_the_goal_fits_a_60_column_terminal(gym):
    t = gym.run("prepend-list", width=60, height=24, nvim_args=NOWRAP)
    screen = t.wait_for("GOAL")
    assert squeeze('Turn both items into a list: prepend "- " to each.') in squeeze(strip_text(screen))
    t.send("V", "j", ":"); t.type("s/^/- /"); t.send("Enter")
    t.wait_gone()
    assert gym.journal()[0]["outcome"] == "clean"
