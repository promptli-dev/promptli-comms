package promptli_test

import (
	"context"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"

	promptli "github.com/promptli-dev/promptli-comms/sdk/go"
)

// The README quickstart, run against a mock API.
func Example() {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(201)
		fmt.Fprint(w, `{"id":"`+map[string]string{"/v1/identities/glow/calls": "call_1"}[r.URL.Path]+`"}`)
	}))
	defer srv.Close()
	os.Setenv("PROMPTLI_API_KEY", "psk_test_example")
	os.Setenv("PROMPTLI_BASE_URL", srv.URL)

	ctx := context.Background()
	glow := promptli.New("").Identity("glow") // PROMPTLI_API_KEY
	if _, err := glow.SendEmail(ctx, promptli.SendEmail{To: []string{"jane@example.com"}, Subject: "Order ready", Text: "Pick up after 3pm."}); err != nil {
		panic(err)
	}
	call, err := glow.PlaceCall(ctx, promptli.PlaceCall{To: "+14165550123", Reason: "Confirm the pickup time", Mode: "hosted"})
	if err != nil {
		panic(err)
	}
	fmt.Println(call.ID)
	// Output: call_1
}
