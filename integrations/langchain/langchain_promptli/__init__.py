"""Promptli Comms tools for LangChain and LangGraph.

from langchain.agents import create_agent
from langchain_promptli import PromptliToolkit

agent = create_agent("openai:gpt-5", tools=PromptliToolkit("glow").get_tools())
agent.invoke({"messages": [("user", "Email jane@example.com that her order is ready, then call her.")]})
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from langchain_core.tools import BaseTool, BaseToolkit, StructuredTool
from pydantic import ConfigDict, Field

from promptli import AsyncPromptli
from promptli.tools import Kind, ToolSpec
from promptli.tools import PromptliToolkit as _Runner

__version__ = "0.1.0"
__all__ = ["PromptliToolkit", "promptli_tools"]


def _structured_tool(runner: _Runner, spec: ToolSpec) -> StructuredTool:
    def run(**kwargs: Any) -> str:
        return runner.run_json(spec.name, kwargs)

    async def arun(**kwargs: Any) -> str:
        return await runner.arun_json(spec.name, kwargs)

    return StructuredTool.from_function(
        func=run,
        coroutine=arun,
        name=spec.name,
        description=spec.description,
        args_schema=spec.parameters,
        metadata={"promptli_kind": spec.kind},
        tags=["promptli", spec.kind],
    )


def promptli_tools(
    identity: str | None = None,
    *,
    client: AsyncPromptli | None = None,
    include: Iterable[str] | None = None,
    kinds: Iterable[Kind] | None = None,
) -> list[BaseTool]:
    """Promptli tools for any LangChain or LangGraph agent (sync and async).

    Tools that reach a person carry the tag "send" and metadata promptli_kind="send", so a LangGraph
    interrupt or middleware can ask the human before they run.
    """
    runner = _Runner(identity, client=client, include=include, kinds=kinds, user_agent="langchain-promptli")
    return [_structured_tool(runner, spec) for spec in runner.specs]


class PromptliToolkit(BaseToolkit):
    """`PromptliToolkit("glow").get_tools()`; same options as `promptli_tools`."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    tools: list[BaseTool] = Field(default_factory=lambda: list[BaseTool]())

    def __init__(
        self,
        identity: str | None = None,
        *,
        client: AsyncPromptli | None = None,
        include: Iterable[str] | None = None,
        kinds: Iterable[Kind] | None = None,
    ) -> None:
        super().__init__()
        self.tools = promptli_tools(identity, client=client, include=include, kinds=kinds)

    def get_tools(self) -> list[BaseTool]:
        return list(self.tools)
