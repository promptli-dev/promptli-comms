package promptli_test

import (
	"context"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"

	promptli "github.com/promptli-dev/promptli-comms/sdk/go"
)

const key = "psk_test_abcdefghijkl_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"

type seen struct {
	Method, Path, Query, Key, Auth string
	Body                           map[string]any
}

// mockAPI answers with the given status/body per "METHOD /path" and records every request.
func mockAPI(t *testing.T, routes map[string][]response) (*promptli.Client, *[]seen) {
	t.Helper()
	var mu sync.Mutex
	var log []seen
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		mu.Lock()
		defer mu.Unlock()
		raw, _ := io.ReadAll(r.Body)
		s := seen{Method: r.Method, Path: r.URL.EscapedPath(), Query: r.URL.RawQuery, Key: r.Header.Get("Idempotency-Key"), Auth: r.Header.Get("Authorization")}
		if len(raw) > 0 {
			_ = json.Unmarshal(raw, &s.Body)
		}
		log = append(log, s)
		k := r.Method + " " + r.URL.EscapedPath()
		queue := routes[k]
		if len(queue) == 0 {
			t.Errorf("unexpected request %s", k)
			w.WriteHeader(500)
			return
		}
		res := queue[0]
		if len(queue) > 1 {
			routes[k] = queue[1:]
		}
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(res.status)
		_, _ = w.Write([]byte(res.body))
	}))
	t.Cleanup(srv.Close)
	return promptli.New(key, promptli.WithBaseURL(srv.URL), promptli.WithMaxRetries(2)), &log
}

type response struct {
	status int
	body   string
}

func TestSendEmailAndPlaceCall(t *testing.T) {
	p, log := mockAPI(t, map[string][]response{
		"POST /v1/identities/glow/mail/messages": {{201, `{"id":"msg_1","status":"queued","to":["jane@example.com"]}`}},
		"POST /v1/identities/glow/calls":         {{201, `{"id":"call_1","status":"queued","mode":"hosted","to":"+14165550123"}`}},
	})
	ctx := context.Background()
	glow := p.Identity("glow")
	msg, err := glow.SendEmail(ctx, promptli.SendEmail{To: []string{"jane@example.com"}, Subject: "Order ready", Text: "After 3pm."})
	if err != nil || msg.ID != "msg_1" || msg.Status != "queued" {
		t.Fatalf("SendEmail = %+v, %v", msg, err)
	}
	call, err := glow.PlaceCall(ctx, promptli.PlaceCall{To: "+14165550123", Reason: "Confirm pickup", Mode: "hosted"}, promptli.RequestOptions{IdempotencyKey: "order-42"})
	if err != nil || call.ID != "call_1" || call.Mode != "hosted" {
		t.Fatalf("PlaceCall = %+v, %v", call, err)
	}
	got := *log
	if got[0].Auth != "Bearer "+key || !strings.HasPrefix(got[0].Key, "sdk-") {
		t.Errorf("headers: %+v", got[0])
	}
	if want := map[string]any{"to": []any{"jane@example.com"}, "subject": "Order ready", "text": "After 3pm."}; !equalJSON(got[0].Body, want) {
		t.Errorf("email body %v", got[0].Body)
	}
	if want := map[string]any{"to": "+14165550123", "reason": "Confirm pickup", "mode": "hosted"}; !equalJSON(got[1].Body, want) {
		t.Errorf("call body %v", got[1].Body)
	}
	if got[1].Key != "order-42" {
		t.Errorf("idempotency key %q", got[1].Key)
	}
}

func TestRetriesReuseIdempotencyKeyThenTypedError(t *testing.T) {
	p, log := mockAPI(t, map[string][]response{
		"POST /v1/identities/glow/texts": {
			{503, `{"error":{"code":"provider_unavailable","message":"busy","retryable":true}}`},
			{400, `{"error":{"code":"recipient_opted_out","message":"They replied STOP.","request_id":"req_1"}}`},
		},
	})
	_, err := p.Identity("glow").SendText(context.Background(), promptli.SendText{To: "+14165550123", Body: "Hi"})
	if !promptli.IsCode(err, "recipient_opted_out") {
		t.Fatalf("err = %v", err)
	}
	var apiErr *promptli.Error
	if !asError(err, &apiErr) || apiErr.Status != 400 || apiErr.RequestID != "req_1" {
		t.Fatalf("err = %#v", err)
	}
	if l := *log; len(l) != 2 || l[0].Key != l[1].Key {
		t.Fatalf("want 2 attempts with one key, got %+v", l)
	}
}

func TestReadsAndPathEscaping(t *testing.T) {
	p, log := mockAPI(t, map[string][]response{
		"GET /v1/calls/call%2F1/transcript":      {{200, `{"call_id":"call/1","segments":[{"seq":1,"party":"agent","text":"Hi","interrupted":false}]}`}},
		"GET /v1/identities/glow/mail/messages":  {{200, `{"data":[{"id":"msg_1"}],"next_cursor":"c2"}`}},
		"GET /v1/identities/glow/conversations":  {{200, `{"data":[{"contact_key":"jane@example.com","last_channel":"email"}]}`}},
		"GET /v1/whoami":                         {{200, `{"org_id":"org_1","env":"test","scopes":["email:send"],"identity":{"id":"idn_1","handle":"glow"}}`}},
		"GET /v1/identities/glow/channel-status": {{200, `{"issues":[]}`}},
	})
	ctx := context.Background()
	tr, err := p.Calls.Transcript(ctx, "call/1")
	if err != nil || len(tr.Segments) != 1 || tr.Segments[0].Party != "agent" {
		t.Fatalf("Transcript = %+v, %v", tr, err)
	}
	page, err := p.Identity("glow").Emails(ctx, "inbound", promptli.ListOptions{Limit: 5})
	if err != nil || page.Data[0].ID != "msg_1" || *page.NextCursor != "c2" {
		t.Fatalf("Emails = %+v, %v", page, err)
	}
	if q := (*log)[1].Query; q != "direction=inbound&limit=5" {
		t.Errorf("query %q", q)
	}
	convos, err := p.Identity("glow").Conversations(ctx, 0)
	if err != nil || convos[0].ContactKey != "jane@example.com" {
		t.Fatalf("Conversations = %+v, %v", convos, err)
	}
	me, err := p.Whoami(ctx)
	if err != nil || me.Identity.Handle != "glow" {
		t.Fatalf("Whoami = %+v, %v", me, err)
	}
	if _, err := p.Identity("glow").ChannelStatus(ctx); err != nil {
		t.Fatal(err)
	}
}

func TestNoKey(t *testing.T) {
	t.Setenv("PROMPTLI_API_KEY", "")
	_, err := promptli.New("").Whoami(context.Background())
	if !promptli.IsCode(err, "invalid_api_key") {
		t.Fatalf("err = %v", err)
	}
}

func equalJSON(a, b any) bool {
	x, _ := json.Marshal(a)
	y, _ := json.Marshal(b)
	return string(x) == string(y)
}

func asError(err error, target **promptli.Error) bool {
	e, ok := err.(*promptli.Error)
	if ok {
		*target = e
	}
	return ok
}
