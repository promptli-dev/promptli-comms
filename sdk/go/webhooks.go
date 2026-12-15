package promptli

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"net/http"
	"strconv"
	"strings"
	"time"
)

// DefaultTolerance is how old a webhook may be (seconds) before VerifyWebhook rejects it.
const DefaultTolerance = 300

// ComputeSignature is HMAC-SHA256(secret without "whsec_", id + "." + timestamp + "." + body), hex.
func ComputeSignature(secret, eventID, timestamp string, body []byte) string {
	m := hmac.New(sha256.New, []byte(strings.TrimPrefix(secret, "whsec_")))
	m.Write([]byte(eventID + "." + timestamp + "."))
	m.Write(body)
	return hex.EncodeToString(m.Sum(nil))
}

// VerifyWebhook reports whether a delivery was signed by Promptli with one of secrets (several during key
// rotation). Pass the raw body exactly as received. now is unix seconds; 0 means the current time.
func VerifyWebhook(body []byte, headers http.Header, secrets []string, now int64) bool {
	id := headers.Get("X-Promptli-Id")
	ts := headers.Get("X-Promptli-Timestamp")
	sig := headers.Get("X-Promptli-Signature")
	t, err := strconv.ParseInt(ts, 10, 64)
	if id == "" || sig == "" || err != nil {
		return false
	}
	if now == 0 {
		now = time.Now().Unix()
	}
	if d := now - t; d > DefaultTolerance || d < -DefaultTolerance {
		return false
	}
	for _, s := range secrets {
		want := ComputeSignature(s, id, ts, body)
		for _, part := range strings.Fields(sig) {
			if got, ok := strings.CutPrefix(part, "v1="); ok && hmac.Equal([]byte(want), []byte(got)) {
				return true
			}
		}
	}
	return false
}
