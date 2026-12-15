package promptli

import "encoding/json"

// Request bodies. Field names follow the contract (spec/openapi.json); contract_test.go checks them.

// SendEmail is the body of Identity.SendEmail.
type SendEmail struct {
	To          []string       `json:"to"`
	Cc          []string       `json:"cc,omitempty"`
	Bcc         []string       `json:"bcc,omitempty"`
	Subject     string         `json:"subject,omitempty"`
	Text        string         `json:"text,omitempty"`
	HTML        string         `json:"html,omitempty"`
	Attachments []AttachmentIn `json:"attachments,omitempty"`
}

// ReplyEmail is the body of Identity.Reply.
type ReplyEmail struct {
	Text        string         `json:"text,omitempty"`
	HTML        string         `json:"html,omitempty"`
	Cc          []string       `json:"cc,omitempty"`
	Attachments []AttachmentIn `json:"attachments,omitempty"`
}

// AttachmentIn is a file to send, base64-encoded.
type AttachmentIn struct {
	Filename      string `json:"filename"`
	ContentBase64 string `json:"content_base64"`
	ContentType   string `json:"content_type,omitempty"`
	ContentID     string `json:"content_id,omitempty"`
	Inline        bool   `json:"inline,omitempty"`
}

// SendText is the body of Identity.SendText. To is one E.164 number.
type SendText struct {
	To   string `json:"to"`
	Body string `json:"body"`
}

// PlaceCall is the body of Identity.PlaceCall.
type PlaceCall struct {
	To               string `json:"to"`
	Reason           string `json:"reason,omitempty"`
	Opening          string `json:"opening,omitempty"`
	Context          string `json:"context,omitempty"`
	VoicemailMessage string `json:"voicemail_message,omitempty"`
	// Mode: "hosted" (the Promptli voice assistant talks) or "standard" (your agent over Agent Link).
	Mode string `json:"mode,omitempty"`
	// SandboxScript simulates the callee in test mode.
	SandboxScript []map[string]any `json:"sandbox_script,omitempty"`
}

// Responses.

// Page is one page of a list; pass NextCursor back as ListOptions.Cursor.
type Page[T any] struct {
	Data       []T     `json:"data"`
	NextCursor *string `json:"next_cursor"`
}

// Ref names another object.
type Ref struct {
	ID     string  `json:"id"`
	Handle *string `json:"handle,omitempty"`
	Name   *string `json:"name,omitempty"`
}

// Identity is an agent identity.
type Identity struct {
	ID                   string          `json:"id"`
	Handle               string          `json:"handle"`
	DisplayName          string          `json:"display_name"`
	Description          *string         `json:"description"`
	Status               string          `json:"status"`
	Env                  string          `json:"env"`
	EmailAddress         *string         `json:"email_address"`
	MailboxID            *string         `json:"mailbox_id"`
	RuleModes            json.RawMessage `json:"rule_modes"`
	SigningKeyConfigured bool            `json:"signing_key_configured"`
	CreatedAt            string          `json:"created_at"`
}

// Whoami describes the credential in use.
type Whoami struct {
	OrgID      string   `json:"org_id"`
	OrgName    string   `json:"org_name"`
	Env        string   `json:"env"`
	Credential string   `json:"credential"`
	KeyID      *string  `json:"key_id"`
	KeyKind    *string  `json:"key_kind"`
	Scopes     []string `json:"scopes"`
	Identity   *struct {
		ID     string `json:"id"`
		Handle string `json:"handle"`
	} `json:"identity"`
	Role *string `json:"role"`
}

// ChannelStatus is each channel's readiness; nested objects are left raw.
type ChannelStatus struct {
	Identity  json.RawMessage   `json:"identity"`
	Email     json.RawMessage   `json:"email"`
	SMS       json.RawMessage   `json:"sms"`
	Voice     json.RawMessage   `json:"voice"`
	AgentLink json.RawMessage   `json:"agent_link"`
	Webhooks  json.RawMessage   `json:"webhooks"`
	Events    json.RawMessage   `json:"events"`
	Issues    []json.RawMessage `json:"issues"`
}

// Attachment is a received or sent file.
type Attachment struct {
	ID          string  `json:"id"`
	Filename    string  `json:"filename"`
	ContentType string  `json:"content_type"`
	Size        int     `json:"size"`
	Inline      bool    `json:"inline"`
	ContentID   *string `json:"content_id,omitempty"`
	URL         *string `json:"url,omitempty"`
}

