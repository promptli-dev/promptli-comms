"""langchain_promptli against a mocked Promptli API."""

from __future__ import annotations

import json

import httpx
import respx
from langchain_core.messages import ToolMessage
from langchain_core.tools import BaseTool

from langchain_promptli import PromptliToolkit, promptli_tools
from promptli import AsyncPromptli
from promptli.tools import TOOL_NAMES

BASE = "https://api.test.invalid"
KEY = "psk_test_abcdefghijkl_" + "a" * 43


def client() -> AsyncPromptli:
    return AsyncPromptli(KEY, base_url=BASE, max_retries=0)


def by_name(tools: list[BaseTool]) -> dict[str, BaseTool]:
    return {t.name: t for t in tools}


@respx.mock
def test_send_email_and_place_call_sync() -> None:
    email = respx.post(f"{BASE}/v1/identities/glow/mail/messages").mock(
        return_value=httpx.Response(201, json={"id": "msg_1"})
    )
    call = respx.post(f"{BASE}/v1/identities/glow/calls").mock(
        return_value=httpx.Response(201, json={"id": "call_1"})
    )
    tools = by_name(PromptliToolkit("glow", client=client()).get_tools())
    assert list(tools) == list(TOOL_NAMES)
    out = tools["send_email"].invoke(
        {"to": ["jane@example.com"], "subject": "Order ready", "text": "After 3pm."}
    )
    assert json.loads(out) == {"id": "msg_1"}
    # As a model's tool call: LangChain wraps the result in a ToolMessage with the call id.
    msg = tools["place_call"].invoke(
        {
            "type": "tool_call",
            "id": "tc_1",
            "name": "place_call",
            "args": {"to": "+14165550123", "reason": "Pickup"},
        }
    )
    assert isinstance(msg, ToolMessage) and msg.tool_call_id == "tc_1"
    assert json.loads(msg.content) == {"id": "call_1"}  # pyright: ignore[reportArgumentType]
    assert json.loads(email.calls[0].request.content)["subject"] == "Order ready"
    assert json.loads(call.calls[0].request.content)["mode"] == "hosted"


@respx.mock
async def test_async_and_errors() -> None:
    respx.get(f"{BASE}/v1/calls/call_1/transcript").mock(
        return_value=httpx.Response(404, json={"error": {"code": "not_found", "message": "No such call."}})
    )
    tools = by_name(promptli_tools("glow", client=client(), include=["get_call_transcript"]))
    out = await tools["get_call_transcript"].ainvoke({"call_id": "call_1"})
    assert json.loads(out)["error"]["code"] == "not_found"


def test_schema_and_tags() -> None:
    tools = by_name(promptli_tools("glow", client=client()))
    schema = tools["place_call"].tool_call_schema
    assert isinstance(schema, dict) and schema["required"] == ["to", "reason"]
    assert tools["send_text"].tags == ["promptli", "send"]
    assert tools["get_call"].metadata == {"promptli_kind": "read"}
    assert [t.name for t in PromptliToolkit("glow", client=client(), kinds=["send"]).get_tools()] == [
        "send_email",
        "reply_email",
        "send_text",
        "place_call",
    ]
