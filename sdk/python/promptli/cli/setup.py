"""`promptli setup codex|cursor|opencode`: add the hosted Promptli MCP server to a coding agent's config.

Nothing secret is written: the coding agent signs in with OAuth the first time it uses the server, and the
human approves in the browser. Existing settings are kept; running it twice changes nothing.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

MCP_URL = "https://api.comms.promptli.com/mcp"
Client = Literal["codex", "cursor", "opencode"]
CLIENTS: tuple[Client, ...] = ("codex", "cursor", "opencode")


class SetupError(Exception):
    """The config can't be changed safely (e.g. it has comments or another server is named promptli)."""


@dataclass(frozen=True)
class SetupResult:
    path: Path
    changed: bool
    next_step: str


def config_path(client: Client, *, project: Path | None = None, home: Path | None = None) -> Path:
    """Where each client reads MCP servers. `project` gives the per-repo file instead of the user-wide one."""
    home = home or Path.home()
    if client == "codex":
        if project is not None:
            raise SetupError(
                "Codex reads MCP servers from its user config (~/.codex/config.toml); drop --project."
            )
        return Path(os.environ.get("CODEX_HOME") or home / ".codex") / "config.toml"
    if client == "cursor":
        return (project or home) / ".cursor" / "mcp.json"
    if project is not None:
        return project / "opencode.json"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    return (Path(xdg) if xdg else home / ".config") / "opencode" / "opencode.json"


def server_entry(client: Client, url: str = MCP_URL) -> dict[str, Any]:
    if client == "cursor":
        return {"url": url}
    if client == "opencode":
        return {"type": "remote", "url": url, "enabled": True}
    return {"url": url}


NEXT_STEP: dict[Client, str] = {
    "codex": "Run `codex mcp login promptli` and approve in the browser, then start Codex.",
    "cursor": "Restart Cursor (or reload MCP servers) and approve the Promptli sign-in when Cursor asks.",
    "opencode": "Run `opencode mcp auth promptli` and approve in the browser, then start OpenCode.",
}


def _merge_json(path: Path, key: str, entry: dict[str, Any], seed: dict[str, Any]) -> bool:
    data: dict[str, Any]
    if path.exists() and path.read_text().strip():
        try:
            data = json.loads(path.read_text())
        except json.JSONDecodeError as err:
            raise SetupError(
                f"{path} isn't plain JSON (comments?), so it was left alone. Add this under "
                f'"{key}": "promptli": {json.dumps(entry)}'
            ) from err
    else:
        data = dict(seed)
    servers: dict[str, Any] = data.setdefault(key, {})
    current = servers.get("promptli")
    if current == entry:
        return False
    if current is not None and current.get("url") != entry["url"]:
        raise SetupError(
            f'{path} already has a different "promptli" server ({current.get("url")}); left alone.'
        )
    servers["promptli"] = entry
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")
    return True


_CODEX_TABLE = re.compile(r"^\s*\[mcp_servers\.(?:promptli|\"promptli\")\]\s*$", re.MULTILINE)


def _merge_codex(path: Path, url: str) -> bool:
    text = path.read_text() if path.exists() else ""
    match = _CODEX_TABLE.search(text)
    if match:
        body = text[match.end() :].split("\n[", 1)[0]
        found = re.search(r'^\s*url\s*=\s*"([^"]*)"', body, re.MULTILINE)
        if found and found.group(1) == url:
            return False
        raise SetupError(f"{path} already has [mcp_servers.promptli] with other settings; left alone.")
    block = f'[mcp_servers.promptli]\nurl = "{url}"\n'
    sep = "" if not text or text.endswith("\n\n") else ("\n" if text.endswith("\n") else "\n\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + sep + block)
    return True


def setup(
    client: Client, *, project: Path | None = None, home: Path | None = None, url: str = MCP_URL
) -> SetupResult:
    path = config_path(client, project=project, home=home)
    if client == "codex":
        changed = _merge_codex(path, url)
    elif client == "cursor":
        changed = _merge_json(path, "mcpServers", server_entry(client, url), {})
    else:
        jsonc = path.with_suffix(".jsonc")
        if jsonc.exists() and not path.exists():
            raise SetupError(
                f'{jsonc} has comments, so it was left alone. Add this under "mcp": '
                f'"promptli": {json.dumps(server_entry(client, url))}'
            )
        changed = _merge_json(
            path, "mcp", server_entry(client, url), {"$schema": "https://opencode.ai/config.json"}
        )
    return SetupResult(path, changed, NEXT_STEP[client])