// Message is an email.
type Message struct {
	ID           string            `json:"id"`
	ThreadID     *string           `json:"thread_id"`
	Direction    string            `json:"direction"`
	Folder       string            `json:"folder"`
	Status       string            `json:"status"`
	From         string            `json:"from"`
	FromName     *string           `json:"from_name"`
	To           []string          `json:"to"`
	Cc           []string          `json:"cc"`
	Bcc          []string          `json:"bcc"`
	ReplyTo      *string           `json:"reply_to"`
	Subject      string            `json:"subject"`
	Snippet      string            `json:"snippet"`
	Text         *string           `json:"text"`
	HTML         *string           `json:"html"`
	RFCMessageID string            `json:"rfc_message_id"`
	InReplyTo    *string           `json:"in_reply_to"`
	References   []string          `json:"references"`
	Attachments  []Attachment      `json:"attachments"`
	Read         bool              `json:"read"`
	Contacts     []json.RawMessage `json:"contacts"`
	ErrorCode    *string           `json:"error_code"`
	BounceType   *string           `json:"bounce_type"`
	CreatedAt    string            `json:"created_at"`
}

// Text is an SMS or MMS.
type Text struct {
	ID             string            `json:"id"`
	ConversationID *string           `json:"conversation_id"`
	Direction      string            `json:"direction"`
	From           string            `json:"from"`
	To             []string          `json:"to"`
	Body           string            `json:"body"`
	Media          []json.RawMessage `json:"media"`
	Type           string            `json:"type"`
	Status         string            `json:"status"`
	ErrorCode      *string           `json:"error_code"`
	ErrorDetail    *string           `json:"error_detail"`
	Read           bool              `json:"read"`
	Origin         string            `json:"origin"`
	Contacts       []json.RawMessage `json:"contacts"`
	CreatedAt      string            `json:"created_at"`
}

// CallSummary is written by a model shortly after a call.
type CallSummary struct {
	Text        string   `json:"text"`
	Outcome     *string  `json:"outcome"`
	ActionItems []string `json:"action_items"`
	At          string   `json:"at"`
}

// Call is a phone call.
type Call struct {
	ID           string            `json:"id"`
	Identity     *Ref              `json:"identity"`
	Direction    string            `json:"direction"`
	From         string            `json:"from"`
	To           string            `json:"to"`
	Status       string            `json:"status"`
	Mode         string            `json:"mode"`
	Outcome      *string           `json:"outcome"`
	HangupReason *string           `json:"hangup_reason"`
	EndedBy      *string           `json:"ended_by"`
	AnsweredBy   *string           `json:"answered_by"`
	Contact      *Ref              `json:"contact"`
	Reason       *string           `json:"reason"`
	Recording    json.RawMessage   `json:"recording"`
	Tier         *string           `json:"tier"`
	Billing      json.RawMessage   `json:"billing"`
	StartedAt    string            `json:"started_at"`
	AnsweredAt   *string           `json:"answered_at"`
	EndedAt      *string           `json:"ended_at"`
	DurationSec  *float64          `json:"duration_sec"`
	Env          string            `json:"env"`
	Summary      *CallSummary      `json:"summary,omitempty"`
	Actions      []json.RawMessage `json:"actions,omitempty"`
}

// Segment is one turn of a transcript.
type Segment struct {
	Seq         int     `json:"seq"`
	Party       string  `json:"party"`
	Text        string  `json:"text"`
	TurnID      *string `json:"turn_id"`
	StartMs     *int    `json:"start_ms"`
	EndMs       *int    `json:"end_ms"`
	Interrupted bool    `json:"interrupted"`
}

// Transcript is a call's transcript.
type Transcript struct {
	CallID   string    `json:"call_id"`
	Segments []Segment `json:"segments"`
}

// ConversationSummary is one person in Conversations.
type ConversationSummary struct {
	ContactKey    string             `json:"contact_key"`
	Contact       map[string]*string `json:"contact"`
	LastChannel   string             `json:"last_channel"`
	LastDirection string             `json:"last_direction"`
	LastPreview   string             `json:"last_preview"`
	LastAt        string             `json:"last_at"`
}

// ConversationDetail is the history with one person; items are emails, texts and calls.
type ConversationDetail struct {
	ContactKey string            `json:"contact_key"`
	Contact    json.RawMessage   `json:"contact"`
	Items      []json.RawMessage `json:"items"`
	NextBefore *float64          `json:"next_before"`
}

// GuidanceResult says whether guidance reached a live call.
type GuidanceResult struct {
	CallID  string `json:"call_id"`
	Applied bool   `json:"applied"`
	When    string `json:"when"`
}
