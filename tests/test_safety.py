"""The test suite's own safety net: no test starts the real editor or touches real data unless it
is marked `realconfig` (and those run only with VIMGYM_REALCONFIG=1)."""

import os

import pytest

from vimgym import paths


def test_unmarked_tests_get_factory_default_neovim_and_a_temporary_state_dir(tmp_path):
    assert os.environ.get("VIMGYM_NVIM_CLEAN") == "1"
    assert paths.state_dir().is_relative_to(tmp_path)


@pytest.mark.realconfig
def test_realconfig_tests_get_the_real_config_and_a_temporary_state_dir(tmp_path):
    assert "VIMGYM_NVIM_CLEAN" not in os.environ
    assert paths.state_dir().is_relative_to(tmp_path)
