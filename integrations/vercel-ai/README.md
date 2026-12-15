# @promptli-npm/ai-sdk

Promptli Comms tools for the [Vercel AI SDK](https://ai-sdk.dev) (v6 and later): your agent gets its own email
address and phone number, and can send email, send texts and place phone calls.

## Quickstart

```ts
// npm install @promptli-npm/ai-sdk ai @ai-sdk/openai   (PROMPTLI_API_KEY in the environment)
import { openai } from "@ai-sdk/openai";
import { promptliTools } from "@promptli-npm/ai-sdk";
import { generateText, stepCountIs } from "ai";

const { text } = await generateText({
  model: openai("gpt-5"),
  tools: promptliTools({ identity: "glow" }),
  stopWhen: stepCountIs(5),
  prompt: "Email jane@example.com that order #1042 is ready, then call +14165550123 to confirm pickup.",
});
console.log(text);
```

Works the same with `streamText` and the `Agent` class. `place_call` runs on the Promptli cloud voice assistant
by default, so nothing else has to be running. With a `psk_test_` key nothing is delivered or billed.

## Options

```ts
promptliTools({
  identity: "glow",          // leave out with an agent-scoped token: looked up with GET /v1/identities/self
  client: new Promptli({ apiKey }), // or apiKey / baseUrl; default reads PROMPTLI_API_KEY
  include: ["send_email", "place_call"],
  kinds: ["read"],           // read | send | write
  approveSends: true,        // needsApproval on send_email, reply_email, send_text and place_call
});
```

The tool-call id is sent as the `Idempotency-Key`, so a retried step never sends twice. API errors come back as
`{ error: { code, message, retryable } }` for the model to read; `isToolError(result)` checks for one.

The framework-free tools (`promptliTools(client)` with `execute(args)`) are in `@promptli-npm/sdk`, for any other
TypeScript agent framework.

## Development

```bash
(cd ../../sdk/typescript && pnpm install && pnpm build)   # the tests use the SDK from this repo
pnpm install && pnpm typecheck && pnpm test
```
