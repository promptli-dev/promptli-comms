"""Promptli Comms as agent tools, independent of any framework.

The framework packages (`promptli-openai-agents`, `langchain-promptli`, `promptli-claude-agent`) and the
TypeScript SDK (`promptliTools`) wrap this catalog. Names, descriptions and input schemas match the hosted MCP
server's tools, so an agent sees the same tools whichever way it connects. `integrations/tool-catalog.json`
is the shared copy; tests in both languages compare against it.

    toolkit = PromptliToolkit(identity="glow")          # PROMPTLI_API_KEY, or the `promptli login` login
    result = await toolkit.arun("send_email", {"to": ["jane@example.com"], "subject": "Hi", "text": "Hello"})

Tools never raise for API errors: they return `{"error": {"code", "message", "retryable"}}` so the model can
read what went wrong and tell its human, the way MCP tool errors work.
"""

from __future__ import annotations

import asyncio
import json
import os
import threading
from collections.abc import Callable, Coroutine, Iterable, Mapping
from concurrent.futures import Future
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, TypeVar
from urllib.parse import quote

from promptli._http import DEFAULT_BASE_URL
from promptli.auth import OAuthCredential, credential_auth
from promptli.client import AsyncPromptli
from promptli.errors import PromptliError

T = TypeVar("T")

Kind = Literal["read", "send", "write"]
"""read: changes nothing. send: reaches a person or costs money (ask your human first).
write: changes Promptli data only."""

Route = tuple[str, str, dict[str, Any] | None, dict[str, Any] | None]

CREDENTIALS_PATH = Path.home() / ".promptli" / "credentials"
E164 = "Phone number in E.164 form, e.g. +14155550100."
SENT_NOTE = " In test mode nothing is delivered; the send is simulated."
HOSTED = (
    "true (default): the Promptli cloud voice assistant holds the conversation from reason/context "
    "(works everywhere with no local service). false: route to your own agent connected over Agent Link."
)
CALL_ID = "The call id from place_call or get_conversation."


def _s(description: str, **extra: Any) -> dict[str, Any]:
    return {"type": "string", "description": description, **extra}


def _limit(default: int, maximum: int) -> dict[str, Any]:
    return {
        "type": "integer",
        "minimum": 1,
        "maximum": maximum,
        "description": f"How many to return (default {default}, at most {maximum}).",
    }


def _obj(props: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required or [], "additionalProperties": False}


def _pick(args: Mapping[str, Any], *keys: str) -> dict[str, Any]:
    return {k: args[k] for k in keys if args.get(k) is not None}


def _seg(value: Any) -> str:
    return quote(str(value), safe="")


@dataclass(frozen=True)
class ToolSpec:
    """One tool: what the model sees (name, description, JSON Schema) and the API request it makes."""

    name: str
    description: str
    parameters: dict[str, Any]
    kind: Kind
    route: Callable[[str, Mapping[str, Any]], Route]

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "kind": self.kind,
            "parameters": self.parameters,
        }


def _identity(handle: str, suffix: str) -> str:
    return f"/v1/identities/{_seg(handle)}{suffix}"


def _place_call(h: str, a: Mapping[str, Any]) -> Route:
    body = _pick(a, "to", "reason", "opening", "context")
    if a.get("hosted", True) is not False:
        body["mode"] = "hosted"
    return ("POST", _identity(h, "/calls"), None, body)


TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        "get_channel_status",
        "Shows this agent identity's email address, phone number, SMS 10DLC and WhatsApp readiness, "
        "Agent Link connection state, and any setup issues to resolve.",
        _obj({}),
        "read",
        lambda h, a: ("GET", _identity(h, "/channel-status"), None, None),
    ),
    ToolSpec(
        "send_email",
        "Sends a new plain-text email from this agent identity's address to one or more recipients. "
        "Use reply_email instead to answer an existing email." + SENT_NOTE,
        _obj(
            {
                "to": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                    "description": "Recipient email addresses.",
                },
                "subject": _s("Subject line."),
                "text": _s("Plain-text body."),
            },
            ["to", "subject", "text"],
        ),
        "send",
        lambda h, a: ("POST", _identity(h, "/mail/messages"), None, _pick(a, "to", "subject", "text")),
    ),
    ToolSpec(
        "reply_email",
        "Sends a plain-text reply to the sender of an email, in the same thread. Use a message id from "
        "list_emails or get_conversation." + SENT_NOTE,
        _obj(
            {"message_id": _s("The id of the email being answered."), "text": _s("Plain-text reply body.")},
            ["message_id", "text"],
        ),
        "send",
        lambda h, a: (
            "POST",
            _identity(h, f"/mail/messages/{_seg(a['message_id'])}/reply"),
            None,
            {"text": a["text"]},
        ),
    ),
    ToolSpec(
        "list_emails",
        "Lists recent emails in this agent identity's mailbox, newest first, optionally only received "
        "(inbound) or only sent (outbound).",
        _obj(
            {
                "limit": _limit(20, 100),
                "direction": _s("inbound: received only. outbound: sent only.", enum=["inbound", "outbound"]),
            }
        ),
        "read",
        lambda h, a: (
            "GET",
            _identity(h, "/mail/messages"),
            _pick({"limit": 20, **a}, "limit", "direction"),
            None,
        ),
    ),
    ToolSpec(
        "send_text",
        "Sends an SMS from this agent identity's phone number to one phone number." + SENT_NOTE,
        _obj({"to": _s("Recipient. " + E164), "body": _s("Message text.")}, ["to", "body"]),
        "send",
        lambda h, a: ("POST", _identity(h, "/texts"), None, _pick(a, "to", "body")),
    ),
    ToolSpec(
        "place_call",
        "Places an outbound phone call now from this agent identity's number. Returns a call id for "
        "get_call and get_call_transcript. In test mode no real call is made: a simulated callee answers.",
        _obj(
            {
                "to": _s("Who to call. " + E164),
                "reason": _s("Why you are calling, in a sentence. The voice assistant opens with it."),
                "opening": _s("Optional exact first line to say when they answer."),
                "context": _s("Optional facts the voice assistant may use during the call."),
                "hosted": {"type": "boolean", "description": HOSTED},
            },
            ["to", "reason"],
        ),
        "send",
        _place_call,
    ),
    ToolSpec(
        "get_call",
        "Gets one call's status, outcome, who ended it, start and end times, billing, follow-up actions "
        "and summary.",
        _obj({"call_id": _s(CALL_ID)}, ["call_id"]),
        "read",
        lambda h, a: ("GET", f"/v1/calls/{_seg(a['call_id'])}", None, None),
    ),
    ToolSpec(
        "get_call_transcript",
        "Gets the turn-by-turn transcript of one call.",
        _obj({"call_id": _s(CALL_ID)}, ["call_id"]),
        "read",
        lambda h, a: ("GET", f"/v1/calls/{_seg(a['call_id'])}/transcript", None, None),
    ),
    ToolSpec(
        "list_conversations",
        "Lists the people this agent identity has talked to across email, texts and calls, most recent "
        "first, with each person's contact_key for get_conversation.",
        _obj({"limit": _limit(20, 100)}),
        "read",
        lambda h, a: ("GET", _identity(h, "/conversations"), _pick({"limit": 20, **a}, "limit"), None),
    ),
    ToolSpec(
        "get_conversation",
        "Gets the full history with one person (emails, texts and calls, newest first). Use a contact_key "
        "from list_conversations.",
        _obj(
            {
                "contact_key": _s("The person's contact_key from list_conversations."),
                "limit": _limit(50, 200),
            },
            ["contact_key"],
        ),
        "read",
        lambda h, a: (
            "GET",
            _identity(h, f"/conversations/{_seg(a['contact_key'])}"),
            _pick(a, "limit"),
            None,
        ),
    ),
    ToolSpec(
        "lookup_contact",
        "Finds a saved contact by email address or phone number and returns their name, company and saved "
        "memories. Returns null when no contact matches.",
        _obj({"email": _s("Email address to look up."), "phone": _s("Phone number to look up. " + E164)}),
        "read",
        lambda h, a: ("GET", "/v1/contacts/lookup", _pick(a, "email", "phone"), None),
    ),
)

TOOL_NAMES: tuple[str, ...] = tuple(t.name for t in TOOLS)


def catalog() -> list[dict[str, Any]]:
    """The tool catalog as plain data (what `integrations/tool-catalog.json` holds)."""
    return [t.to_dict() for t in TOOLS]


def select_tools(
    include: Iterable[str] | None = None, *, kinds: Iterable[Kind] | None = None
) -> list[ToolSpec]:
    """The tools to expose: all by default, or only the named ones and/or kinds (e.g. kinds=["read"])."""
    names = set(include) if include is not None else None
    if names is not None and (unknown := names - set(TOOL_NAMES)):
        raise ValueError(
            f"Unknown Promptli tools: {', '.join(sorted(unknown))}. Known: {', '.join(TOOL_NAMES)}"
        )
    allowed = set(kinds) if kinds is not None else None
    return [t for t in TOOLS if (names is None or t.name in names) and (allowed is None or t.kind in allowed)]


