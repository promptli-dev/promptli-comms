# langchain-promptli

Promptli Comms tools for [LangChain](https://python.langchain.com/) and LangGraph: your agent gets its own email
address and phone number, and can send email, send texts and place phone calls.

## Quickstart

```python
# pip install langchain-promptli langchain langchain-openai   (then `promptli login` once)
from langchain.agents import create_agent
from langchain_promptli import PromptliToolkit

agent = create_agent("openai:gpt-5", tools=PromptliToolkit("glow").get_tools())
result = agent.invoke(
    {
        "messages": [
            (
                "user",
                "Email jane@example.com that order #1042 is ready, then call +14165550123 to confirm pickup before 6pm.",
            )
        ]
    }
)
print(result["messages"][-1].content)
```

The tools work from sync (`invoke`) and async (`ainvoke`) agents. `place_call` runs on the Promptli cloud voice
assistant by default, so nothing else has to be running. With a `psk_test_` key nothing is delivered or billed.

## Options

`PromptliToolkit(identity, client=None, include=None, kinds=None)`, or `promptli_tools(...)` for a plain list.

- `identity`: the agent's handle; leave it out with an agent-scoped login.
- `client`: an `AsyncPromptli` for these tools only. Default: `PROMPTLI_API_KEY`, else the `promptli login` login.
- `include=["send_email", "place_call"]` or `kinds=["read"]` to limit the tools.

Tools that reach a person (`send_email`, `reply_email`, `send_text`, `place_call`) carry the tag `send` and
`metadata={"promptli_kind": "send"}`, so a LangGraph interrupt or human-in-the-loop middleware can ask before they
run. API errors come back as `{"error": {"code", "message", "retryable"}}` for the model to read.

## Tools

The same 11 tools as the hosted MCP server: `get_channel_status`, `send_email`, `reply_email`, `list_emails`,
`send_text`, `place_call`, `get_call`, `get_call_transcript`, `list_conversations`, `get_conversation`,
`lookup_contact`.
