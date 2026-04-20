import pytest

from tools._common import ToolError, resolve_safe_path


def test_path_inside_tmp_ok():
    p = resolve_safe_path("tmp_scripts/foo.py", writable=True)
    assert "tmp_scripts" in str(p)


def test_path_inside_scripts_read_ok():
    p = resolve_safe_path("scripts/bar.py", writable=False)
    assert "scripts" in str(p)


def test_scripts_rejected_when_writable():
    with pytest.raises(ToolError):
        resolve_safe_path("scripts/foo.py", writable=True)


def test_parent_traversal_rejected():
    with pytest.raises(ToolError):
        resolve_safe_path("tmp_scripts/../etc/passwd", writable=True)


def test_absolute_outside_rejected():
    with pytest.raises(ToolError):
        resolve_safe_path("/etc/passwd")


def test_core_path_rejected():
    with pytest.raises(ToolError):
        resolve_safe_path("core/core_agent.py")


def test_empty_rejected():
    with pytest.raises(ToolError):
        resolve_safe_path("")
