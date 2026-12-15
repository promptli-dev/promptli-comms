package promptli

import (
	"context"
	"net/http"
	"net/url"
	"strconv"
)

// IdentityClient acts as one agent identity (by handle, e.g. "glow", or idn_ id).
type IdentityClient struct {
	c   *Client
	Ref string
}

// Identity returns a client for one agent identity.
func (c *Client) Identity(ref string) *IdentityClient { return &IdentityClient{c: c, Ref: ref} }

func (i *IdentityClient) path(suffix string) string { return "/v1/identities/" + seg(i.Ref) + suffix }

// Get reads the identity.
func (i *IdentityClient) Get(ctx context.Context) (*Identity, error) {
	var out Identity
	return &out, i.c.Do(ctx, http.MethodGet, i.path(""), nil, nil, &out)
}

// ChannelStatus shows email, phone, SMS and Agent Link readiness and any setup issues.
func (i *IdentityClient) ChannelStatus(ctx context.Context) (*ChannelStatus, error) {
	var out ChannelStatus
	return &out, i.c.Do(ctx, http.MethodGet, i.path("/channel-status"), nil, nil, &out)
}

// SendEmail sends an email from the identity's address. In test mode nothing is delivered.
func (i *IdentityClient) SendEmail(ctx context.Context, body SendEmail, opts ...RequestOptions) (*Message, error) {
	var out Message
	return &out, i.c.Do(ctx, http.MethodPost, i.path("/mail/messages"), nil, body, &out, opts...)
}

// Reply answers an email in the same thread.
func (i *IdentityClient) Reply(ctx context.Context, messageID string, body ReplyEmail, opts ...RequestOptions) (*Message, error) {
	var out Message
	return &out, i.c.Do(ctx, http.MethodPost, i.path("/mail/messages/"+seg(messageID)+"/reply"), nil, body, &out, opts...)
}

// ListOptions page through lists.
type ListOptions struct {
	Limit  int
	Cursor string
}

func (o ListOptions) values() url.Values {
	v := url.Values{}
	if o.Limit > 0 {
		v.Set("limit", strconv.Itoa(o.Limit))
	}
	if o.Cursor != "" {
		v.Set("cursor", o.Cursor)
	}
	return v
}

// Emails lists the mailbox, newest first. direction: "", "inbound" or "outbound".
func (i *IdentityClient) Emails(ctx context.Context, direction string, opts ListOptions) (*Page[Message], error) {
	q := opts.values()
	if direction != "" {
		q.Set("direction", direction)
	}
	var out Page[Message]
	return &out, i.c.Do(ctx, http.MethodGet, i.path("/mail/messages"), q, nil, &out)
}

// SendText sends an SMS from the identity's number.
func (i *IdentityClient) SendText(ctx context.Context, body SendText, opts ...RequestOptions) (*Text, error) {
	var out Text
	return &out, i.c.Do(ctx, http.MethodPost, i.path("/texts"), nil, body, &out, opts...)
}

// Texts lists texts, newest first.
func (i *IdentityClient) Texts(ctx context.Context, opts ListOptions) (*Page[Text], error) {
	var out Page[Text]
	return &out, i.c.Do(ctx, http.MethodGet, i.path("/texts"), opts.values(), nil, &out)
}

// PlaceCall calls a number now. Mode "hosted" lets the Promptli voice assistant talk from Reason and Context
// (no agent needs to be connected); "standard" routes the call to your agent over Agent Link.
func (i *IdentityClient) PlaceCall(ctx context.Context, body PlaceCall, opts ...RequestOptions) (*Call, error) {
	var out Call
	return &out, i.c.Do(ctx, http.MethodPost, i.path("/calls"), nil, body, &out, opts...)
}

// ListCalls lists the identity's calls, newest first.
func (i *IdentityClient) ListCalls(ctx context.Context, opts ListOptions) (*Page[Call], error) {
	var out Page[Call]
	return &out, i.c.Do(ctx, http.MethodGet, i.path("/calls"), opts.values(), nil, &out)
}

// Conversations lists the people this identity has talked to, across channels.
func (i *IdentityClient) Conversations(ctx context.Context, limit int) ([]ConversationSummary, error) {
	q := url.Values{}
	if limit > 0 {
		q.Set("limit", strconv.Itoa(limit))
	}
	var out struct {
		Data []ConversationSummary `json:"data"`
	}
	return out.Data, i.c.Do(ctx, http.MethodGet, i.path("/conversations"), q, nil, &out)
}

// Conversation is the full history with one person (contact_key from Conversations).
func (i *IdentityClient) Conversation(ctx context.Context, contactKey string, limit int) (*ConversationDetail, error) {
	q := url.Values{}
	if limit > 0 {
		q.Set("limit", strconv.Itoa(limit))
	}
	var out ConversationDetail
	return &out, i.c.Do(ctx, http.MethodGet, i.path("/conversations/"+seg(contactKey)), q, nil, &out)
}

// CallsService works with one call by id.
type CallsService struct{ c *Client }

// Get reads a call: status, outcome, billing and summary.
func (s *CallsService) Get(ctx context.Context, callID string) (*Call, error) {
	var out Call
	return &out, s.c.Do(ctx, http.MethodGet, "/v1/calls/"+seg(callID), nil, nil, &out)
}

// Transcript is the turn-by-turn transcript of a call.
func (s *CallsService) Transcript(ctx context.Context, callID string) (*Transcript, error) {
	var out Transcript
	return &out, s.c.Do(ctx, http.MethodGet, "/v1/calls/"+seg(callID)+"/transcript", nil, nil, &out)
}

// Hangup ends a live call.
func (s *CallsService) Hangup(ctx context.Context, callID string) (*Call, error) {
	var out Call
	return &out, s.c.Do(ctx, http.MethodPost, "/v1/calls/"+seg(callID)+"/hangup", nil, nil, &out)
}

// Guide steers a live call: the agent works the guidance into the conversation (never spoken as-is).
func (s *CallsService) Guide(ctx context.Context, callID, text string) (*GuidanceResult, error) {
	var out GuidanceResult
	return &out, s.c.Do(ctx, http.MethodPost, "/v1/calls/"+seg(callID)+"/guidance", nil, map[string]string{"text": text}, &out)
}
