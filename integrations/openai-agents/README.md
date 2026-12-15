# promptli-openai-agents

Promptli Comms tools for the [OpenAI Agents SDK](https://openai.github.io/openai-agents-python/): your agent
gets its own email address and phone number, and can send email, send texts and place phone calls.

## Quickstart

```python
# pip install promptli-openai-agents   (then `promptli login` once, or set PROMPTLI_API_KEY)
from agents import Agent, Runner
from promptli_openai_agents import promptli_tools

agent = Agent(
    name="Front desk",
    instructions="You handle customer follow-ups for Example Cannabis Co.",
    tools=promptli_tools("glow"),  # the agent's Promptli handle
)
result = Runner.run_sync(
    agent,
    "Email jane@example.com that order #1042 is ready, then call +14165550123 to confirm pickup before 6pm.",
)
print(result.final_output)
```

`place_call` runs on the Promptli cloud voice assistant by default (Hosted), so nothing else has to be running.
With a `psk_test_` key nothing is delivered: emails and calls are simulated, and nothing is billed.

## Options

| Argument | What it does |
|---|---|
| `identity` | The agent's handle. Leave it out with an agent-scoped login and it is looked up. |
| `client` | An `AsyncPromptli` for these tools only. Default: `PROMPTLI_API_KEY`, else the `promptli login` login. |
| `include=["send_email", "place_call"]` | Only these tools. |
| `kinds=["read"]` | Only tools that change nothing. Kinds: `read`, `send` (reaches a person or costs money), `write`. |
| `approve_sends=True` | Uses the SDK's tool approval: the run pauses before `send_email`, `reply_email`, `send_text` or `place_call` until your app approves. |

The model's tool-call id is sent as the `Idempotency-Key`, so a replayed step never sends twice. API errors come
back to the model as `{"error": {"code", "message", "retryable"}}` instead of raising.

## Tools

`get_channel_status`, `send_email`, `reply_email`, `list_emails`, `send_text`, `place_call`, `get_call`,
`get_call_transcript`, `list_conversations`, `get_conversation`, `lookup_contact`. They are the same tools as
the hosted MCP server, with the same names and schemas (`integrations/tool-catalog.json`).

## Connecting without a key

`promptli login` opens the browser; your human approves and the login refreshes itself. Headless agents use
the device flow: see https://promptli.com/comms/docs/connect. Never ask a human to paste a key into a chat.
