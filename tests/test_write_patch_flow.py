import pytest

from tools import patch_file_tool, read_file_tool, write_file_tool
from tools._common import ToolError


def test_write_then_read(tmp_path_factory):
    path = "tmp_scripts/_test_write.py"
    write_file_tool.run(path, "print('hello')\n")
    result = read_file_tool.run(path)
    assert "hello" in result["content"]
    assert result["total_lines"] == 1


def test_patch_exact_replace():
    path = "tmp_scripts/_test_patch.py"
    write_file_tool.run(path, "x = 1\ny = 2\n")
    patch_file_tool.run(path, "x = 1", "x = 42")
    result = read_file_tool.run(path)
    assert "x = 42" in result["content"]


def test_patch_non_unique_fails():
    path = "tmp_scripts/_test_patch_dup.py"
    write_file_tool.run(path, "a\na\n")
    with pytest.raises(ToolError):
        patch_file_tool.run(path, "a", "b")


def test_write_rejected_outside_tmp():
    with pytest.raises(ToolError):
        write_file_tool.run("scripts/forbidden.py", "# nope")
