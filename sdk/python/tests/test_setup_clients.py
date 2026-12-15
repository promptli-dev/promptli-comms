"""`promptli setup codex|cursor|opencode` writes MCP config without secrets and keeps existing settings."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest
from typer.testing import CliRunner

from promptli.cli import setup as s
from promptli.cli.main import app

URL = "https://api.comms.promptli.com/mcp"


@pytest.fixture(autouse=True)
def _no_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)


def test_cursor_merges_and_is_idempotent(tmp_path: Path) -> None:
    path = tmp_path / ".cursor" / "mcp.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"mcpServers": {"github": {"url": "https://example.com/mcp"}}, "other": 1}))
    res = s.setup("cursor", home=tmp_path)
    assert res.changed and res.path == path
    data = json.loads(path.read_text())
    assert data == {
        "mcpServers": {"github": {"url": "https://example.com/mcp"}, "promptli": {"url": URL}},
        "other": 1,
    }
    assert not s.setup("cursor", home=tmp_path).changed


def test_opencode_new_file_and_project(tmp_path: Path) -> None:
    res = s.setup("opencode", home=tmp_path)
    assert res.path == tmp_path / ".config" / "opencode" / "opencode.json"
    assert json.loads(res.path.read_text()) == {
        "$schema": "https://opencode.ai/config.json",
        "mcp": {"promptli": {"type": "remote", "url": URL, "enabled": True}},
    }
    proj = tmp_path / "repo"
    proj.mkdir()
    assert s.setup("opencode", project=proj).path == proj / "opencode.json"
    assert "opencode mcp auth promptli" in res.next_step
    other = tmp_path / "jsonc"
    other.mkdir()
    (other / "opencode.jsonc").write_text("{ // mine\n}")
    with pytest.raises(s.SetupError, match="has comments"):
        s.setup("opencode", project=other)
    assert not (other / "opencode.json").exists()


def test_codex_appends_toml(tmp_path: Path) -> None:
    path = tmp_path / ".codex" / "config.toml"
    path.parent.mkdir()
    path.write_text('model = "gpt-5"\n\n[mcp_servers.github]\nurl = "https://example.com/mcp"\n')
    assert s.setup("codex", home=tmp_path).changed
    data = tomllib.loads(path.read_text())
    assert data["model"] == "gpt-5"
    assert data["mcp_servers"] == {"github": {"url": "https://example.com/mcp"}, "promptli": {"url": URL}}
    assert not s.setup("codex", home=tmp_path).changed
    with pytest.raises(s.SetupError, match="drop --project"):
        s.setup("codex", project=tmp_path)


def test_codex_home_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "ch"))
    assert s.setup("codex", home=tmp_path).path == tmp_path / "ch" / "config.toml"


def test_refuses_to_clobber(tmp_path: Path) -> None:
    path = tmp_path / ".cursor" / "mcp.json"
    path.parent.mkdir()
    path.write_text('{\n  // my servers\n  "mcpServers": {}\n}')
    with pytest.raises(s.SetupError, match="isn't plain JSON"):
        s.setup("cursor", home=tmp_path)
    path.write_text(json.dumps({"mcpServers": {"promptli": {"url": "http://localhost:8000/mcp"}}}))
    with pytest.raises(s.SetupError, match="different"):
        s.setup("cursor", home=tmp_path)
    codex = tmp_path / ".codex" / "config.toml"
    codex.parent.mkdir()
    codex.write_text('[mcp_servers.promptli]\ncommand = "promptli-mcp"\n')
    with pytest.raises(s.SetupError, match="other settings"):
        s.setup("codex", home=tmp_path)


def test_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    res = CliRunner().invoke(app, ["setup", "cursor", "--project"])
    assert res.exit_code == 0, res.output
    assert "Added Promptli" in res.output
    assert json.loads((tmp_path / ".cursor" / "mcp.json").read_text())["mcpServers"]["promptli"] == {
        "url": URL
    }
    assert CliRunner().invoke(app, ["setup", "vim"]).exit_code == 2
