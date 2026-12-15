"""promptli_claude_agent against a mocked Promptli API (no Claude calls)."""

from __future__ import annotations

import json

import httpx
import respx

from promptli import AsyncPromptli
from promptli.tools import TOOL_NAMES
from promptli_claude_agent import PROMPTLI_TOOLS, allowed_tools, promptli_sdk_tools, promptli_server

BASE = "https://api.test.invalid"
KEY = "psk_test_abcdefghijkl_" + "a" * 43


def client() -> AsyncPromptli:
    return AsyncPromptli(KEY, base_url=BASE, max_retries=0)


@respx.mock
async def test_send_email_and_place_call() -> None:
    email = respx.post(f"{BASE}/v1/identities/glow/mail/messages").mock(
        return_value=httpx.Response(201, json={"id": "msg_1"})
    )
    call = respx.post(f"{BASE}/v1/identities/glow/calls").mock(
        return_value=httpx.Response(
            422, json={"error": {"code": "invalid_phone_number", "message": "Bad number."}}
        )
    )
    tools = {t.name: t for t in promptli_sdk_tools("glow", client=client())}
    out = await tools["send_email"].handler({"to": ["jane@example.com"], "subject": "Hi", "text": "Ready."})
    assert out == {"content": [{"type": "text", "text": json.dumps({"id": "msg_1"})}]}
    out = await tools["place_call"].handler({"to": "+1416555", "reason": "Pickup"})
    assert out["is_error"] is True and "invalid_phone_number" in out["content"][0]["text"]
    assert email.called and call.called


def test_server_and_permissions() -> None:
    server = promptli_server("glow", client=client())
    assert server["type"] == "sdk" and server["name"] == "promptli"
    assert PROMPTLI_TOOLS == [f"mcp__promptli__{n}" for n in TOOL_NAMES]
    assert allowed_tools("comms", ["get_call"]) == ["mcp__comms__get_call"]
    tools = {t.name: t for t in promptli_sdk_tools("glow", client=client())}
    read, send = tools["get_call"].annotations, tools["place_call"].annotations
    assert read is not None and send is not None
    assert read.model_dump(by_alias=True)["readOnlyHint"] is True
    assert send.model_dump(by_alias=True, exclude_none=True) == {
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    }
    assert tools["place_call"].input_schema["required"] == ["to", "reason"]
