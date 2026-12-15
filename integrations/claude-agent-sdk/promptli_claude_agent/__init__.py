"""Promptli Comms tools for the Claude Agent SDK, as an in-process MCP server.

    from claude_agent_sdk import ClaudeAgentOptions, query
    from promptli_claude_agent import PROMPTLI_TOOLS, promptli_server

    options = ClaudeAgentOptions(
        mcp_servers={"promptli": promptli_server("glow")}, allowed_tools=PROMPTLI_TOOLS
    )
    async for message in query(prompt="Email jane@example.com, then call +14165550123.", options=options): ...

Tool annotations say which tools only read, so Claude can run those without asking and asks before a send
unless you pre-approve them with `allowed_tools`.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any

from claude_agent_sdk import SdkMcpTool, create_sdk_mcp_server, tool
from claude_agent_sdk.types import McpSdkServerConfig
from mcp.types import ToolAnnotations

from promptli import AsyncPromptli
from promptli.tools import TOOL_NAMES, Kind, PromptliToolkit, ToolSpec, is_error

__version__ = "0.1.0"
__all__ = ["PROMPTLI_TOOLS", "PromptliToolkit", "allowed_tools", "promptli_sdk_tools", "promptli_server"]

SERVER_NAME = "promptli"


def allowed_tools(server_name: str = SERVER_NAME, names: Iterable[str] = TOOL_NAMES) -> list[str]:
    """Claude Agent SDK tool names (`mcp__promptli__send_email`, …) for `allowed_tools`."""
    return [f"mcp__{server_name}__{n}" for n in names]


PROMPTLI_TOOLS: list[str] = allowed_tools()
"""Every Promptli tool, pre-approved. Use allowed_tools(names=[...]) to pre-approve fewer."""


def _annotations(kind: Kind) -> ToolAnnotations:
    # By alias, so it works with both mcp 1.x (camelCase fields) and 2.x (snake_case fields).
    return ToolAnnotations.model_validate(
        {
            "readOnlyHint": kind == "read",
            "destructiveHint": False,
            "idempotentHint": kind == "read",
            "openWorldHint": kind == "send",
        }
    )


def _sdk_tool(toolkit: PromptliToolkit, spec: ToolSpec) -> SdkMcpTool[Any]:
    @tool(spec.name, spec.description, spec.parameters, annotations=_annotations(spec.kind))
    async def handler(args: dict[str, Any]) -> dict[str, Any]:
        result = await toolkit.arun_json(spec.name, args)
        out: dict[str, Any] = {"content": [{"type": "text", "text": result}]}
        if is_error(json.loads(result)):
            out["is_error"] = True
        return out

    return handler


def promptli_sdk_tools(
    identity: str | None = None,
    *,
    client: AsyncPromptli | None = None,
    include: Iterable[str] | None = None,
    kinds: Iterable[Kind] | None = None,
) -> list[SdkMcpTool[Any]]:
    """The tools as `SdkMcpTool`s, to combine with your own in `create_sdk_mcp_server`."""
    tk = PromptliToolkit(
        identity, client=client, include=include, kinds=kinds, user_agent="promptli-claude-agent"
    )
    return [_sdk_tool(tk, spec) for spec in tk.specs]


def promptli_server(
    identity: str | None = None,
    *,
    client: AsyncPromptli | None = None,
    include: Iterable[str] | None = None,
    kinds: Iterable[Kind] | None = None,
) -> McpSdkServerConfig:
    """An in-process MCP server for `ClaudeAgentOptions(mcp_servers={"promptli": ...})`.

    identity: the agent's handle (e.g. "glow"); leave it out with an agent-scoped login.
    client: an `AsyncPromptli` for these tools only. Default: PROMPTLI_API_KEY, else `promptli login`.
    """
    tools = promptli_sdk_tools(identity, client=client, include=include, kinds=kinds)
    return create_sdk_mcp_server(name=SERVER_NAME, version=__version__, tools=tools)
