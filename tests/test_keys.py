from vimgym import keys

def test_tokenize_splits_special_keys():
    assert keys.tokenize("<C-v>jI- <Esc>") == ["<C-v>", "j", "I", "-", " ", "<Esc>"]

def test_tokenize_keeps_lt_and_label_whole():
    assert keys.tokenize("s<lt>a<label>") == ["s", "<lt>", "a", "<label>"]

def test_count():
    assert keys.count("V4j:s/^/- <CR>") == 11
    assert keys.count("sab<label>") == 4

def test_words_names_special_keys():
    assert keys.words("<CR>") == "Enter"
    assert keys.words("<C-v>") == "Ctrl-v"
    assert keys.words("<Esc>") == "Esc"
    assert keys.words("<Tab>") == "Tab"
    assert keys.words(" ") == "Space"
    assert keys.words("s/^/- /") == "s/^/- /"
    assert keys.words("<C-v>jI- <Esc>") == "Ctrl-v jI- Space Esc"
    assert keys.words("sab<label>") == "sab (the label flash shows)"

def test_typed_brackets_special_keys():
    toks = ["V", "4", "j", ":", "s", "/", "^", "/", "-", "<Space>", "<CR>"]
    assert keys.typed(toks) == "V4j:s/^/- [Enter]"
    assert keys.typed(["<C-V>", "3", "j", "I", "a", "<Esc>"]) == "[Ctrl-v]3jIa[Esc]"
    assert keys.typed(["a", "<lt>", "<Bar>", "<Bslash>"]) == "a<|\\"
    # the same case as tests/lua/format_test.lua
    assert keys.typed(["<lt>", "<Bar>", "<Bslash>", "<Tab>", "<BS>", "ş"]) == "<|\\[Tab][Backspace]ş"

def test_to_bytes():
    assert keys.to_bytes("<C-v>jI- <Esc>") == b"\x16jI- \x1b"
    assert keys.to_bytes(":s/a/b/<CR>") == b":s/a/b/\r"
    assert keys.to_bytes("a<lt>b") == b"a<b"

import pytest
@pytest.mark.parametrize("bad", ["<label>", "<Nope>"])
def test_to_bytes_rejects(bad):
    with pytest.raises(ValueError):
        keys.to_bytes(bad)
