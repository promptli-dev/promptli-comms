// Promptli Comms tools for the Vercel AI SDK:
//
//   const { text } = await generateText({
//     model, tools: promptliTools({ identity: "glow" }), stopWhen: stepCountIs(5),
//     prompt: "Email jane@example.com that her order is ready, then call +14165550123 to confirm pickup.",
//   });
//
// The tools are the same as the Python packages and the hosted MCP server (see @promptli-npm/sdk TOOL_SPECS).

import { jsonSchema, tool, type ToolSet } from "ai";
import { Promptli, promptliTools as coreTools, type PromptliToolsOptions } from "@promptli-npm/sdk";

export { TOOL_NAMES, isToolError, type ToolKind } from "@promptli-npm/sdk";

export type PromptliAiToolsOptions = PromptliToolsOptions & {
  /** A configured client. Default: `new Promptli({ apiKey, baseUrl })`, which reads PROMPTLI_API_KEY. */
  client?: Promptli;
  apiKey?: string;
  baseUrl?: string;
  /**
   * Ask a human before anything that reaches a person (send_email, reply_email, send_text, place_call):
   * the AI SDK's tool approval (`needsApproval`) pauses the run until your app approves.
   */
  approveSends?: boolean;
};

/** Promptli tools keyed by name, for `generateText` / `streamText` / `Agent` `tools`. */
export function promptliTools(opts: PromptliAiToolsOptions = {}): ToolSet {
  const { client, apiKey, baseUrl, approveSends, ...pick } = opts;
  const p = client ?? new Promptli({ apiKey, baseUrl });
  const tools: ToolSet = {};
  for (const t of coreTools(p, pick)) {
    tools[t.name] = tool({
      description: t.description,
      inputSchema: jsonSchema<Record<string, unknown>>(t.parameters),
      needsApproval: approveSends === true && t.kind === "send",
      // The tool-call id doubles as the idempotency key, so a retried step never sends twice.
      execute: (input, { toolCallId }) => t.execute(input, { callId: toolCallId }),
    });
  }
  return tools;
}
