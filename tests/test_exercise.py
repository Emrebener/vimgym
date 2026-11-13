from pathlib import Path
import pytest
from vimgym import exercise

FIX = Path(__file__).parent / "fixtures" / "exercises"

def test_loads_edit_exercise():
    ex = exercise.load_exercise(FIX / "substitution" / "prepend-list.toml")
    assert (ex.id, ex.topic, ex.kind, ex.label) == ("prepend-list", "substitution", "edit", "core")
    assert ex.start == ["Shopping", "", "milk", "eggs"]
    assert ex.target == ["Shopping", "", "- milk", "- eggs"]
    assert ex.cursor == (3, 1)
    assert [s.keys for s in ex.solution] == ["V", "j", ":", "s/^/- /", "<CR>"]
    assert ex.taught_count == 11 and ex.clean_limit == 17
    assert [s.keys for s in ex.also] == ["<C-v>jI- <Esc>"]

def test_loads_move_exercise():
    ex = exercise.load_exercise(FIX / "file-motion" / "find-timeout.toml")
    assert ex.kind == "move" and ex.target is None and ex.land_on == (12, 12, 7)

def test_library_collects_everything():
    lib = exercise.load_library(FIX)
    assert set(lib.exercises) == {"prepend-list", "age-column", "find-timeout", "duplicate-line",
                                  "find-arrow", "find-shell-word", "empty-line-target"}
    assert lib.problems == []
    assert lib.topics() == ["file-motion", "line-motion", "substitution", "visual", "yank-put"]

BASE = '''
title = "t"
label = "core"
kind = "edit"
goal = "g"
cursor = [1, 1]
start = """
aşb
"""
target = """
aşbc
"""
[[solution]]
keys = "Ac<Esc>"
does = "append c"
'''

def write(tmp_path, text, name="x.toml", topic="misc"):
    d = tmp_path / topic; d.mkdir(exist_ok=True)
    p = d / name; p.write_text(text); return p

def test_valid_base(tmp_path):
    assert exercise.load_exercise(write(tmp_path, BASE)).start == ["aşb"]

@pytest.mark.parametrize("change, expect", [
    (lambda t: t.replace('label = "core"', 'label = "vim"'), "label"),
    (lambda t: t.replace('kind = "edit"', 'kind = "quiz"'), "kind"),
    (lambda t: t.replace("cursor = [1, 1]", "cursor = [1, 4]"), "cursor"),   # 3 characters, not 4 bytes
    (lambda t: t.replace("cursor = [1, 1]", "cursor = [2, 1]"), "cursor"),
    (lambda t: t.replace("aşbc", "aşb"), "already"),                          # start equals target
    (lambda t: t.split("[[solution]]")[0], "solution"),
    (lambda t: t.replace('goal = "g"\n', ""), "goal"),
    (lambda t: t + "\n[[", "TOML"),
])
def test_invalid_files_name_the_problem(tmp_path, change, expect):
    with pytest.raises(exercise.ExerciseError) as err:
        exercise.load_exercise(write(tmp_path, change(BASE)))
    assert expect.lower() in str(err.value).lower()

def test_cursor_on_last_character_of_non_ascii_line_is_valid(tmp_path):
    ex = exercise.load_exercise(write(tmp_path, BASE.replace("cursor = [1, 1]", "cursor = [1, 3]")))
    assert ex.cursor == (1, 3)

def test_library_survives_a_bad_file(tmp_path):
    write(tmp_path, BASE, "good.toml"); write(tmp_path, "title = ", "bad.toml")
    lib = exercise.load_library(tmp_path)
    assert set(lib.exercises) == {"good"}
    assert [p.path.name for p in lib.problems] == ["bad.toml"]

def test_library_reports_name_collisions(tmp_path):
    write(tmp_path, BASE, "dup.toml", "a"); write(tmp_path, BASE, "dup.toml", "b")
    write(tmp_path, BASE, "list.toml", "a"); write(tmp_path, BASE, "b.toml", "a")
    lib = exercise.load_library(tmp_path)
    assert lib.exercises == {}
    problems = {(p.path.parent.name, p.path.stem): p.message.lower() for p in lib.problems}
    assert set(problems) == {("a", "dup"), ("b", "dup"), ("a", "list"), ("a", "b")}
    assert "duplicate" in problems[("a", "dup")] and "b/dup.toml" in problems[("a", "dup")]
    assert "duplicate" in problems[("b", "dup")] and "a/dup.toml" in problems[("b", "dup")]
    assert "reserved" in problems[("a", "list")]
    assert "topic" in problems[("a", "b")]

def test_library_rejects_a_reserved_topic(tmp_path):
    write(tmp_path, BASE, "good.toml", "check")
    lib = exercise.load_library(tmp_path)
    assert lib.exercises == {}
    assert ["reserved" in p.message and "check" in p.message for p in lib.problems] == [True]

def test_library_reads_order():
    assert exercise.load_library(FIX).order == [
        "prepend-list", "age-column", "find-timeout", "duplicate-line"]

def test_library_without_order_file_has_empty_order(tmp_path):
    write(tmp_path, BASE)
    assert exercise.load_library(tmp_path).order == []

def test_taught_keys_and_label(tmp_path):
    ex = exercise.load_exercise(FIX / "substitution" / "prepend-list.toml")
    assert ex.taught_keys == "Vj:s/^/- /<CR>" and not ex.has_label
    lazy = BASE.replace('label = "core"', 'label = "lazyvim"').replace(
        'keys = "Ac<Esc>"', 'keys = "Ac<Esc><label>"')
    assert exercise.load_exercise(write(tmp_path, lazy)).has_label

