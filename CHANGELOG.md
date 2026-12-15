# Changelog

SDKs, CLI, gateway and integrations for Promptli Comms. Newest first. The docs site renders this page at
https://promptli.com/comms/docs/changelog.

## Unreleased (promptli 0.2.5, @promptli-npm/sdk 0.1.5, integrations 0.1.0, Go 0.1.0)

### Added
- **Framework integrations**, each with a quickstart of at most 15 lines that sends an email and places a call:
  `promptli-openai-agents` (OpenAI Agents SDK), `langchain-promptli` (LangChain and LangGraph),
  `promptli-claude-agent` (Claude Agent SDK, in-process MCP server) and `@promptli-npm/ai-sdk` (Vercel AI SDK).
  They share one tool catalog with the hosted MCP server (`integrations/tool-catalog.json`), map "send" tools to
  the framework's approval feature, use the tool-call id as the idempotency key, and return API errors to the
  model instead of raising.
- **Coding agents:** `promptli setup codex|cursor|opencode` adds the hosted MCP server to the agent's config
  without writing any key; the agent signs in with OAuth. Existing settings are kept.
- **Go SDK** (`github.com/promptli-dev/promptli-comms/sdk/go`): email, texts, calls, transcripts, conversations,
  webhooks, retries with idempotency keys. Contract tests keep it in line with `spec/openapi.json`.
- Python: `Promptli()` and `AsyncPromptli()` with no key use the login saved by `promptli login` (after
  `PROMPTLI_API_KEY`), so scripts need no pasted key.
- Python: `promptli.tools` (framework-neutral tools, `PromptliToolkit`). TypeScript: `promptliTools(client)`,
  `TOOL_SPECS`, `isToolError`.

## 2026-11-28 (gateway 0.2.4)
- Call forwarding: an agent can add the owner to a forwarded call (`call.escalate` over Agent Link).

## 2026-11-19 (promptli 0.2.3, @promptli-npm/sdk 0.1.4)
- Both SDKs accept the `premium_mini` call tier (Realtime mini).
- MCP Registry entry `com.promptli/comms` gets the new icon (0.1.1).

## 2026-11-18 (gateway 0.2.2)
- Gateway: one session per person across email, texts and calls; each turn is framed for its own channel.
- `server.json` for the official MCP Registry.

## 2026-11-04 (promptli 0.2.1, @promptli-npm/sdk 0.1.3)
- Voices for both engines, demo clips (`promptli call voices --play`), and the engine choice
  (`promptli call voice --engine realtime-mini`).

## 2026-10-27 (promptli 0.2.0, @promptli-npm/sdk 0.1.2)
- Browser login for the CLI and gateway: `promptli login`, nothing to copy or paste; it refreshes itself.
- TypeScript SDK published as `@promptli-npm/sdk` with trusted publishing, as Node-compatible ESM.

## 2026-10-26
- Tag-driven releases with trusted publishing; PyPI metadata and `py.typed`.
- Gateway autostart on Linux (systemd `--user`) as well as macOS.
- Scheduled calls and texts in both SDKs; the first TypeScript SDK.

## 2026-10-25
- Supervise hosted calls from any runtime: brief, facts, answer, say, take over and hand back.
- Call usage in minutes (`promptli usage`).

## 2026-10-23
- First release: Python SDK and CLI, Agent Link client, webhooks, `promptli-gateway`, voice calls and live
  call guidance.
