# Promptli Comms integrations

First-party packages that give an agent framework or coding agent Promptli's email, texts and phone calls. Each
has a quickstart of at most 15 lines that sends an email and places a call (`tests/test_quickstarts.py` checks).

| Framework | Package | Folder |
|---|---|---|
| OpenAI Agents SDK (Python) | `pip install promptli-openai-agents` | [openai-agents](openai-agents) |
| LangChain / LangGraph (Python) | `pip install langchain-promptli` | [langchain](langchain) |
| Claude Agent SDK (Python) | `pip install promptli-claude-agent` | [claude-agent-sdk](claude-agent-sdk) |
| Vercel AI SDK (TypeScript) | `npm install @promptli-npm/ai-sdk` | [vercel-ai](vercel-ai) |
| OpenAI Codex | `uvx promptli setup codex` | [codex](codex) |
| Cursor | `uvx promptli setup cursor` | [cursor](cursor) |
| OpenCode | `uvx promptli setup opencode` | [opencode](opencode) |
| Go | `go get github.com/promptli-dev/promptli-comms/sdk/go` | [../sdk/go](../sdk/go) |

## One tool catalog

The framework packages expose the same 11 tools as the hosted MCP server (`https://api.comms.promptli.com/mcp`),
with the same names, descriptions and input schemas. `tool-catalog.json` is the shared copy, written from
`promptli.tools` by `scripts/dump_tool_catalog.py`. The Python tests (`sdk/python/tests/test_tools.py`) and the
TypeScript tests (`sdk/typescript/test/tools.test.ts`) both fail if their catalog differs from it, and both check
that every tool's route is in `spec/openapi.json`.

What every package does the same way:

- **No pasted keys.** Python packages use `PROMPTLI_API_KEY` or the login saved by `promptli login` (your human
  approves in the browser). Headless agents use the device flow. Coding agents sign in with OAuth.
- **Calls run in the cloud.** `place_call` defaults to the Promptli voice assistant (Hosted), so no local voice
  service is needed.
- **Sends happen once.** The framework's tool-call id becomes the `Idempotency-Key`.
- **Errors go to the model.** An API error returns `{"error": {"code", "message", "retryable"}}` instead of
  crashing the run.
- **Approval before sends.** Each tool has a kind (`read`, `send`, `write`); the packages map `send` to the
  framework's approval feature (`approve_sends`, `approveSends`, MCP annotations, LangChain tags).
- **Test mode.** With a `psk_test_` key nothing is delivered or billed.

## Development

```bash
uv sync --group integrations && uv run pytest integrations tests/test_quickstarts.py
(cd sdk/typescript && pnpm install && pnpm build) && (cd integrations/vercel-ai && pnpm install && pnpm test)
(cd sdk/go && go test ./...)
```
