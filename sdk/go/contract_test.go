package promptli_test

// The Go SDK is written by hand to match the API contract (spec/openapi.json, synced from the server). These
// tests fail when it drifts: every route the client calls must exist with that method, request bodies may only
// use fields the contract defines, and response types must cover every required field.

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"reflect"
	"regexp"
	"sort"
	"strings"
	"testing"

	promptli "github.com/promptli-dev/promptli-comms/sdk/go"
)

type openAPI struct {
	Paths      map[string]map[string]operation `json:"paths"`
	Components struct {
		Schemas map[string]schema `json:"schemas"`
	} `json:"components"`
}

type operation struct {
	RequestBody *struct {
		Content map[string]struct {
			Schema struct {
				Ref string `json:"$ref"`
			} `json:"schema"`
		} `json:"content"`
	} `json:"requestBody"`
	Responses map[string]struct {
		Content map[string]struct {
			Schema struct {
				Ref string `json:"$ref"`
			} `json:"schema"`
		} `json:"content"`
	} `json:"responses"`
}

type schema struct {
	Required   []string                   `json:"required"`
	Properties map[string]json.RawMessage `json:"properties"`
}

func loadSpec(t *testing.T) openAPI {
	t.Helper()
	raw, err := os.ReadFile("../../spec/openapi.json")
	if err != nil {
		t.Fatal(err)
	}
	var s openAPI
	if err := json.Unmarshal(raw, &s); err != nil {
		t.Fatal(err)
	}
	return s
}

func jsonFields(t reflect.Type) []string {
	var out []string
	for i := 0; i < t.NumField(); i++ {
		name := strings.Split(t.Field(i).Tag.Get("json"), ",")[0]
		if name != "" && name != "-" {
			out = append(out, name)
		}
	}
	sort.Strings(out)
	return out
}

func refName(ref string) string { return ref[strings.LastIndex(ref, "/")+1:] }

// Every Go type and the contract schema it mirrors. Request types: fields ⊆ properties. Response types:
// fields ⊆ properties and required ⊆ fields.
var mirrors = []struct {
	goType   any
	schema   string
	response bool
}{
	{promptli.SendEmail{}, "SendEmail", false},
	{promptli.ReplyEmail{}, "ReplyEmail", false},
	{promptli.AttachmentIn{}, "AttachmentIn", false},
	{promptli.SendText{}, "SendText", false},
	{promptli.PlaceCall{}, "PlaceCall", false},
	{promptli.Identity{}, "Identity", true},
	{promptli.Whoami{}, "WhoamiResponse", true},
	{promptli.ChannelStatus{}, "ChannelStatus", true},
	{promptli.Message{}, "Message", true},
	{promptli.Attachment{}, "Attachment", true},
	{promptli.Text{}, "Text", true},
	{promptli.Call{}, "Call", true},
	{promptli.CallSummary{}, "CallSummary", true},
	{promptli.Ref{}, "Ref", true},
	{promptli.Transcript{}, "Transcript", true},
	{promptli.Segment{}, "Segment", true},
	{promptli.ConversationSummary{}, "ConversationSummary", true},
	{promptli.ConversationDetail{}, "ConversationDetail", true},
	{promptli.GuidanceResult{}, "GuidanceResult", true},
	{promptli.Page[promptli.Message]{}, "Page_Message_", true},
}

func TestTypesMatchContract(t *testing.T) {
	spec := loadSpec(t)
	for _, m := range mirrors {
		s, ok := spec.Components.Schemas[m.schema]
		if !ok {
			t.Errorf("schema %s is not in the contract", m.schema)
			continue
		}
		fields := jsonFields(reflect.TypeOf(m.goType))
		have := map[string]bool{}
		for _, f := range fields {
			have[f] = true
			if _, ok := s.Properties[f]; !ok {
				t.Errorf("%T.%s is not a property of %s", m.goType, f, m.schema)
			}
		}
		if m.response {
			for _, r := range s.Required {
				if !have[r] {
					t.Errorf("%T lacks %s, required by %s", m.goType, r, m.schema)
				}
			}
		}
	}
}

