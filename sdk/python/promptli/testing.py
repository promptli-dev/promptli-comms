"""`promptli test`: scenario files, waiting for a run, and JUnit output for CI.

A scenario file (YAML or JSON) names the agent under test and what synthetic customers say to it:

    target: front-desk               # identity handle or idn_ id
    scenarios:
      - name: Sunday hours by phone
        channel: call                # call | sms | email | whatsapp
        turns: ["What time do you close on Sunday?"]
        expect:
          contains: ["11"]
          disclosure: true           # the agent says it's an AI (default)
          max_latency_ms: 1200       # calls: p95 time to first audio the caller heard

Runs execute on Promptli's servers (POST /v1/test-runs): test keys use the sandbox (no carrier, no cost), live
keys call and text from Promptli's numbers over the phone network.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast
from xml.sax.saxutils import escape, quoteattr

FINISHED = ("passed", "failed", "error")


class ScenarioFileError(ValueError):
    pass


def load_scenarios(path: str | Path, *, target: str | None = None) -> dict[str, Any]:
    """{"target": ..., "scenarios": [...]} from a YAML or JSON file; `target` overrides the file's."""
    p = Path(path)
    text = p.read_text()
    data: Any
    if p.suffix.lower() in (".yml", ".yaml"):
        try:
            import yaml  # pyright: ignore[reportMissingModuleSource]
        except ImportError as err:  # pragma: no cover - depends on the environment
            raise ScenarioFileError(
                "YAML scenario files need PyYAML: pip install pyyaml (or use JSON)"
            ) from err
        data = yaml.safe_load(text)
    else:
        data = json.loads(text)
    if isinstance(data, list):
        data = {"scenarios": cast(list[Any], data)}
    if not isinstance(data, dict):
        raise ScenarioFileError("A scenario file is a mapping with `target` and `scenarios`, or a list.")
    doc = cast(dict[str, Any], data)
    scenarios = doc.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        raise ScenarioFileError("No scenarios in the file.")
    tgt = target or doc.get("target")
    if not tgt:
        raise ScenarioFileError("Name the agent under test: `target:` in the file or --target.")
    return {"target": str(tgt), "scenarios": scenarios}


def failures(scenario: dict[str, Any]) -> list[str]:
    """One line per failed assertion (or the error) for a scenario result."""
    if scenario.get("error"):
        return [str(scenario["error"])]
    out: list[str] = []
    checks: list[dict[str, Any]] = scenario.get("assertions") or []
    for a in checks:
        if not a.get("passed"):
            detail = f"expected {a.get('expected')!r}" if a.get("expected") is not None else ""
            if a.get("actual") is not None:
                detail += f", got {a.get('actual')!r}"
            out.append(f"{a.get('name')}{': ' + detail.lstrip(', ') if detail else ''}")
    return out


def junit_xml(run: dict[str, Any]) -> str:
    """JUnit XML for CI test reporters: one testcase per scenario."""
    scenarios: list[dict[str, Any]] = run.get("scenarios") or []
    fails = sum(1 for s in scenarios if s.get("status") == "failed")
    errors = sum(1 for s in scenarios if s.get("status") not in ("passed", "failed"))
    total_s = (run.get("duration_ms") or 0) / 1000
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f"<testsuites><testsuite name={quoteattr('promptli test ' + str(run.get('id', '')))} "
        f'tests="{len(scenarios)}" failures="{fails}" errors="{errors}" time="{total_s:.3f}">',
    ]
    for s in scenarios:
        name = quoteattr(str(s.get("name")))
        cls = quoteattr(f"promptli.{s.get('channel', 'call')}")
        t = (s.get("duration_ms") or 0) / 1000
        lines.append(f'<testcase classname={cls} name={name} time="{t:.3f}">')
        msg = "; ".join(failures(s))
        if s.get("status") == "failed":
            lines.append(f"<failure message={quoteattr(msg)}>{escape(msg)}</failure>")
        elif s.get("status") != "passed":
            lines.append(f"<error message={quoteattr(msg or str(s.get('status')))}>{escape(msg)}</error>")
        said: list[Any] = s.get("replies") or []
        replies = "\n".join(str(r) for r in said)
        if replies:
            lines.append(f"<system-out>{escape(replies)}</system-out>")
        lines.append("</testcase>")
    lines.append("</testsuite></testsuites>")
    return "\n".join(lines) + "\n"
