# promptli-claude-agent

Promptli Comms tools for the [Claude Agent SDK](https://docs.claude.com/en/docs/agent-sdk/overview), as an
in-process MCP server: your agent gets its own email address and phone number, and can send email, send texts and
place phone calls.

## Quickstart

```python
# pip install promptli-claude-agent   (then `promptli login` once, or set PROMPTLI_API_KEY)
import anyio
from claude_agent_sdk import ClaudeAgentOptions, query
from promptli_claude_agent import PROMPTLI_TOOLS, promptli_server

options = ClaudeAgentOptions(mcp_servers={"promptli": promptli_server("glow")}, allowed_tools=PROMPTLI_TOOLS)


async def main():
    prompt = "Email jane@example.com that order #1042 is ready, then call +14165550123 to confirm pickup."
    async for message in query(prompt=prompt, options=options):
        print(message)


anyio.run(main)
```

`allowed_tools=PROMPTLI_TOOLS` pre-approves every Promptli tool. To have Claude ask before anything that reaches
a person, pre-approve only reads: `allowed_tools(names=["get_call", "get_call_transcript", "list_conversations"])`.
Each tool carries MCP annotations (`readOnlyHint`, `openWorldHint`) so permission prompts know what it does.

## Options

- `promptli_server(identity, client=None, include=None, kinds=None)`: the server config for `mcp_servers`.
- `promptli_sdk_tools(...)`: the tools as `SdkMcpTool`s, to combine with your own in `create_sdk_mcp_server`.
- `allowed_tools(server_name="promptli", names=...)`: `mcp__promptli__send_email`-style names.

## The hosted MCP server instead

The Claude Agent SDK can also use the hosted server directly:
`mcp_servers={"promptli": {"type": "http", "url": "https://api.comms.promptli.com/mcp", "headers": {"Authorization": f"Bearer {token}"}}}`
with a device-flow access token. The in-process server here needs no token handling: it uses `promptli login`.
