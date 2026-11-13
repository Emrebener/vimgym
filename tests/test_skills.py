from pathlib import Path
import tomllib, re
ROOT = Path(__file__).parent.parent

def frontmatter(path):
    text = path.read_text()
    assert text.startswith("---\n")
    block = text.split("---\n")[1]
    return dict(line.split(":", 1) for line in block.strip().splitlines())

def test_skills_have_name_and_description():
    for name in ("add-exercise", "remove-exercise"):
        fm = frontmatter(ROOT / ".claude" / "skills" / name / "SKILL.md")
        assert fm["name"].strip() == name and len(fm["description"].strip()) > 40

def test_add_skill_embeds_a_valid_example(tmp_path):
    text = (ROOT / ".claude/skills/add-exercise/SKILL.md").read_text()
    example = re.search(r"```toml\n(.*?)```", text, re.S).group(1)
    d = tmp_path / "substitution"; d.mkdir()
    (d / "example.toml").write_text(example)
    from vimgym import exercise
    exercise.load_exercise(d / "example.toml")

def test_skills_mention_required_steps():
    add = (ROOT / ".claude/skills/add-exercise/SKILL.md").read_text()
    rem = (ROOT / ".claude/skills/remove-exercise/SKILL.md").read_text()
    assert "vimgym check" in add and "uncommitted" in add
    assert "separate" in rem and "uncommitted" in rem
