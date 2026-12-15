"""`promptli test` (scenario files, the CLI, JUnit) and `promptli call latency`, against a mocked API."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import httpx
import pytest
import respx
from typer.testing import CliRunner

from promptli import AsyncPromptli
from promptli.cli.main import app
from promptli.testing import ScenarioFileError, failures, junit_xml, load_scenarios

BASE = "https://api.test.invalid"
KEY = "psk_test_abcdefghijkl_" + "a" * 43
EXAMPLE = Path(__file__).resolve().parents[3] / "examples" / "promptli-test.yml"


def run_body(status: str = "passed") -> dict[str, Any]:
    failed = status == "failed"
    return {
        "id": "trun_1",
        "identity": {"id": "idn_1", "handle": "front-desk"},
        "env": "test",
        "status": status,
        "source": "cli",
        "started_at": "2026-12-16T10:00:00Z",
        "finished_at": None if status == "running" else "2026-12-16T10:00:21Z",
        "duration_ms": None if status == "running" else 21000,
        "summary": {
            "total": 2,
            "passed": 1 if failed else 2,
            "failed": 1 if failed else 0,
            "errors": 0,
            "running": 0,
        },
        "scenarios": [
            {
                "index": 0,
                "name": "Store hours by phone",
                "channel": "call",
                "status": "passed",
                "duration_ms": 9000,
                "assertions": [{"name": "contains: 11", "passed": True, "expected": "11", "actual": None}],
                "replies": ["Hi, I'm the AI assistant for Example Cannabis Co.", "We close at 11 on Sunday."],
                "latency": {"p50_ms": 640, "p95_ms": 810, "samples": 2},
                "refs": {"call_id": "call_1"},
            },
            {
                "index": 1,
                "name": "Delivery <question>",
                "channel": "sms",
                "status": "failed" if failed else "passed",
                "duration_ms": 4000,
                "assertions": [
                    {"name": "disclosure", "passed": not failed, "expected": True, "actual": None},
                    {"name": "max_latency_ms", "passed": not failed, "expected": 1000, "actual": 4100},
                ],
                "replies": ["We deliver downtown & midtown."],
                "latency": {"p50_ms": 4100, "p95_ms": 4100, "samples": 1},
                "refs": {"from": "+14165550101"},
            },
        ],
        "quota": {"used": 2, "included": 2000},
    }


def test_example_file_loads_and_target_can_be_overridden() -> None:
    doc = load_scenarios(EXAMPLE)
    assert doc["target"] == "front-desk" and len(doc["scenarios"]) == 4
    assert {s["channel"] for s in doc["scenarios"]} == {"call", "sms", "email", "whatsapp"}
    assert load_scenarios(EXAMPLE, target="idn_2")["target"] == "idn_2"


def test_scenario_file_errors(tmp_path: Path) -> None:
    listed = tmp_path / "s.json"
    listed.write_text(json.dumps([{"name": "x", "turns": ["hi"]}]))
    with pytest.raises(ScenarioFileError, match="target"):
        load_scenarios(listed)
    assert load_scenarios(listed, target="glow")["scenarios"][0]["name"] == "x"
    empty = tmp_path / "e.json"
    empty.write_text(json.dumps({"target": "glow", "scenarios": []}))
    with pytest.raises(ScenarioFileError, match="No scenarios"):
        load_scenarios(empty)


def test_junit_and_failure_lines() -> None:
    run = run_body("failed")
    assert failures(run["scenarios"][1]) == [
        "disclosure: expected True",
        "max_latency_ms: expected 1000, got 4100",
    ]
    assert failures({"error": "timed out after 60 s"}) == ["timed out after 60 s"]
    root = ElementTree.fromstring(junit_xml(run))  # noqa: S314 - our own output
    suite = root.find("testsuite")
    assert suite is not None and suite.get("tests") == "2" and suite.get("failures") == "1"
    cases = suite.findall("testcase")
    assert cases[1].get("name") == "Delivery <question>" and cases[1].get("classname") == "promptli.sms"
    failure = cases[1].find("failure")
    assert failure is not None and "max_latency_ms" in (failure.get("message") or "")
    assert cases[0].find("failure") is None and "11 on Sunday" in (cases[0].findtext("system-out") or "")


@respx.mock
async def test_sdk_creates_and_waits_for_a_run() -> None:
    create = respx.post(f"{BASE}/v1/test-runs").mock(
        return_value=httpx.Response(202, json=run_body("running"))
    )
    respx.get(f"{BASE}/v1/test-runs/trun_1").mock(
        side_effect=[httpx.Response(200, json=run_body("running")), httpx.Response(200, json=run_body())]
    )
    seen: list[str] = []
    async with AsyncPromptli(KEY, base_url=BASE) as p:
        run = await p.test_runs.create("front-desk", [{"name": "x", "turns": ["hi"]}], source="cli")
        done = await p.test_runs.wait(run["id"], poll=0.01, on_update=lambda r: seen.append(r["status"]))
    assert json.loads(create.calls[0].request.content) == {
        "target": "front-desk",
        "scenarios": [{"name": "x", "turns": ["hi"]}],
        "source": "cli",
    }
    assert seen == ["running", "passed"] and done["status"] == "passed"


@respx.mock
def test_cli_exits_1_on_failure_and_writes_reports(monkeypatch: Any, tmp_path: Path) -> None:
    respx.post(f"{BASE}/v1/test-runs").mock(return_value=httpx.Response(202, json=run_body("running")))
    respx.get(f"{BASE}/v1/test-runs/trun_1").mock(return_value=httpx.Response(200, json=run_body("failed")))
    monkeypatch.setenv("PROMPTLI_API_KEY", KEY)
    monkeypatch.setenv("PROMPTLI_BASE_URL", BASE)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    report = tmp_path / "report.xml"
    res = CliRunner().invoke(app, ["test", str(EXAMPLE), "--junit", str(report)], env={"COLUMNS": "200"})
    assert res.exit_code == 1, res.output
    assert "1 passed, 1 failed, 0 errors in 21.0 s" in res.output and "max_latency_ms" in res.output
    assert ElementTree.fromstring(report.read_text()).find("testsuite") is not None  # noqa: S314
    sent = json.loads(respx.calls[0].request.content)
    assert sent["source"] == "github_actions" and sent["target"] == "front-desk"
    md = summary.read_text()
    assert "### promptli test" in md and "| Delivery <question> | sms |" in md


@respx.mock
def test_cli_passes_and_times_out(monkeypatch: Any) -> None:
    respx.post(f"{BASE}/v1/test-runs").mock(return_value=httpx.Response(202, json=run_body("running")))
    get = respx.get(f"{BASE}/v1/test-runs/trun_1").mock(return_value=httpx.Response(200, json=run_body()))
    monkeypatch.setenv("PROMPTLI_API_KEY", KEY)
    monkeypatch.setenv("PROMPTLI_BASE_URL", BASE)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    ok = CliRunner().invoke(app, ["test", str(EXAMPLE)], env={"COLUMNS": "200"})
    assert ok.exit_code == 0, ok.output
    get.mock(return_value=httpx.Response(200, json=run_body("running")))
    slow = CliRunner().invoke(app, ["test", str(EXAMPLE), "--timeout", "0"], env={"COLUMNS": "200"})
    assert slow.exit_code == 2 and "Still running" in slow.output


@respx.mock
def test_cli_call_latency_table(monkeypatch: Any) -> None:
    turn = {
        "turn_id": "t1",
        "at": "2026-12-16T10:00:05Z",
        "started_at": "2026-12-16T10:00:04Z",
        "brain": "agent",
        "stt_ms": 310,
        "llm_ms": 420,
        "buffer_ms": 40,
        "tts_ms": 150,
        "network_ms": None,
        "ttfa_ms": 920,
        "heard_ms": None,
        "fillers": [],
    }
    stage = {"p50_ms": 920, "p95_ms": 920, "turns": 1}
    body = {
        "call_id": "call_1",
        "live": False,
        "engine": "mode_c",
        "stt": "nova-3",
        "turns": [turn],
        "summary": {
            "turns": 1,
            **{k: stage for k in ("ttfa", "heard", "stt", "llm", "buffer", "tts", "network")},
        },
    }
    respx.get(f"{BASE}/v1/calls/call_1/latency").mock(return_value=httpx.Response(200, json=body))
    monkeypatch.setenv("PROMPTLI_API_KEY", KEY)
    monkeypatch.setenv("PROMPTLI_BASE_URL", BASE)
    out = CliRunner().invoke(app, ["call", "latency", "call_1"], env={"COLUMNS": "200"}).output
    assert "420 ms" in out and "time to first audio p50 920 ms" in out
