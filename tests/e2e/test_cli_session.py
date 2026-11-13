import pytest
pytestmark = pytest.mark.e2e

def test_full_run_prints_summary_and_saves(gym):
    t = gym.run("prepend-list")
    t.wait_for("GOAL")
    t.send("V", "j", ":"); t.type("s/^/- /"); t.send("Enter")
    # Not wait_for("clean"): the strip shows "✓ 0 clean" all along. Once vimgym has exited, the
    # summary is on screen and the results are saved.
    t.wait_gone()
    screen = t.output()
    assert "1 of 1 done" in screen and "clean" in screen
    assert "prepend-list" in screen and "11 keys" in screen
    assert gym.progress()["prepend-list"].interval == 14