// Calls each SDK method against a recorder and checks the route, the request schema and the response schema.
func TestRoutesMatchContract(t *testing.T) {
	spec := loadSpec(t)
	type rec struct{ method, path string }
	var got rec
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		got = rec{r.Method, r.URL.EscapedPath()}
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{}`))
	}))
	defer srv.Close()
	p := promptli.New(key, promptli.WithBaseURL(srv.URL), promptli.WithMaxRetries(0))
	g := p.Identity("glow")
	ctx := context.Background()

	cases := []struct {
		name     string
		call     func() error
		request  string // contract schema of the body, "" for none
		response string // contract schema of the 2xx body
	}{
		{"Whoami", func() error { _, e := p.Whoami(ctx); return e }, "", "WhoamiResponse"},
		{"Me", func() error { _, e := p.Me(ctx); return e }, "", "Identity"},
		{"Get", func() error { _, e := g.Get(ctx); return e }, "", "Identity"},
		{"ChannelStatus", func() error { _, e := g.ChannelStatus(ctx); return e }, "", "ChannelStatus"},
		{"SendEmail", func() error { _, e := g.SendEmail(ctx, promptli.SendEmail{}); return e }, "SendEmail", "Message"},
		{"Reply", func() error { _, e := g.Reply(ctx, "msg_1", promptli.ReplyEmail{}); return e }, "ReplyEmail", "Message"},
		{"Emails", func() error { _, e := g.Emails(ctx, "", promptli.ListOptions{}); return e }, "", "Page_Message_"},
		{"SendText", func() error { _, e := g.SendText(ctx, promptli.SendText{}); return e }, "SendText", "Text"},
		{"Texts", func() error { _, e := g.Texts(ctx, promptli.ListOptions{}); return e }, "", "Page_Text_"},
		{"PlaceCall", func() error { _, e := g.PlaceCall(ctx, promptli.PlaceCall{}); return e }, "PlaceCall", "Call"},
		{"ListCalls", func() error { _, e := g.ListCalls(ctx, promptli.ListOptions{}); return e }, "", "CallPage"},
		{"Conversations", func() error { _, e := g.Conversations(ctx, 0); return e }, "", "ConversationList"},
		{"Conversation", func() error { _, e := g.Conversation(ctx, "jane@example.com", 0); return e }, "", "ConversationDetail"},
		{"Calls.Get", func() error { _, e := p.Calls.Get(ctx, "call_1"); return e }, "", "Call"},
		{"Calls.Transcript", func() error { _, e := p.Calls.Transcript(ctx, "call_1"); return e }, "", "Transcript"},
		{"Calls.Hangup", func() error { _, e := p.Calls.Hangup(ctx, "call_1"); return e }, "", "Call"},
		{"Calls.Guide", func() error { _, e := p.Calls.Guide(ctx, "call_1", "x"); return e }, "Guidance", "GuidanceResult"},
	}
	type tmpl struct {
		rx   *regexp.Regexp
		path string
	}
	var templates []tmpl
	for path := range spec.Paths {
		templates = append(templates, tmpl{regexp.MustCompile("^" + regexp.MustCompile(`\{[^}]+\}`).ReplaceAllString(path, "[^/]+") + "$"), path})
	}
	for _, c := range cases {
		if err := c.call(); err != nil {
			t.Fatalf("%s: %v", c.name, err)
		}
		// The most specific template wins: /v1/identities/self over /v1/identities/{identity}.
		match := ""
		for _, tp := range templates {
			if _, ok := spec.Paths[tp.path][strings.ToLower(got.method)]; ok && tp.rx.MatchString(got.path) {
				if match == "" || strings.Count(tp.path, "{") < strings.Count(match, "{") {
					match = tp.path
				}
			}
		}
		if match == "" {
			t.Errorf("%s: %s %s is not in the contract", c.name, got.method, got.path)
			continue
		}
		op := spec.Paths[match][strings.ToLower(got.method)]
		if c.request != "" {
			if op.RequestBody == nil || refName(op.RequestBody.Content["application/json"].Schema.Ref) != c.request {
				t.Errorf("%s: request schema for %s %s is not %s", c.name, got.method, match, c.request)
			}
		}
		var resp string
		for code, r := range op.Responses {
			if strings.HasPrefix(code, "2") {
				resp = refName(r.Content["application/json"].Schema.Ref)
			}
		}
		if resp != c.response {
			t.Errorf("%s: %s %s returns %s, the SDK decodes %s", c.name, got.method, match, resp, c.response)
		}
	}
}
