// Promptli Comms as agent tools, independent of any framework. `@promptli-npm/ai-sdk` wraps these for the
// Vercel AI SDK. Names, descriptions and schemas match the Python catalog (promptli.tools) and the hosted MCP
// server; test/tools.test.ts checks them against ../../integrations/tool-catalog.json.
//
// Tools never throw for API errors: they return { error: { code, message, retryable } } so the model can read
// what went wrong and tell its human.

import { PromptliError } from "./http.js";
import type { Promptli } from "./client.js";

/** read: changes nothing. send: reaches a person or costs money (ask your human first). write: Promptli only. */
export type ToolKind = "read" | "send" | "write";

export type JsonSchema = {
  type: "object";
  properties: Record<string, unknown>;
  required: string[];
  additionalProperties: false;
};

type Args = Record<string, unknown>;
type Route = { method: "GET" | "POST"; path: string; query?: Record<string, string | number>; body?: Args };

export type ToolSpec = {
  name: string;
  description: string;
  kind: ToolKind;
  parameters: JsonSchema;
  route: (handle: string, args: Args) => Route;
};

export type PromptliTool = {
  name: string;
  description: string;
  kind: ToolKind;
  parameters: JsonSchema;
  /** Runs the tool. `callId` (the model's tool-call id) makes a repeated step send only once. */
  execute: (args: Args, opts?: { callId?: string }) => Promise<unknown>;
};

const E164 = "Phone number in E.164 form, e.g. +14155550100.";
const SENT_NOTE = " In test mode nothing is delivered; the send is simulated.";
const HOSTED =
  "true (default): the Promptli cloud voice assistant holds the conversation from reason/context " +
  "(works everywhere with no local service). false: route to your own agent connected over Agent Link.";
const CALL_ID = "The call id from place_call or get_conversation.";

const s = (description: string, extra: Record<string, unknown> = {}) => ({ type: "string", description, ...extra });
const limit = (dflt: number, maximum: number) => ({
  type: "integer",
  minimum: 1,
  maximum,
  description: `How many to return (default ${dflt}, at most ${maximum}).`,
});
const obj = (properties: Record<string, unknown>, required: string[] = []): JsonSchema => ({
  type: "object",
  properties,
  required,
  additionalProperties: false,
});
const pick = (a: Args, ...keys: string[]): Args =>
  Object.fromEntries(keys.filter((k) => a[k] !== undefined && a[k] !== null).map((k) => [k, a[k]]));
const seg = (v: unknown) => encodeURIComponent(String(v));
const ident = (h: string, suffix: string) => `/v1/identities/${seg(h)}${suffix}`;

