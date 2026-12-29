import time

import pytest

pytestmark = [pytest.mark.e2e, pytest.mark.realconfig]

# which-key takes over in visual and operator-pending mode, and after its prefix keys in normal
# mode: it reads the next key itself, then feeds the keys back as typed. Each key then reached the
# key counter twice. It does so only when the next key is not typed yet as the mode starts, so
# every test pauses there, as a person does.
PAUSE = 1.0


def test_count_after_ctrl_v_is_counted_once(real_gym):
    t = real_gym.run("age-column")
    t.wait_for("GOAL", timeout=20)
    t.send("C-v")
    time.sleep(PAUSE)
    t.type("1jIage=")
    time.sleep(0.3)
    t.send("Escape")
    t.wait_gone()
    entry = real_gym.journal()[0]
    assert entry["outcome"] == "clean"
    assert entry["keys"] == ["<C-V>", "1", "j", "I", "a", "g", "e", "=", "<Esc>"]


def test_motion_after_operator_is_counted_once(real_gym):
    t = real_gym.run("duplicate-line")
    t.wait_for("GOAL", timeout=20)
    t.send("y")
    time.sleep(PAUSE)
    t.type("yp")
    t.wait_gone()
    assert real_gym.journal()[0]["keys"] == ["y", "y", "p"]


def test_counts_in_normal_and_operator_pending_mode_are_counted_once(real_gym):
    t = real_gym.run("prepend-list")
    t.wait_for("GOAL", timeout=20)
    t.type("2k")                                        # up to "Shopping"
    t.send("d")
    time.sleep(PAUSE)
    t.type("2j")                                        # delete three lines ...
    t.type("u")                                         # ... and undo it: back on line 1
    t.type("2wVj:s/^/- /")                              # two words on: "milk", then the solution
    t.send("Enter")
    t.wait_gone()
    assert real_gym.journal()[0]["keys"] == [
        "2", "k", "d", "2", "j", "u", "2", "w",
        "V", "j", ":", "s", "/", "^", "/", "-", "<Space>", "/", "<CR>"]


def test_keys_after_a_prefix_key_are_counted_once(real_gym):
    t = real_gym.run("prepend-list")
    t.wait_for("GOAL", timeout=20)
    t.send("g")
    time.sleep(PAUSE)
    t.type("g2j")                                       # gg: line 1, then back down to line 3
    t.send("V")
    time.sleep(PAUSE)
    t.type("j:s/^/- /")
    t.send("Enter")
    t.wait_gone()
    assert real_gym.journal()[0]["keys"] == [
        "g", "g", "2", "j", "V", "j", ":", "s", "/", "^", "/", "-", "<Space>", "/", "<CR>"]


# mini.ai's `i` is an expression mapping that reads the next key. Typed fast, which-key stays out.
@pytest.mark.parametrize("pause", [0, PAUSE])
def test_a_text_object_is_counted_once(real_gym, pause):
    t = real_gym.run("duplicate-line")
    t.wait_for("GOAL", timeout=20)
    if pause:
        t.send("y")
        time.sleep(pause)
        t.type("iw")
    else:
        t.type("yiw")
    time.sleep(0.5)
    t.type("yyp")
    t.wait_gone()
    assert real_gym.journal()[0]["keys"] == list("yiwyyp")
