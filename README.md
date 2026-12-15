# promptli-comms

SDKs, CLI and the agent-plugin gateway for **Promptli Comms**: email, SMS and phone calls for AI agents.

| Path | What |
|---|---|
| `sdk/python` | `pip install promptli`: async-first client (`AsyncPromptli`) + sync `Promptli`, typed models, webhook verification, Agent Link client, `promptli` CLI |
| `gateway` | `promptli-gateway`: runtime-agnostic plugin core (Agent Link → per-contact agent sessions, setup/bootstrap/doctor, autostart) |
| `sdk/typescript` | `npm install @promptli-npm/sdk`: the TypeScript / JavaScript client |
| `sdk/go` | `go get github.com/promptli-dev/promptli-comms/sdk/go`: the Go client |
| `integrations` | OpenAI Agents SDK, LangChain, Claude Agent SDK, Vercel AI SDK, Codex, Cursor and OpenCode ([index](integrations/README.md)) |
| `spec` | Synced from the server's `contracts/` (OpenAPI, errors, Agent Link protocol, signing vectors); never edit by hand |

Docs: https://promptli.com/comms/docs (every page also as Markdown, plus `llms.txt`). Changes: [CHANGELOG.md](CHANGELOG.md).

## Agent frameworks and coding agents

| | |
|---|---|
| OpenAI Agents SDK | `pip install promptli-openai-agents` → `Agent(tools=promptli_tools("glow"))` |
| LangChain / LangGraph | `pip install langchain-promptli` → `create_agent(model, tools=PromptliToolkit("glow").get_tools())` |
| Claude Agent SDK | `pip install promptli-claude-agent` → `ClaudeAgentOptions(mcp_servers={"promptli": promptli_server("glow")})` |
| Vercel AI SDK | `npm install @promptli-npm/ai-sdk` → `generateText({ tools: promptliTools({ identity: "glow" }) })` |
| Codex, Cursor, OpenCode | `uvx promptli setup codex` (or `cursor`, `opencode`): adds the hosted MCP server; the agent signs in with OAuth |

All of them expose the same tools as the hosted MCP server. Quickstarts that send an email and place a call are
in each folder's README.

## Hosted MCP server

Any MCP client can use an agent's email, texts and calls through the hosted server at
`https://api.comms.promptli.com/mcp` (Streamable HTTP, OAuth sign-in, no API key to paste). In Claude Code:

```bash
claude mcp add --transport http promptli https://api.comms.promptli.com/mcp
```

Its official MCP Registry entry, `com.promptli/comms`, is defined in [`server.json`](server.json).

## Quick start
```python
from promptli import Promptli

with Promptli() as p:  # the `promptli login` login, or PROMPTLI_API_KEY
    glow = p.identity("glow")
    glow.send_email("jane@example.com", "Your booking", text="Confirmed for 3pm")
    glow.provision_phone_number(region="NY")
    glow.send_text("+15551234567", "Reminder: 3pm tomorrow")
```

```python
import asyncio
from promptli import AsyncPromptli


async def main():
    async with AsyncPromptli() as p:
        async with p.identity("glow").link(instance="laptop") as link:  # outbound WebSocket, no public URL
            async for event in link:
                print(event["type"], event["data"])
                await link.ack(event)


asyncio.run(main())
```

Log in: `promptli login` opens your browser, where you pick or create an agent (add `--number` to get it a
phone number, `--no-browser` on SSH). Nothing to copy or paste; the login refreshes itself and can be revoked
under **API keys → Connected apps**. `promptli login --api-key` still works, and so does `PROMPTLI_API_KEY`.
In code, `Promptli()` and `AsyncPromptli()` use that saved login when no key is given.

CLI: `promptli login`, `promptli logout`, `promptli whoami`, `promptli email send -i glow --to jane@example.com --subject Hi --text Hello`,
`promptli text send -i glow --to +15551234567 --text Hi`, `promptli events tail -i glow`, `promptli doctor -i glow`.

Voices and engines: `promptli call voices --provider openai` lists the voices for the Realtime engines, and
`promptli call voices --play cedar` plays a demo clip. `promptli call voice -i glow --engine realtime-mini
--realtime-voice cedar` picks the engine and voice for the Promptli assistant:

| Engine | Price | Voices |
|---|---|---|
| Realtime (default) | $0.25/min | OpenAI |
| Realtime mini | $0.15/min | OpenAI |
| cascaded | $0.10/min | Cartesia |

Webhooks: `from promptli import verify_webhook` → `verify_webhook(raw_body, headers, "whsec_…")`.

Agent tools: `promptli.tools.PromptliToolkit("glow")` runs the same tools as the hosted MCP server
(`send_email`, `place_call`, `get_call_transcript`, …) from any framework. Ready-made packages:
`promptli-openai-agents`, `langchain-promptli`, `promptli-claude-agent` and, for TypeScript, `@promptli-npm/ai-sdk`.
Coding agents: `promptli setup codex` (or `cursor`, `opencode`) adds the hosted MCP server to their config.
Docs: https://promptli.com/comms/docs

## Development
```bash
uv sync
./scripts/generate_models.sh        # after syncing spec/
uv run pytest                       # unit + conformance
uv sync --group integrations && uv run pytest integrations   # framework packages
uv run python scripts/dump_tool_catalog.py                   # after changing promptli/tools.py
PROMPTLI_API_KEY=psk_test_… PROMPTLI_BASE_URL=http://localhost:8000 uv run pytest -m live tests/live
```