@pytest.mark.parametrize("change, expect", [
    (lambda t: t.replace('keys = "Ac<Esc>"', 'keys = "Ac<Esc><label>"'), "lazyvim"),
    (lambda t: t.replace("[[solution]]", "land_on = [1, 2, 1]\n[[solution]]"), "land_on"),  # on an edit
    (lambda t: t + '\n[[also]]\nkeys = "a"\ndoes = "b"\n[[also]]\nkeys = "a"\ndoes = "b"\n', "also"),
    (lambda t: t.replace('does = "append c"', 'does = ""'), "does"),
    (lambda t: t.replace('title = "t"', 'title = "t"\ntaget = "x"'), "taget"),  # unknown field
    (lambda t: t + "\n[[", "TOML"),
])
def test_more_invalid_files(tmp_path, change, expect):
    with pytest.raises(exercise.ExerciseError) as err:
        exercise.load_exercise(write(tmp_path, change(BASE)))
    assert expect.lower() in err.value.message.lower()

def test_invalid_id_and_error_text(tmp_path):
    path = write(tmp_path, BASE, "Bad_Id.toml")
    with pytest.raises(exercise.ExerciseError) as err:
        exercise.load_exercise(path)
    assert err.value.path == path and "Bad_Id" in err.value.message
    assert str(err.value) == f"{path}: {err.value.message}"

MOVE = '''
title = "t"
label = "core"
kind = "move"
goal = "g"
cursor = [1, 1]
start = """
alpha beta
"""
land_on = [1, 7, 4]
[[solution]]
keys = "w"
does = "next word"
'''

def test_valid_move(tmp_path):
    ex = exercise.load_exercise(write(tmp_path, MOVE))
    assert ex.land_on == (1, 7, 4) and ex.target is None

def test_move_may_land_on_an_empty_line(tmp_path):
    text = MOVE.replace("alpha beta\n", "alpha\n\nbeta\n").replace("[1, 7, 4]", "[2, 1, 1]")
    assert exercise.load_exercise(write(tmp_path, text)).land_on == (2, 1, 1)

@pytest.mark.parametrize("change, expect", [
    (lambda t: t.replace("land_on = [1, 7, 4]", "land_on = [1, 7, 5]"), "land_on"),   # past the end
    (lambda t: t.replace("land_on = [1, 7, 4]", "land_on = [2, 1, 1]"), "land_on"),
    (lambda t: t.replace("land_on = [1, 7, 4]", "land_on = [1, 7]"), "land_on"),
    (lambda t: t.replace("cursor = [1, 1]", "cursor = [1, 8]"), "already"),
    (lambda t: t.replace("land_on = [1, 7, 4]", ""), "land_on"),
])
def test_invalid_move_files(tmp_path, change, expect):
    with pytest.raises(exercise.ExerciseError) as err:
        exercise.load_exercise(write(tmp_path, change(MOVE)))
    assert expect.lower() in err.value.message.lower()

# `check` replays the keys under the real config, where clearing 'clipboard' does not stop an
# explicit `"+`: no exercise may name the system clipboard's registers.
@pytest.mark.parametrize("keys, register", [
    ('"+yy', '"+'), ('"*p', '"*'), ("@+", "@+"), (":let @*='x'<CR>", "@*"),
])
def test_clipboard_registers_are_refused(tmp_path, keys, register):
    text = BASE.replace('keys = "Ac<Esc>"', f"keys = '''{keys}'''")
    with pytest.raises(exercise.ExerciseError) as err:
        exercise.load_exercise(write(tmp_path, text))
    assert register in err.value.message and "clipboard" in err.value.message

def test_clipboard_register_in_the_alternative_is_refused(tmp_path):
    text = BASE + "\n[[also]]\nkeys = '\"+yyp'\ndoes = \"b\"\n"
    with pytest.raises(exercise.ExerciseError, match="clipboard"):
        exercise.load_exercise(write(tmp_path, text))

def test_clipboard_register_split_over_two_steps_is_refused(tmp_path):
    text = BASE.replace('keys = "Ac<Esc>"\ndoes = "append c"',
                        "keys = '\"'\ndoes = \"register\"\n[[solution]]\nkeys = '+yy'\ndoes = \"yank\"")
    with pytest.raises(exercise.ExerciseError, match="step 1.*clipboard"):
        exercise.load_exercise(write(tmp_path, text))

def test_other_registers_are_fine(tmp_path):
    text = BASE.replace('keys = "Ac<Esc>"', "keys = '\"ayy\"ap@a\"0p'")
    assert exercise.load_exercise(write(tmp_path, text)).solution[0].keys == '"ayy"ap@a"0p'

# A core exercise is replayed in Vim too, which gets only keys vimgym can encode.
@pytest.mark.parametrize("keys, name", [("x<Up>", "<Up>"), ("<Del>", "<Del>"), ("<C-]>", "<C-]>")])
def test_core_exercise_with_a_key_vim_cannot_be_sent_is_refused(tmp_path, keys, name):
    text = BASE.replace('keys = "Ac<Esc>"', f"keys = '{keys}'")
    with pytest.raises(exercise.ExerciseError) as err:
        exercise.load_exercise(write(tmp_path, text))
    assert name in err.value.message and "step 1" in err.value.message

def test_lazyvim_exercise_may_use_any_key_name(tmp_path):
    text = BASE.replace('label = "core"', 'label = "lazyvim"').replace(
        'keys = "Ac<Esc>"', "keys = 'x<Up>'")
    assert exercise.load_exercise(write(tmp_path, text)).solution[0].keys == "x<Up>"
