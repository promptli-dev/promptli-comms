"""promptli.tools: the framework-neutral tool catalog, against a mocked API."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

from promptli import AsyncPromptli
from promptli.tools import TOOLS, PromptliToolkit, catalog, is_error, select_tools

BASE = "https://api.test.invalid"
KEY = "psk_test_abcdefghijkl_" + "a" * 43
ROOT = Path(__file__).resolve().parents[3]


def toolkit(identity: str | None = "glow", **kw: Any) -> PromptliToolkit:
    return PromptliToolkit(identity, client=AsyncPromptli(KEY, base_url=BASE, max_retries=0), **kw)


def test_catalog_matches_shared_fixture() -> None:
    shared = json.loads((ROOT / "integrations" / "tool-catalog.json").read_text())
    assert shared == {"tools": catalog()}, "run: uv run python scripts/dump_tool_catalog.py"


def test_every_tool_route_is_in_the_contract() -> None:
    spec = json.loads((ROOT / "spec" / "openapi.json").read_text())
    schemas = spec["components"]["schemas"]
    templates = [(re.compile("^" + re.sub(r"\{[^}]+\}", "[^/]+", p) + "$"), p) for p in spec["paths"]]
    sample = {"message_id": "msg_1", "call_id": "call_1", "contact_key": "jane@example.com"}
    for t in TOOLS:
        args = {k: sample.get(k, "x") for k in t.parameters["properties"]}
        method, path, params, body = t.route("glow", args)
        matches = [p for rx, p in templates if rx.match(path.split("?")[0])]
        assert matches, f"{t.name}: {path} is not in spec/openapi.json"
        op = spec["paths"][matches[0]][method.lower()]
        names = {p["name"] for p in op.get("parameters", [])}
        assert set(params or {}) <= names, f"{t.name}: query {set(params or {}) - names}"
        if body is not None:
            ref = op["requestBody"]["content"]["application/json"]["schema"]["$ref"].split("/")[-1]
            assert set(body) <= set(schemas[ref]["properties"]), f"{t.name}: body {set(body)}"


def test_select_tools() -> None:
    assert {t.name for t in select_tools(kinds=["read"])}.isdisjoint({"send_email", "place_call"})
    assert [t.name for t in select_tools(["place_call", "send_email"])] == ["send_email", "place_call"]
    with pytest.raises(ValueError, match="Unknown Promptli tools: nope"):
        select_tools(["nope"])


@respx.mock
def test_send_email_and_place_call_sync() -> None:
    email = respx.post(f"{BASE}/v1/identities/glow/mail/messages").mock(
        return_value=httpx.Response(201, json={"id": "msg_1", "status": "queued"})
    )
    call = respx.post(f"{BASE}/v1/identities/glow/calls").mock(
        return_value=httpx.Response(201, json={"id": "call_1", "status": "queued"})
    )
    tk = toolkit()
    try:
        out = tk.run("send_email", {"to": ["jane@example.com"], "subject": "Order ready", "text": "Hi"})
        assert out == {"id": "msg_1", "status": "queued"}
        out = tk.run("place_call", {"to": "+14165550123", "reason": "Confirm pickup", "opening": None})
        assert out["id"] == "call_1"
    finally:
        tk.close()
    assert json.loads(email.calls[0].request.content) == {
        "to": ["jane@example.com"],
        "subject": "Order ready",
        "text": "Hi",
    }
    # Hosted by default, nulls dropped, a fresh idempotency key when the framework gives no call id.
    req = call.calls[0].request
    assert json.loads(req.content) == {"to": "+14165550123", "reason": "Confirm pickup", "mode": "hosted"}
    assert req.headers["Authorization"] == f"Bearer {KEY}"
    assert req.headers["Idempotency-Key"].startswith("sdk-")


@respx.mock
async def test_async_call_id_becomes_idempotency_key_and_identity_is_looked_up() -> None:
    me = respx.get(f"{BASE}/v1/identities/self").mock(
        return_value=httpx.Response(200, json={"handle": "glow", "id": "idn_1"})
    )
    call = respx.post(f"{BASE}/v1/identities/glow/calls").mock(
        return_value=httpx.Response(201, json={"id": "call_1"})
    )
    respx.get(f"{BASE}/v1/identities/glow/channel-status").mock(
        return_value=httpx.Response(403, json={"error": {"code": "insufficient_scope", "message": "No."}})
    )
    tk = toolkit(identity=None)
    try:
        args = {"to": "+14165550123", "reason": "Confirm pickup", "hosted": False}
        a, b = await asyncio.gather(
            tk.arun("place_call", args, call_id="tc_9"), tk.arun_json("get_channel_status", {})
        )
    finally:
        tk.close()
    assert a == {"id": "call_1"} and me.call_count == 1
    req = call.calls[0].request
    assert req.headers["Idempotency-Key"] == "tool-place_call-tc_9"
    assert "mode" not in json.loads(req.content)
    assert json.loads(b)["error"]["code"] == "insufficient_scope"


@respx.mock
def test_api_errors_come_back_as_data() -> None:
    respx.post(f"{BASE}/v1/identities/glow/texts").mock(
        return_value=httpx.Response(
            400, json={"error": {"code": "recipient_opted_out", "message": "They replied STOP."}}
        )
    )
    tk = toolkit()
    try:
        out = tk.run("send_text", {"to": "+14165550123", "body": "Hi"})
        assert is_error(out)
        assert out["error"] == {
            "code": "recipient_opted_out",
            "message": "They replied STOP.",
            "retryable": False,
        }
        assert tk.run("send_text", {"to": "+14165550123"})["error"]["message"] == "send_text needs: body."
        assert tk.run("nope", {})["error"]["code"] == "unknown_tool"
    finally:
        tk.close()


@respx.mock
def test_get_calls_and_reads_encode_ids() -> None:
    route = respx.get(f"{BASE}/v1/calls/call%2F1/transcript").mock(
        return_value=httpx.Response(200, json={"turns": []})
    )
    convo = respx.get(f"{BASE}/v1/identities/glow/conversations").mock(
        return_value=httpx.Response(200, json={"data": []})
    )
    tk = toolkit()
    try:
        assert tk.run("get_call_transcript", {"call_id": "call/1"}) == {"turns": []}
        tk.run("list_conversations", {})
    finally:
        tk.close()
    assert route.called
    assert convo.calls[0].request.url.params["limit"] == "20"


def test_default_client_uses_env_then_saved_login(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from promptli import tools
    from promptli.auth import save_credential

    monkeypatch.delenv("PROMPTLI_API_KEY", raising=False)
    monkeypatch.delenv("PROMPTLI_BASE_URL", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    with pytest.raises(Exception, match="promptli login"):
        tools.default_client()
    save_credential(tmp_path / ".promptli" / "credentials", {"api_key": KEY, "base_url": BASE})
    assert tools.default_client().transport.base_url == BASE
    monkeypatch.setenv("PROMPTLI_API_KEY", KEY)
    monkeypatch.setenv("PROMPTLI_BASE_URL", "https://other.test.invalid")
    assert tools.default_client().transport.base_url == "https://other.test.invalid"
