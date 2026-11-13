import subprocess
from pathlib import Path

import pytest

from vimgym import paths

LUA_TESTS = sorted((Path(__file__).parent / "lua").glob("*_test.lua"))


@pytest.mark.parametrize("script", LUA_TESTS, ids=lambda p: p.name)
def test_lua(script, tmp_path):
    result = subprocess.run(
        ["nvim", "-n", "-i", "NONE", "--clean", "--headless", "-l", str(script),
         str(paths.nvim_runtime())],
        cwd=tmp_path, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr
