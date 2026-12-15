// Package promptli is the Go client for Promptli Comms: email, texts and phone calls for AI agents.
//
//	p := promptli.New("") // PROMPTLI_API_KEY
//	glow := p.Identity("glow")
//	_, err := glow.SendEmail(ctx, promptli.SendEmail{To: []string{"jane@example.com"}, Subject: "Hi", Text: "Hello"})
//
// The types and routes follow the API contract in spec/openapi.json; contract_test.go checks them.
package promptli

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"math"
	mrand "math/rand"
	"net/http"
	"net/url"
	"os"
	"strconv"
	"strings"
	"time"
)

// Version of this SDK, sent in the User-Agent.
const Version = "0.1.0"

// DefaultBaseURL is the production API.
const DefaultBaseURL = "https://api.comms.promptli.com"

// Client talks to the Promptli Comms API. It is safe for concurrent use.
type Client struct {
	apiKey     string
	baseURL    string
	http       *http.Client
	maxRetries int
	userAgent  string

	Calls *CallsService
}

// Option configures a Client.
type Option func(*Client)

// WithBaseURL points the client at another API (default https://api.comms.promptli.com or PROMPTLI_BASE_URL).
func WithBaseURL(u string) Option { return func(c *Client) { c.baseURL = strings.TrimRight(u, "/") } }

// WithHTTPClient uses your own *http.Client (timeouts, proxies, tests).
func WithHTTPClient(h *http.Client) Option { return func(c *Client) { c.http = h } }

// WithMaxRetries sets how often 429, 5xx and network errors are retried (default 3).
func WithMaxRetries(n int) Option { return func(c *Client) { c.maxRetries = n } }

// WithUserAgent appends to the User-Agent header.
func WithUserAgent(ua string) Option {
	return func(c *Client) { c.userAgent = "promptli-go/" + Version + " " + ua }
}

// New creates a client. An empty apiKey reads PROMPTLI_API_KEY. The key can be a psk_ API key or an OAuth
// access token from the device flow (see the docs: never ask a human to paste a key into a chat).
func New(apiKey string, opts ...Option) *Client {
	if apiKey == "" {
		apiKey = os.Getenv("PROMPTLI_API_KEY")
	}
	base := os.Getenv("PROMPTLI_BASE_URL")
	if base == "" {
		base = DefaultBaseURL
	}
	c := &Client{
		apiKey:     apiKey,
		baseURL:    strings.TrimRight(base, "/"),
		http:       &http.Client{Timeout: 30 * time.Second},
		maxRetries: 3,
		userAgent:  "promptli-go/" + Version,
	}
	for _, o := range opts {
		o(c)
	}
	c.Calls = &CallsService{c: c}
	return c
}

// Error is any error the API returns ({"error": {...}}); codes are listed in spec/errors.json.
type Error struct {
	Status    int            `json:"-"`
	Code      string         `json:"code"`
	Message   string         `json:"message"`
	RequestID string         `json:"request_id,omitempty"`
	Retryable bool           `json:"retryable"`
	Details   map[string]any `json:"details,omitempty"`
}

func (e *Error) Error() string {
	if e.RequestID != "" {
		return fmt.Sprintf("promptli: %s: %s (request %s)", e.Code, e.Message, e.RequestID)
	}
	return fmt.Sprintf("promptli: %s: %s", e.Code, e.Message)
}

// IsCode reports whether err is a Promptli API error with this code, e.g. "recipient_opted_out".
func IsCode(err error, code string) bool {
	var e *Error
	return errors.As(err, &e) && e.Code == code
}

// RequestOptions are per-call settings.
type RequestOptions struct {
	// IdempotencyKey makes a POST safe to repeat: the API applies it once. One is generated when empty, and
	// the same key is reused on every automatic retry.
	IdempotencyKey string
}

func newKey() string {
	b := make([]byte, 16)
	_, _ = rand.Read(b)
	return "sdk-" + hex.EncodeToString(b)
}

func retryStatus(s int) bool {
	return s == 408 || s == 425 || s == 429 || s == 500 || s == 502 || s == 503 || s == 504
}

// Do sends any request: Do(ctx, "GET", "/v1/numbers", nil, nil, &out). Query values may be nil.
func (c *Client) Do(ctx context.Context, method, path string, query url.Values, body, out any, opts ...RequestOptions) error {
	if c.apiKey == "" {
		return &Error{Code: "invalid_api_key", Message: "no API key: pass one to promptli.New or set PROMPTLI_API_KEY"}
	}
	u := c.baseURL + path
	if len(query) > 0 {
		u += "?" + query.Encode()
	}
	var payload []byte
	if body != nil {
		var err error
		if payload, err = json.Marshal(body); err != nil {
			return err
		}
	}
	key := ""
	if method == http.MethodPost {
		for _, o := range opts {
			key = o.IdempotencyKey
		}
		if key == "" {
			key = newKey()
		}
	}
	for attempt := 0; ; attempt++ {
		req, err := http.NewRequestWithContext(ctx, method, u, bytes.NewReader(payload))
		if err != nil {
			return err
		}
		req.Header.Set("Authorization", "Bearer "+c.apiKey)
		req.Header.Set("Accept", "application/json")
		req.Header.Set("User-Agent", c.userAgent)
		if payload != nil {
			req.Header.Set("Content-Type", "application/json")
		}
		if key != "" {
			req.Header.Set("Idempotency-Key", key)
		}
		res, err := c.http.Do(req)
		if err != nil {
			if attempt < c.maxRetries && ctx.Err() == nil {
				if sleep(ctx, backoff(attempt, 0)) == nil {
					continue
				}
			}
			return &Error{Code: "network_error", Message: err.Error(), Retryable: true}
		}
		data, err := io.ReadAll(res.Body)
		res.Body.Close()
		if err != nil {
			return err
		}
		if res.StatusCode < 400 {
			if out == nil || res.StatusCode == http.StatusNoContent || len(data) == 0 {
				return nil
			}
			return json.Unmarshal(data, out)
		}
		apiErr := &Error{Status: res.StatusCode, Code: fmt.Sprintf("http_%d", res.StatusCode), Message: res.Status}
		var env struct {
			Error *Error `json:"error"`
		}
		if json.Unmarshal(data, &env) == nil && env.Error != nil {
			apiErr = env.Error
			apiErr.Status = res.StatusCode
		}
		if attempt < c.maxRetries && (apiErr.Retryable || retryStatus(res.StatusCode)) && apiErr.Code != "idempotency_key_reused" {
			after, _ := strconv.Atoi(res.Header.Get("Retry-After"))
			if sleep(ctx, backoff(attempt, after)) == nil {
				continue
			}
		}
		return apiErr
	}
}

func backoff(attempt, retryAfter int) time.Duration {
	if retryAfter > 0 {
		return time.Duration(math.Min(float64(retryAfter), 30)) * time.Second
	}
	ms := math.Min(250*math.Pow(2, float64(attempt)), 4000) * (0.5 + mrand.Float64()/2) //nolint:gosec // jitter
	return time.Duration(ms) * time.Millisecond
}

func sleep(ctx context.Context, d time.Duration) error {
	t := time.NewTimer(d)
	defer t.Stop()
	select {
	case <-ctx.Done():
		return ctx.Err()
	case <-t.C:
		return nil
	}
}

func seg(s string) string { return url.PathEscape(s) }

// Whoami shows the organization, mode (live or test), scopes and identity this credential acts as.
func (c *Client) Whoami(ctx context.Context) (*Whoami, error) {
	var out Whoami
	return &out, c.Do(ctx, http.MethodGet, "/v1/whoami", nil, nil, &out)
}

// Me is the identity of an agent-scoped credential (device-flow and browser logins are agent-scoped).
func (c *Client) Me(ctx context.Context) (*Identity, error) {
	var out Identity
	return &out, c.Do(ctx, http.MethodGet, "/v1/identities/self", nil, nil, &out)
}
