"""Promptli Comms tools for the OpenAI Agents SDK.

from agents import Agent, Runner
from promptli_openai_agents import promptli_tools

agent = Agent(name="Ops", instructions="You run the store's errands.", tools=promptli_tools("glow"))
Runner.run_sync(agent, "Email jane@example.com that her order is ready, then call +14165550123 to confirm.")
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any

from agents import FunctionTool, RunContextWrapper
from agents.tool_context import ToolContext

from promptli import AsyncPromptli
from promptli.tools import Kind, PromptliToolkit, ToolSpec

__version__ = "0.1.0"
__all__ = ["PromptliToolkit", "promptli_tools"]


def _function_tool(toolkit: PromptliToolkit, spec: ToolSpec, needs_approval: bool) -> FunctionTool:
    # Annotated as ToolContext so the SDK passes the tool-call id (it trims a plain RunContextWrapper).
    async def invoke(ctx: ToolContext[Any] | RunContextWrapper[Any], raw: str) -> str:
        args: dict[str, Any] = json.loads(raw) if raw else {}
        call_id = ctx.tool_call_id if isinstance(ctx, ToolContext) else None
        return await toolkit.arun_json(spec.name, args, call_id=call_id)

    return FunctionTool(
        name=spec.name,
        description=spec.description,
        params_json_schema=spec.parameters,
        on_invoke_tool=invoke,
        # Optional fields are left out rather than sent as null, so the schema is not "strict".
        strict_json_schema=False,
        needs_approval=needs_approval and spec.kind == "send",
    )


def promptli_tools(
    identity: str | None = None,
    *,
    client: AsyncPromptli | None = None,
    include: Iterable[str] | None = None,
    kinds: Iterable[Kind] | None = None,
    approve_sends: bool = False,
    toolkit: PromptliToolkit | None = None,
) -> list[FunctionTool]:
    """Promptli tools for an `agents.Agent`.

    identity: the agent's handle (e.g. "glow"); leave it out with an agent-scoped login.
    client: an `AsyncPromptli` for these tools only. Default: PROMPTLI_API_KEY, else `promptli login`.
    include / kinds: limit the tools, e.g. kinds=["read"].
    approve_sends: pause the run for a human decision (the SDK's tool approval) before anything that
        reaches a person: send_email, reply_email, send_text and place_call.
    """
    tk = toolkit or PromptliToolkit(
        identity, client=client, include=include, kinds=kinds, user_agent="promptli-openai-agents"
    )
    return [_function_tool(tk, spec, approve_sends) for spec in tk.specs]
