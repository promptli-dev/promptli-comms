import { generateText, stepCountIs } from "ai";
import { MockLanguageModelV4 } from "ai/test";
import { Promptli } from "@promptli-npm/sdk";
import { describe, expect, test } from "vitest";
import { promptliTools, TOOL_NAMES } from "../src/index.js";

const KEY = "psk_test_abcdefghijkl_" + "a".repeat(43);
type Seen = { method: string; path: string; headers: Record<string, string>; body: unknown };

function promptli(seen: Seen[]): Promptli {
  const fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input));
    seen.push({
      method: init?.method ?? "GET",
      path: url.pathname,
      headers: init?.headers as Record<string, string>,
      body: init?.body ? JSON.parse(String(init.body)) : undefined,
    });
    const id = url.pathname.endsWith("/calls") ? "call_1" : "msg_1";
    return new Response(JSON.stringify({ id, status: "queued" }), { status: 201, headers: { "Content-Type": "application/json" } });
  }) as typeof globalThis.fetch;
  return new Promptli({ apiKey: KEY, baseUrl: "https://api.test.invalid", fetch, maxRetries: 0 });
}

const usage = {
  inputTokens: { total: 1, noCache: 1, cacheRead: 0, cacheWrite: 0 },
  outputTokens: { total: 1, text: 1, reasoning: 0 },
};

// A scripted model: first it calls send_email and place_call, then it answers.
function scriptedModel() {
  return new MockLanguageModelV4({
    doGenerate: [
      {
        content: [
          {
            type: "tool-call",
            toolCallId: "tc_email",
            toolName: "send_email",
            input: JSON.stringify({ to: ["jane@example.com"], subject: "Order ready", text: "Pick up after 3pm." }),
          },
          {
            type: "tool-call",
            toolCallId: "tc_call",
            toolName: "place_call",
            input: JSON.stringify({ to: "+14165550123", reason: "Confirm the pickup time" }),
          },
        ],
        finishReason: { unified: "tool-calls", raw: "tool_calls" },
        usage,
        warnings: [],
      },
      { content: [{ type: "text", text: "Done." }], finishReason: { unified: "stop", raw: "stop" }, usage, warnings: [] },
    ],
  });
}

describe("promptliTools for the AI SDK", () => {
  test("a generateText run sends an email and places a call", async () => {
    const seen: Seen[] = [];
    const model = scriptedModel();
    const tools = promptliTools({ client: promptli(seen), identity: "glow" });
    const { text, steps } = await generateText({
      model,
      tools,
      stopWhen: stepCountIs(5),
      prompt: "Tell Jane her order is ready and call her.",
    });
    expect(text).toBe("Done.");
    expect(steps[0]!.toolResults.map((r) => r.output)).toEqual([
      { id: "msg_1", status: "queued" },
      { id: "call_1", status: "queued" },
    ]);
    expect(seen.map((r) => `${r.method} ${r.path}`)).toEqual([
      "POST /v1/identities/glow/mail/messages",
      "POST /v1/identities/glow/calls",
    ]);
    expect(seen[1]!.body).toEqual({ to: "+14165550123", reason: "Confirm the pickup time", mode: "hosted" });
    expect(seen[1]!.headers["Idempotency-Key"]).toBe("tool-place_call-tc_call");
    const offered = (model.doGenerateCalls[0]!.tools ?? []).map((t) => t.name);
    expect(offered).toEqual(TOOL_NAMES);
  });

  test("approveSends pauses sends for a human and leaves reads alone", async () => {
    const seen: Seen[] = [];
    const tools = promptliTools({ client: promptli(seen), identity: "glow", approveSends: true });
    expect(tools.place_call!.needsApproval).toBe(true);
    expect(tools.get_call!.needsApproval).toBe(false);
    const { steps } = await generateText({ model: scriptedModel(), tools, stopWhen: stepCountIs(5), prompt: "Go." });
    expect(seen).toEqual([]); // nothing was sent: both calls wait for approval
    expect(steps.at(-1)!.content.filter((c) => c.type === "tool-approval-request")).toHaveLength(2);
  });

  test("filters", () => {
    const seen: Seen[] = [];
    expect(Object.keys(promptliTools({ client: promptli(seen), kinds: ["read"] }))).not.toContain("send_email");
    expect(Object.keys(promptliTools({ client: promptli(seen), include: ["place_call"] }))).toEqual(["place_call"]);
  });
});
