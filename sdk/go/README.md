# Promptli Comms for Go

`go get github.com/promptli-dev/promptli-comms/sdk/go`

Email, texts and phone calls for AI agents, from Go. No dependencies beyond the standard library; Go 1.22+.

## Quickstart

```go
package main

import (
	"context"
	"fmt"

	promptli "github.com/promptli-dev/promptli-comms/sdk/go"
)

func main() {
	ctx, glow := context.Background(), promptli.New("").Identity("glow") // reads PROMPTLI_API_KEY
	glow.SendEmail(ctx, promptli.SendEmail{To: []string{"jane@example.com"}, Subject: "Order ready", Text: "Order #1042 is ready."})
	call, err := glow.PlaceCall(ctx, promptli.PlaceCall{To: "+14165550123", Reason: "Confirm pickup before 6pm", Mode: "hosted"})
	fmt.Println(call.ID, err)
}
```

`Mode: "hosted"` has the Promptli cloud voice assistant hold the conversation from `Reason` and `Context`, so
nothing else has to run. With a `psk_test_` key nothing is delivered or billed.

## What's in it

| | |
|---|---|
| `p.Identity("glow")` | `Get`, `ChannelStatus`, `SendEmail`, `Reply`, `Emails`, `SendText`, `Texts`, `PlaceCall`, `ListCalls`, `Conversations`, `Conversation` |
| `p.Calls` | `Get`, `Transcript`, `Hangup`, `Guide` (steer a live call) |
| `p.Whoami`, `p.Me` | The credential, and the identity of an agent-scoped token |
| `p.Do(ctx, method, path, query, body, &out)` | Any other route in the API reference |
| `promptli.VerifyWebhook(body, r.Header, []string{secret}, 0)` | Webhook signatures, with key rotation |

Every POST carries an `Idempotency-Key` (pass your own with `promptli.RequestOptions{IdempotencyKey: …}`), and the
same key is reused when 429, 5xx and network errors are retried, so a send is never applied twice. API errors are
`*promptli.Error` with the contract's `Code`; `promptli.IsCode(err, "recipient_opted_out")` checks one.

## Credentials

`promptli.New("")` reads `PROMPTLI_API_KEY`. A headless agent gets its own token with the device flow (your human
approves in the browser; nothing is pasted): https://promptli.com/comms/docs/connect. Device-flow access tokens
last an hour; refresh them with the refresh token, or use an API key from the console for a long-running service.

## Matching the contract

The SDK is written by hand against `spec/openapi.json` (synced from the server's `contracts/`).
`contract_test.go` fails if it drifts: every route the client calls must exist with that method and those request
and response schemas, request fields must be defined by the contract, and response types must have every required
field. The webhook test uses the same signing vectors as the server and the other SDKs.

```bash
go vet ./... && go test ./...
```

Releases are tags of the form `sdk/go/v0.1.0`.