export const TOOL_SPECS: readonly ToolSpec[] = [
  {
    name: "get_channel_status",
    description:
      "Shows this agent identity's email address, phone number, SMS 10DLC and WhatsApp readiness, " +
      "Agent Link connection state, and any setup issues to resolve.",
    kind: "read",
    parameters: obj({}),
    route: (h) => ({ method: "GET", path: ident(h, "/channel-status") }),
  },
  {
    name: "send_email",
    description:
      "Sends a new plain-text email from this agent identity's address to one or more recipients. " +
      "Use reply_email instead to answer an existing email." +
      SENT_NOTE,
    kind: "send",
    parameters: obj(
      {
        to: { type: "array", items: { type: "string" }, minItems: 1, description: "Recipient email addresses." },
        subject: s("Subject line."),
        text: s("Plain-text body."),
      },
      ["to", "subject", "text"],
    ),
    route: (h, a) => ({ method: "POST", path: ident(h, "/mail/messages"), body: pick(a, "to", "subject", "text") }),
  },
  {
    name: "reply_email",
    description:
      "Sends a plain-text reply to the sender of an email, in the same thread. Use a message id from " +
      "list_emails or get_conversation." +
      SENT_NOTE,
    kind: "send",
    parameters: obj(
      { message_id: s("The id of the email being answered."), text: s("Plain-text reply body.") },
      ["message_id", "text"],
    ),
    route: (h, a) => ({
      method: "POST",
      path: ident(h, `/mail/messages/${seg(a.message_id)}/reply`),
      body: { text: a.text },
    }),
  },
  {
    name: "list_emails",
    description:
      "Lists recent emails in this agent identity's mailbox, newest first, optionally only received " +
      "(inbound) or only sent (outbound).",
    kind: "read",
    parameters: obj({
      limit: limit(20, 100),
      direction: s("inbound: received only. outbound: sent only.", { enum: ["inbound", "outbound"] }),
    }),
    route: (h, a) => ({
      method: "GET",
      path: ident(h, "/mail/messages"),
      query: pick({ limit: 20, ...a }, "limit", "direction") as Record<string, string | number>,
    }),
  },
  {
    name: "send_text",
    description: "Sends an SMS from this agent identity's phone number to one phone number." + SENT_NOTE,
    kind: "send",
    parameters: obj({ to: s("Recipient. " + E164), body: s("Message text.") }, ["to", "body"]),
    route: (h, a) => ({ method: "POST", path: ident(h, "/texts"), body: pick(a, "to", "body") }),
  },
  {
    name: "place_call",
    description:
      "Places an outbound phone call now from this agent identity's number. Returns a call id for " +
      "get_call and get_call_transcript. In test mode no real call is made: a simulated callee answers.",
    kind: "send",
    parameters: obj(
      {
        to: s("Who to call. " + E164),
        reason: s("Why you are calling, in a sentence. The voice assistant opens with it."),
        opening: s("Optional exact first line to say when they answer."),
        context: s("Optional facts the voice assistant may use during the call."),
        hosted: { type: "boolean", description: HOSTED },
      },
      ["to", "reason"],
    ),
    route: (h, a) => ({
      method: "POST",
      path: ident(h, "/calls"),
      body: { ...pick(a, "to", "reason", "opening", "context"), ...(a.hosted === false ? {} : { mode: "hosted" }) },
    }),
  },
  {
    name: "get_call",
    description:
      "Gets one call's status, outcome, who ended it, start and end times, billing, follow-up actions " +
      "and summary.",
    kind: "read",
    parameters: obj({ call_id: s(CALL_ID) }, ["call_id"]),
    route: (_h, a) => ({ method: "GET", path: `/v1/calls/${seg(a.call_id)}` }),
  },
  {
    name: "get_call_transcript",
    description: "Gets the turn-by-turn transcript of one call.",
    kind: "read",
    parameters: obj({ call_id: s(CALL_ID) }, ["call_id"]),
    route: (_h, a) => ({ method: "GET", path: `/v1/calls/${seg(a.call_id)}/transcript` }),
  },
  {
    name: "list_conversations",
    description:
      "Lists the people this agent identity has talked to across email, texts and calls, most recent " +
      "first, with each person's contact_key for get_conversation.",
    kind: "read",
    parameters: obj({ limit: limit(20, 100) }),
    route: (h, a) => ({
      method: "GET",
      path: ident(h, "/conversations"),
      query: pick({ limit: 20, ...a }, "limit") as Record<string, number>,
    }),
  },
  {
    name: "get_conversation",
    description:
      "Gets the full history with one person (emails, texts and calls, newest first). Use a contact_key " +
      "from list_conversations.",
    kind: "read",
    parameters: obj(
      { contact_key: s("The person's contact_key from list_conversations."), limit: limit(50, 200) },
      ["contact_key"],
    ),
    route: (h, a) => ({
      method: "GET",
      path: ident(h, `/conversations/${seg(a.contact_key)}`),
      query: pick(a, "limit") as Record<string, number>,
    }),
  },
  {
    name: "lookup_contact",
    description:
      "Finds a saved contact by email address or phone number and returns their name, company and saved " +
      "memories. Returns null when no contact matches.",
    kind: "read",
    parameters: obj({ email: s("Email address to look up."), phone: s("Phone number to look up. " + E164) }),
    route: (_h, a) => ({
      method: "GET",
      path: "/v1/contacts/lookup",
      query: pick(a, "email", "phone") as Record<string, string>,
    }),
  },
];

export const TOOL_NAMES: readonly string[] = TOOL_SPECS.map((t) => t.name);

export type PromptliToolsOptions = {
  /** The agent's handle, e.g. "glow". Leave it out with an agent-scoped login: GET /v1/identities/self. */
  identity?: string;
  /** Only these tools (by name). */
  include?: string[];
  /** Only these kinds, e.g. ["read"] for an agent that may only look. */
  kinds?: ToolKind[];
};

/** Promptli tools bound to a client: `promptliTools(new Promptli(), { identity: "glow" })`. */
export function promptliTools(client: Promptli, opts: PromptliToolsOptions = {}): PromptliTool[] {
  const unknown = (opts.include ?? []).filter((n) => !TOOL_NAMES.includes(n));
  if (unknown.length) throw new Error(`Unknown Promptli tools: ${unknown.join(", ")}. Known: ${TOOL_NAMES.join(", ")}`);
  // Looked up once and kept only when the lookup works, so a failed lookup is retried on the next call.
  let handle: string | undefined = opts.identity;
  const resolve = async () => (handle ??= (await client.identities.me()).handle);
  return TOOL_SPECS.filter(
    (t) => (!opts.include || opts.include.includes(t.name)) && (!opts.kinds || opts.kinds.includes(t.kind)),
  ).map((spec) => ({
    name: spec.name,
    description: spec.description,
    kind: spec.kind,
    parameters: spec.parameters,
    execute: async (args: Args, o: { callId?: string } = {}) => {
      const clean = Object.fromEntries(Object.entries(args ?? {}).filter(([, v]) => v !== undefined && v !== null));
      const missing = spec.parameters.required.filter((k) => !(k in clean));
      if (missing.length)
        return { error: { code: "invalid_request", message: `${spec.name} needs: ${missing.join(", ")}.`, retryable: false } };
      try {
        const r = spec.route(await resolve(), clean);
        const idempotencyKey = o.callId && r.method === "POST" ? `tool-${spec.name}-${o.callId}` : undefined;
        return await client.request(r.method, r.path, { query: r.query, body: r.body, idempotencyKey });
      } catch (e) {
        if (e instanceof PromptliError) return { error: { code: e.code, message: e.message, retryable: e.retryable } };
        throw e;
      }
    },
  }));
}

/** True when a tool result is the `{ error }` object. */
export function isToolError(result: unknown): result is { error: { code: string; message: string; retryable: boolean } } {
  return typeof result === "object" && result !== null && "error" in result && Object.keys(result).length === 1;
}
