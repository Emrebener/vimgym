"""The key conversion in `play.py`, the helper that plays exercises under the real config."""

import pytest

from .play import LABEL, actions


def test_plain_characters_are_typed_as_one_literal_run():
    assert actions("/pro") == [("type", "/pro")]


def test_named_keys_become_tmux_key_names():
    assert actions("A;<Esc>") == [("type", "A;"), ("send", "Escape")]
    assert actions("<C-v>jI- <Esc>") == [("send", "C-v"), ("type", "jI- "), ("send", "Escape")]
    assert actions(":4<CR>") == [("type", ":4"), ("send", "Enter")]
    assert actions("<Tab><BS><Space>") == [("send", "Tab"), ("send", "BSpace"), ("send", "Space")]


def test_names_are_case_insensitive_like_vim():
    assert actions("<esc><cr><c-A>") == [("send", "Escape"), ("send", "Enter"), ("send", "C-a")]


def test_literal_names_join_the_typed_text():
    assert actions("i<lt>div<bar>a<bslash>") == [("type", "i<div|a\\")]


def test_label_is_its_own_action():
    assert actions("sta<label>") == [("type", "sta"), LABEL]


def test_unknown_names_are_refused():
    with pytest.raises(ValueError, match="<Up>"):
        actions("<Up>")
