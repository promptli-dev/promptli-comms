# promptli-comms

SDKs, CLI and the agent-plugin gateway for **Promptli Comms**: email, SMS and phone calls for AI agents.

| Path | What |
|---|---|
| `sdk/python` | `pip install promptli`: async-first client (`AsyncPromptli`) + sync `Promptli`, typed models, webhook verification, Agent Link client, `promptli` CLI |
| `gateway` | `promptli-gateway`: runtime-agnostic plugin core (Agent Link → per-contact agent sessions, setup/bootstrap/doctor, autostart) |
| `spec` | Synced from the server's `contracts/` (OpenAPI, errors, Agent Link protocol, signing vectors); never edit by hand |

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

with Promptli() as p:  # PROMPTLI_API_KEY from the environment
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
In code, `AsyncPromptli(credential_auth(path))` uses a saved login.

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

Latency: `promptli call latency call_…` prints each reply's timing waterfall (speech to text, the agent's first
token, text to speech, network). It is measured on every call; `p.calls.latency(call_id)` returns it, and
`p.calls.latency_otlp(call_id)` returns it as OpenTelemetry traces.

## Test your agent in CI

`promptli test` sends synthetic customers at your agent: they call, text, email and WhatsApp it, and each
scenario checks the replies, the outcome, the latency and that the agent says it's an AI. With a test key
(`psk_test_…`) the run goes through Promptli's sandbox: no phone network and no cost, and your real agent
answers over Agent Link. Live keys run from Promptli's numbers over the phone network (100 scenario runs a
month included). The scenarios run in parallel, so 10 of them usually finish in well under 2 minutes.

```bash
promptli test examples/promptli-test.yml --junit promptli-test.xml   # exits 1 if a scenario fails
```

See [examples/promptli-test.yml](examples/promptli-test.yml) for the file format. In GitHub Actions:

```yaml
name: Agent tests
on: [pull_request]
jobs:
  promptli-test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: promptli-dev/promptli-comms/actions/test@main
        with:
          scenarios: tests/promptli-test.yml
          api-key: ${{ secrets.PROMPTLI_TEST_KEY }}  # a psk_test_ key: no cost
```

The action writes a JUnit report (`promptli-test.xml`) and a table in the job summary.

## Development
```bash
uv sync
./scripts/generate_models.sh        # after syncing spec/
uv run pytest                       # unit + conformance
PROMPTLI_API_KEY=psk_test_… PROMPTLI_BASE_URL=http://localhost:8000 uv run pytest -m live tests/live
```
