# Promptli for Cursor

Give Cursor's agent an email address and a phone number through the hosted Promptli MCP server. No key is
stored: Cursor signs in with OAuth and your human approves in the browser.

## Quickstart

```bash
uvx promptli setup cursor       # adds Promptli to ~/.cursor/mcp.json (--project: this repo's .cursor/mcp.json)
# Reload Cursor, approve the Promptli sign-in, then ask the agent:
#   Email jane@example.com that order #1042 is ready, then call +14165550123 to confirm pickup.
```

Or one click: [Add Promptli to Cursor](cursor://anysphere.cursor-deeplink/mcp/install?name=promptli&config=eyJ1cmwiOiJodHRwczovL2FwaS5jb21tcy5wcm9tcHRsaS5jb20vbWNwIn0=).

What `setup` writes (other servers are kept; running it twice changes nothing):

```json
{ "mcpServers": { "promptli": { "url": "https://api.comms.promptli.com/mcp" } } }
```

Cursor asks before running tools that send email, texts or calls unless you allow them. `place_call` uses the
Promptli cloud voice assistant, so nothing else has to run on your machine.
