import pytest

from voice_agent.errors import ToolError
from voice_agent.tools.base import ToolContext
from voice_agent.tools.builtin import register_builtin_tools
from voice_agent.tools.builtin.web import validate_url
from voice_agent.tools.registry import ToolRegistry


@pytest.fixture
def setup(make_config, fake_platform, audit, logger):
    config = make_config()
    registry = ToolRegistry()
    register_builtin_tools(registry, config)
    context = ToolContext(
        config=config, platform=fake_platform, audit=audit, logger=logger
    )
    return registry, context, fake_platform


def test_open_app_uses_allowlist(setup):
    registry, context, platform = setup
    result = registry.get("open_app").handler(context, {"app": "notepad"})
    assert result.ok
    assert ("open_process", (["notepad.exe"],)) in platform.calls
    with pytest.raises(ToolError, match="not allowlisted"):
        registry.get("open_app").handler(context, {"app": "powershell"})


def test_open_file_outside_allowed_folders_is_refused(setup, tmp_path):
    registry, context, _ = setup
    with pytest.raises(ToolError, match="outside"):
        registry.get("open_file").handler(context, {"path": str(tmp_path / "outside.txt")})


def test_open_file_rejects_executables(setup, tmp_path):
    registry, context, _ = setup
    evil = tmp_path / "allowed" / "evil.exe"
    evil.parent.mkdir(exist_ok=True)
    evil.write_text("MZ", encoding="utf-8")
    with pytest.raises(ToolError, match="refusing"):
        registry.get("open_file").handler(context, {"path": str(evil)})


def test_search_files_skips_blocked_subfolders(make_config, fake_platform, audit, logger, tmp_path):
    allowed = tmp_path / "allowed"
    private = allowed / "private"
    private.mkdir(parents=True)
    (allowed / "report.txt").write_text("x", encoding="utf-8")
    (private / "report-secret.txt").write_text("x", encoding="utf-8")
    config = make_config(
        {
            "paths": {
                "allowed_folders": [str(allowed)],
                "blocked_folders": [str(private)],
                "notes_folder": str(tmp_path / "notes"),
            }
        }
    )
    registry = ToolRegistry()
    register_builtin_tools(registry, config)
    context = ToolContext(config=config, platform=fake_platform, audit=audit, logger=logger)
    result = registry.get("search_files").handler(context, {"query": "report"})
    assert result.data["results"] == [str(allowed / "report.txt")]


def test_run_shell_is_disabled(setup):
    registry, context, _ = setup
    with pytest.raises(ToolError, match="disabled"):
        registry.get("run_shell").handler(context, {"command": "disk_free"})


def test_notes_roundtrip(setup):
    registry, context, _ = setup
    registry.get("add_note").handler(context, {"text": "buy milk"})
    result = registry.get("list_notes").handler(context, {})
    assert "buy milk" in result.message


@pytest.mark.parametrize(
    "url",
    [
        "file:///C:/Windows/System32",
        "javascript:alert(1)",
        "http://127.0.0.1/admin",
        "http://169.254.169.254/",
        "https://user:pass@example.com/",
    ],
)
def test_web_urls_are_validated(url):
    with pytest.raises(ToolError):
        validate_url(url)


def test_web_url_public_is_ok():
    url = "https://example.com/page"
    assert validate_url(url) == url
