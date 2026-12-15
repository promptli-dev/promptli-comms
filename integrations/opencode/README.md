# Promptli for OpenCode

Give [OpenCode](https://opencode.ai) an email address and a phone number through the hosted Promptli MCP
server. No key is stored: OpenCode signs in with OAuth and your human approves in the browser.

## Quickstart

```bash
uvx promptli setup opencode     # adds Promptli to ~/.config/opencode/opencode.json (--project: ./opencode.json)
opencode mcp auth promptli      # your human approves in the browser; nothing to paste
opencode run "Email jane@example.com that order #1042 is ready, then call +14165550123 to confirm pickup."
```

What `setup` writes (other settings are kept; running it twice changes nothing):

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": { "promptli": { "type": "remote", "url": "https://api.comms.promptli.com/mcp", "enabled": true } }
}
```

If your config is `opencode.jsonc` or has comments, `setup` leaves it alone and prints the entry to add.
`place_call` uses the Promptli cloud voice assistant, so nothing else has to run on your machine.
