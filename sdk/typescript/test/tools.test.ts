import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";
import { isToolError, Promptli, promptliTools, TOOL_NAMES, TOOL_SPECS } from "../src/index.js";

const KEY = "psk_test_abcdefghijkl_" + "a".repeat(43);
const BASE = "https://api.test.invalid";
const shared = JSON.parse(readFileSync(new URL("../../../integrations/tool-catalog.json", import.meta.url), "utf8")) as {
  tools: { name: string; description: string; kind: string; parameters: unknown }[];
};

type Seen = { method: string; url: URL; headers: Record<string, string>; body: unknown };

function client(handler: (req: Seen) => Response, seen: Seen[] = []): Promptli {
  const fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = {
      method: init?.method ?? "GET",
      url: new URL(String(input)),
      headers: init?.headers as Record<string, string>,
      body: init?.body ? JSON.parse(String(init.body)) : undefined,
    };
    seen.push(req);
    return handler(req);
  }) as typeof globalThis.fetch;
  return new Promptli({ apiKey: KEY, baseUrl: BASE, fetch, maxRetries: 0 });
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("tool catalog", () => {
  test("matches the shared catalog (same tools as Python and the hosted MCP server)", () => {
    expect(TOOL_SPECS.map(({ name, description, kind, parameters }) => ({ name, description, kind, parameters }))).toEqual(
      shared.tools,
    );
  });

  test("every route is in the contract", () => {
    const spec = JSON.parse(readFileSync(new URL("../../../spec/openapi.json", import.meta.url), "utf8")) as {
      paths: Record<string, Record<string, unknown>>;
    };
    const templates = Object.keys(spec.paths).map((p) => [new RegExp("^" + p.replace(/\{[^}]+\}/g, "[^/]+") + "$"), p] as const);
    for (const t of TOOL_SPECS) {
      const args = Object.fromEntries(Object.keys(t.parameters.properties).map((k) => [k, "x"]));
      const r = t.route("glow", args);
      const match = templates.find(([rx]) => rx.test(r.path));
      expect(match, `${t.name}: ${r.path}`).toBeDefined();
      expect(spec.paths[match![1]]![r.method.toLowerCase()], `${t.name} ${r.method}`).toBeDefined();
    }
  });
});

describe("promptliTools", () => {
  test("sends an email and places a hosted call", async () => {
    const seen: Seen[] = [];
    const p = client((req) => json(201, { id: req.url.pathname.endsWith("/calls") ? "call_1" : "msg_1" }), seen);
    const tools = Object.fromEntries(promptliTools(p, { identity: "glow" }).map((t) => [t.name, t]));
    expect(Object.keys(tools)).toEqual(TOOL_NAMES);
    expect(await tools.send_email!.execute({ to: ["jane@example.com"], subject: "Order ready", text: "After 3pm." })).toEqual({ id: "msg_1" });
    expect(await tools.place_call!.execute({ to: "+14165550123", reason: "Confirm pickup", opening: null }, { callId: "tc_1" })).toEqual({
      id: "call_1",
    });
    expect(seen[0]).toMatchObject({ method: "POST", body: { to: ["jane@example.com"], subject: "Order ready", text: "After 3pm." } });
    expect(seen[0]!.url.pathname).toBe("/v1/identities/glow/mail/messages");
    expect(seen[1]!.body).toEqual({ to: "+14165550123", reason: "Confirm pickup", mode: "hosted" });
    expect(seen[1]!.headers["Idempotency-Key"]).toBe("tool-place_call-tc_1");
  });

  test("looks up the identity once, returns API errors as data", async () => {
    const seen: Seen[] = [];
    const p = client((req) => {
      if (req.url.pathname === "/v1/identities/self") return json(200, { handle: "glow" });
      return json(400, { error: { code: "recipient_opted_out", message: "They replied STOP." } });
    }, seen);
    const [text] = promptliTools(p, { include: ["send_text"] });
    const out = await text!.execute({ to: "+14165550123", body: "Hi" });
    expect(isToolError(out) && out.error).toEqual({ code: "recipient_opted_out", message: "They replied STOP.", retryable: false });
    await text!.execute({ to: "+14165550123", body: "Hi again" });
    expect(seen.filter((r) => r.url.pathname === "/v1/identities/self")).toHaveLength(1);
    expect(await text!.execute({ to: "+14165550123" })).toEqual({
      error: { code: "invalid_request", message: "send_text needs: body.", retryable: false },
    });
  });

  test("filters and query params", async () => {
    const seen: Seen[] = [];
    const p = client(() => json(200, { data: [] }), seen);
    expect(promptliTools(p, { kinds: ["send"] }).map((t) => t.name)).toEqual(["send_email", "reply_email", "send_text", "place_call"]);
    expect(() => promptliTools(p, { include: ["nope"] })).toThrow(/Unknown Promptli tools: nope/);
    const [convos] = promptliTools(p, { identity: "glow", include: ["list_conversations"] });
    await convos!.execute({});
    expect(seen[0]!.url.searchParams.get("limit")).toBe("20");
  });
});