def default_client(*, user_agent: str | None = None) -> AsyncPromptli:
    """A client from `PROMPTLI_API_KEY`, or else the login saved by `promptli login` (refreshes itself)."""
    auth = credential_auth(CREDENTIALS_PATH, env_key=os.environ.get("PROMPTLI_API_KEY"))
    if auth is None:
        raise PromptliError(
            "Not connected to Promptli: run `promptli login` once (your human approves in the browser), "
            "or set PROMPTLI_API_KEY.",
            code="invalid_api_key",
        )
    base = os.environ.get("PROMPTLI_BASE_URL")
    if not base and CREDENTIALS_PATH.exists():
        stored: dict[str, Any] = json.loads(CREDENTIALS_PATH.read_text())
        oauth = OAuthCredential.from_dict(stored)
        base = oauth.base_url if oauth else stored.get("base_url")
    return AsyncPromptli(auth, base_url=base or DEFAULT_BASE_URL, user_agent=user_agent)


class _LoopThread:
    """A private event loop on a daemon thread. The toolkit's HTTP client lives here, so the same toolkit
    works from sync and async frameworks and from any event loop (frameworks often run tools in threads)."""

    def __init__(self) -> None:
        self.loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self.loop.run_forever, name="promptli-tools", daemon=True)
        self._thread.start()

    def submit(self, coro: Coroutine[Any, Any, T]) -> Future[T]:
        return asyncio.run_coroutine_threadsafe(coro, self.loop)

    def stop(self) -> None:
        self.loop.call_soon_threadsafe(self.loop.stop)


class PromptliToolkit:
    """Runs Promptli tools for one agent identity.

    identity: a handle such as "glow". Leave it out with an agent-scoped login (device flow, `promptli
    login`) and it is looked up once with GET /v1/identities/self.
    client: an `AsyncPromptli` used only by this toolkit (it runs on the toolkit's own event loop). Default:
    `default_client()`.
    include / kinds: limit the tools, e.g. kinds=["read"] for an agent that may only look.
    """

    def __init__(
        self,
        identity: str | None = None,
        *,
        client: AsyncPromptli | None = None,
        include: Iterable[str] | None = None,
        kinds: Iterable[Kind] | None = None,
        user_agent: str = "promptli-tools",
    ) -> None:
        self.specs: list[ToolSpec] = select_tools(include, kinds=kinds)
        self._by_name = {t.name: t for t in self.specs}
        self._client = client or default_client(user_agent=user_agent)
        self._handle = identity
        self._lock: asyncio.Lock | None = None
        self._loop: _LoopThread | None = None

    def spec(self, name: str) -> ToolSpec:
        return self._by_name[name]

    async def _resolve(self) -> str:
        if self._handle:
            return self._handle
        self._lock = self._lock or asyncio.Lock()
        async with self._lock:
            if not self._handle:
                me = await self._client.transport.request("GET", "/v1/identities/self")
                self._handle = str(me["handle"])
        return self._handle

    async def _call(self, name: str, args: Mapping[str, Any], call_id: str | None) -> Any:
        spec = self._by_name.get(name)
        if spec is None:
            return {"error": {"code": "unknown_tool", "message": f"No Promptli tool named {name}."}}
        clean = {k: v for k, v in args.items() if v is not None}
        missing = [k for k in spec.parameters.get("required", []) if k not in clean]
        if missing:
            return {
                "error": {
                    "code": "invalid_request",
                    "message": f"{name} needs: {', '.join(missing)}.",
                    "retryable": False,
                }
            }
        try:
            method, path, params, body = spec.route(await self._resolve(), clean)
            # A framework's tool-call id makes a repeated call (a retry of the same step) send once.
            key = f"tool-{name}-{call_id}" if call_id and method == "POST" else None
            return await self._client.transport.request(
                method, path, params=params, json=body, idempotency_key=key
            )
        except PromptliError as err:
            return {"error": {"code": err.code, "message": err.message, "retryable": err.retryable}}

    def _thread(self) -> _LoopThread:
        if self._loop is None:
            self._loop = _LoopThread()
        return self._loop

    async def arun(self, name: str, args: Mapping[str, Any], *, call_id: str | None = None) -> Any:
        """Run a tool from async code; returns the API's JSON (or an `{"error": …}` object)."""
        fut = self._thread().submit(self._call(name, args, call_id))
        return await asyncio.wrap_future(fut)

    def run(self, name: str, args: Mapping[str, Any], *, call_id: str | None = None) -> Any:
        """Run a tool from sync code (safe inside a running event loop's worker threads)."""
        return self._thread().submit(self._call(name, args, call_id)).result()

    async def arun_json(self, name: str, args: Mapping[str, Any], *, call_id: str | None = None) -> str:
        return json.dumps(await self.arun(name, args, call_id=call_id), default=str)

    def run_json(self, name: str, args: Mapping[str, Any], *, call_id: str | None = None) -> str:
        return json.dumps(self.run(name, args, call_id=call_id), default=str)

    def close(self) -> None:
        if self._loop is not None:
            self._loop.submit(self._client.close()).result()
            self._loop.stop()
            self._loop = None


def is_error(result: Any) -> bool:
    return isinstance(result, dict) and "error" in result and len(result) == 1  # pyright: ignore[reportUnknownArgumentType]
