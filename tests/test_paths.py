import pytest

from voice_agent.errors import ToolError
from voice_agent.paths import resolve_allowed_path


def test_allowed_file(make_config, tmp_path):
    config = make_config()
    target = tmp_path / "allowed" / "note.txt"
    assert resolve_allowed_path(str(target), config) == target.resolve()


def test_outside_is_refused(make_config, tmp_path):
    config = make_config()
    with pytest.raises(ToolError, match="outside"):
        resolve_allowed_path(str(tmp_path / "outside.txt"), config)


def test_traversal_is_resolved_first(make_config, tmp_path):
    config = make_config()
    sneaky = str(tmp_path / "allowed" / ".." / "outside.txt")
    with pytest.raises(ToolError, match="outside"):
        resolve_allowed_path(sneaky, config)


def test_blocked_wins_over_allowed(make_config, tmp_path):
    config = make_config()
    with pytest.raises(ToolError, match="blocked"):
        resolve_allowed_path(str(tmp_path / "blocked" / "id_rsa"), config)


def test_no_allowed_folders(make_config, tmp_path):
    config = make_config(
        {"paths": {"allowed_folders": [], "blocked_folders": [], "notes_folder": ""}}
    )
    with pytest.raises(ToolError, match="no allowed folders"):
        resolve_allowed_path(str(tmp_path / "x.txt"), config)
