"""Every integration's quickstart is at most 15 lines and both sends an email and places a call."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
READMES = sorted(
    [*ROOT.glob("integrations/*/README.md"), ROOT / "sdk" / "go" / "README.md"],
)


def quickstart(readme: Path) -> str:
    text = readme.read_text()
    section = text.split("## Quickstart", 1)[1]
    match = re.search(r"```[a-z]*\n(.*?)```", section, re.DOTALL)
    assert match, f"{readme}: no code block under ## Quickstart"
    return match.group(1)


def test_all_integrations_present() -> None:
    names = {p.parent.name for p in READMES}
    assert {
        "openai-agents",
        "langchain",
        "claude-agent-sdk",
        "vercel-ai",
        "codex",
        "cursor",
        "opencode",
        "go",
    } <= names


@pytest.mark.parametrize("readme", READMES, ids=lambda p: p.parent.name)
def test_quickstart_is_short_and_sends_email_and_places_a_call(readme: Path) -> None:
    code = quickstart(readme)
    lines = code.rstrip("\n").split("\n")
    assert len(lines) <= 15, f"{readme.parent.name}: {len(lines)} lines"
    assert "jane@example.com" in code, "sends an email"
    assert re.search(r"[Ee]mail", code)
    assert re.search(r"call \+1416555|PlaceCall|place_call", code), "places a call"
    assert not re.search(r"psk_(live|test)_[A-Za-z0-9]", code), "no keys in quickstarts"
