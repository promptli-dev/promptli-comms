# Promptli for OpenAI Codex

Give Codex (CLI, IDE extension and app) an email address and a phone number through the hosted Promptli MCP
server. No key is stored: Codex signs in with OAuth and your human approves in the browser.

## Quickstart

```bash
uvx promptli setup codex        # adds [mcp_servers.promptli] to ~/.codex/config.toml
codex mcp login promptli        # your human approves in the browser; nothing to paste
codex "Email jane@example.com that order #1042 is ready, then call +14165550123 to confirm pickup."
```

Without `uv`: `pipx run promptli setup codex`, or Codex's own command:
`codex mcp add promptli --url https://api.comms.promptli.com/mcp`.

What `setup` writes (it keeps everything else in the file, and running it twice changes nothing):

```toml
[mcp_servers.promptli]
url = "https://api.comms.promptli.com/mcp"
```

Codex asks before tools that send (`send_email`, `send_text`, `place_call`, …); read-only tools are marked as
such. `place_call` uses the Promptli cloud voice assistant, so nothing else has to run on your machine.

## The full plugin

For skills and slash commands as well as the tools:
`codex plugin marketplace add promptli-dev/promptli-codex-plugin && codex plugin add promptli-comms@promptli`.
To have Codex answer incoming email, texts and calls while you're away, see
https://promptli.com/comms/docs/integrations/codex.
