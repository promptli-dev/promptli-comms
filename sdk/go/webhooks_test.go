package promptli_test

import (
	"encoding/json"
	"net/http"
	"os"
	"strconv"
	"testing"

	promptli "github.com/promptli-dev/promptli-comms/sdk/go"
)

// The same signing vectors the server, Python and TypeScript SDKs test against.
func TestSigningVectors(t *testing.T) {
	raw, err := os.ReadFile("../../spec/fixtures/signing/vectors.json")
	if err != nil {
		t.Fatal(err)
	}
	var data struct {
		Vectors []struct {
			Secret          string `json:"secret"`
			ID              string `json:"id"`
			Timestamp       string `json:"timestamp"`
			Body            string `json:"body"`
			SignatureHeader string `json:"signature_header"`
		} `json:"vectors"`
	}
	if err := json.Unmarshal(raw, &data); err != nil || len(data.Vectors) == 0 {
		t.Fatalf("vectors: %v", err)
	}
	for _, v := range data.Vectors {
		h := http.Header{}
		h.Set("X-Promptli-Id", v.ID)
		h.Set("X-Promptli-Timestamp", v.Timestamp)
		h.Set("X-Promptli-Signature", v.SignatureHeader)
		now, _ := strconv.ParseInt(v.Timestamp, 10, 64)
		if !promptli.VerifyWebhook([]byte(v.Body), h, []string{v.Secret}, now) {
			t.Errorf("vector %s did not verify", v.ID)
		}
		if !promptli.VerifyWebhook([]byte(v.Body), h, []string{"whsec_old", v.Secret}, now) {
			t.Errorf("rotation: vector %s did not verify", v.ID)
		}
		if promptli.VerifyWebhook([]byte(v.Body+" "), h, []string{v.Secret}, now) {
			t.Errorf("tampered body verified")
		}
		if promptli.VerifyWebhook([]byte(v.Body), h, []string{v.Secret}, now+3600) {
			t.Errorf("replay outside the window verified")
		}
	}
}
