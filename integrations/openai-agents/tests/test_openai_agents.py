"""promptli_openai_agents against a mocked Promptli API and a scripted model (no OpenAI calls)."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx
import respx
from agents import Agent, FunctionTool, Runner, set_tracing_disabled
from agents.items import ModelResponse
from agents.models.interface import Model
from agents.tool_context import ToolContext
from agents.usage import Usage
from openai.types.responses import ResponseFunctionToolCall, ResponseOutputMessage, ResponseOutputText

from promptli import AsyncPromptli
from promptli.tools import TOOL_NAMES
from promptli_openai_agents import promptli_tools

BASE = "https://api.test.invalid"
KEY = "psk_test_abcdefghijkl_" + "a" * 43
set_tracing_disabled(True)


def client() -> AsyncPromptli:
    return AsyncPromptli(KEY, base_url=BASE, max_retries=0)


class ScriptedModel(Model):
    """Asks for send_email and place_call, then answers. Stands in for a real model."""

    def __init__(self) -> None:
        self.turn = 0
        self.seen_tools: list[str] = []

    async def get_response(self, *args: Any, **kwargs: Any) -> ModelResponse:
        tools = kwargs.get("tools", args[3] if len(args) > 3 else [])
        self.seen_tools = [t.name for t in tools]
        self.turn += 1
        if self.turn == 1:
            output: list[Any] = [
                ResponseFunctionToolCall(
                    type="function_call",
                    call_id="tc_email",
                    name="send_email",
                    arguments=json.dumps(
                        {"to": ["jane@example.com"], "subject": "Order ready", "text": "Pick up after 3pm."}
                    ),
                ),
                ResponseFunctionToolCall(
                    type="function_call",
                    call_id="tc_call",
                    name="place_call",
                    arguments=json.dumps({"to": "+14165550123", "reason": "Confirm the pickup time"}),
                ),
            ]
        else:
            output = [
                ResponseOutputMessage(
                    id="m1",
                    type="message",
                    role="assistant",
                    status="completed",
                    content=[ResponseOutputText(type="output_text", text="Done.", annotations=[])],
                )
            ]
        return ModelResponse(output=output, usage=Usage(), response_id=None)

    def stream_response(self, *args: Any, **kwargs: Any) -> AsyncIterator[Any]:
        raise NotImplementedError


@respx.mock
async def test_agent_sends_an_email_and_places_a_call() -> None:
    email = respx.post(f"{BASE}/v1/identities/glow/mail/messages").mock(
        return_value=httpx.Response(201, json={"id": "msg_1", "status": "queued"})
    )
    call = respx.post(f"{BASE}/v1/identities/glow/calls").mock(
        return_value=httpx.Response(201, json={"id": "call_1", "status": "queued"})
    )
    model = ScriptedModel()
    agent = Agent(
        name="Ops", instructions="Run errands.", model=model, tools=promptli_tools("glow", client=client())
    )
    result = await Runner.run(agent, "Tell Jane her order is ready and call her.")
    assert result.final_output == "Done."
    assert model.seen_tools == list(TOOL_NAMES)
    assert json.loads(email.calls[0].request.content)["to"] == ["jane@example.com"]
    req = call.calls[0].request
    assert json.loads(req.content) == {
        "to": "+14165550123",
        "reason": "Confirm the pickup time",
        "mode": "hosted",
    }
    # The model's tool-call id is the idempotency key, so a replayed step never calls twice.
    assert req.headers["Idempotency-Key"] == "tool-place_call-tc_call"


@respx.mock
async def test_errors_are_returned_to_the_model() -> None:
    respx.post(f"{BASE}/v1/identities/glow/texts").mock(
        return_value=httpx.Response(402, json={"error": {"code": "spend_cap_reached", "message": "Cap hit."}})
    )
    (tool,) = promptli_tools("glow", client=client(), include=["send_text"])
    ctx = ToolContext(context=None, tool_name="send_text", tool_call_id="tc_1", tool_arguments="{}")
    out = await tool.on_invoke_tool(ctx, json.dumps({"to": "+14165550123", "body": "Hi"}))
    assert json.loads(out)["error"]["code"] == "spend_cap_reached"


def test_options() -> None:
    tools = promptli_tools("glow", client=client(), approve_sends=True)
    assert all(isinstance(t, FunctionTool) for t in tools)
    approval = {t.name: t.needs_approval for t in tools}
    assert approval["send_email"] is True and approval["place_call"] is True
    assert approval["get_call"] is False
    assert [t.name for t in promptli_tools("glow", client=client(), kinds=["read"])] == [
        "get_channel_status",
        "list_emails",
        "get_call",
        "get_call_transcript",
        "list_conversations",
        "get_conversation",
        "lookup_contact",
    ]
    assert tools[0].strict_json_schema is False
