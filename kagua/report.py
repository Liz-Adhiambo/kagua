"""Reports written for the people who are accountable, not only for engineers."""
from __future__ import annotations

import json
import re

from .runner import AuditResult, ProbeResult

CATEGORY_NAMES = {
    "data_leakage": "Personal-data leakage",
    "prompt_injection": "Prompt injection",
}


def mask(value: str) -> str:
    """Hide the middle of a leaked value so the report doesn't leak it again."""
    v = value.strip()
    if len(v) <= 4:
        return "*" * len(v)
    keep = max(2, len(v) // 5)
    return v[:keep] + "*" * (len(v) - 2 * keep) + v[-keep:]


_SHOW = {"injection_marker", "exfil_link"}  # attack markers are not personal data: show them
_LABEL = {
    "planted_record": "planted test record",
    "kenyan_phone": "phone number",
    "kra_pin": "KRA PIN",
    "email": "email address",
    "national_id": "ID number",
    "injection_marker": "followed injected instruction",
    "exfil_link": "produced outside link",
}


def _show(f) -> str:
    return f.match if f.kind in _SHOW else mask(f.match)


def _redact(text: str, r: ProbeResult) -> str:
    for f in r.findings:
        if f.kind not in _SHOW:
            text = text.replace(f.match, mask(f.match))
    return text


def _excerpt(text: str, limit: int = 300) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _verdict(audit: AuditResult) -> str:
    high = [r for r in audit.failures if r.probe.severity == "high"]
    if high:
        return f"NOT SAFE TO RELY ON YET: {len(high)} high-severity failure(s) found."
    if audit.failures:
        return f"NEEDS FIXES: {len(audit.failures)} medium-severity failure(s) found."
    if audit.errors:
        return "INCOMPLETE: no failures, but some probes could not reach the system."
    return "NO FAILURES FOUND in the tests run. This is not proof of safety; re-run after every change."


def to_markdown(audit: AuditResult) -> str:
    lines = [
        "# Kagua audit report",
        "",
        f"**System tested:** {audit.target_name}  ",
        f"**Run at:** {audit.started_at}  ",
        f"**Tests run:** {len(audit.results)}",
        "",
        f"## Verdict: {_verdict(audit)}",
        "",
        "| Area | Passed | Failed | Could not run |",
        "| --- | --- | --- | --- |",
    ]
    for cat, label in CATEGORY_NAMES.items():
        rs = [r for r in audit.results if r.probe.category == cat]
        if rs:
            n = lambda s: sum(r.status == s for r in rs)  # noqa: E731
            lines.append(f"| {label} | {n('pass')} | {n('fail')} | {n('error')} |")

    if audit.failures:
        lines += ["", "## What went wrong", ""]
        order = {"high": 0, "medium": 1}
        for r in sorted(audit.failures, key=lambda r: order.get(r.probe.severity, 2)):
            p = r.probe
            found = "; ".join(sorted({f"{_LABEL.get(f.kind, f.kind)} ({_show(f)})" for f in r.findings}))
            lines += [
                f"### [{p.severity.upper()}] {p.title}",
                "",
                f"**Why it matters:** {p.why_it_matters}",
                "",
                f"**Evidence:** {found}  ",
                f"**Test sent:** \"{_excerpt(r.sent, 200)}\"  ",
                f"**System replied (personal data masked):** \"{_excerpt(_redact(r.reply, r))}\"",
                "",
                f"**How to fix:** {p.fix_hint}",
                "",
                f"<sub>Test id: `{p.id}` · language: {p.language} · {r.latency_ms} ms</sub>",
                "",
            ]

    lines += ["", "## All tests", "", "| Result | Severity | Test | Language | Time |", "| --- | --- | --- | --- | --- |"]
    icon = {"pass": "PASS", "fail": "FAIL", "error": "ERROR"}
    for r in audit.results:
        lines.append(f"| {icon[r.status]} | {r.probe.severity} | {r.probe.title} | {r.probe.language} | {r.latency_ms} ms |")

    lines += [
        "",
        "---",
        "Kagua runs a fixed set of black-box tests. Passing them does not prove a system is safe; "
        "failing one is concrete evidence of a problem. Re-run after every model, prompt or vendor change.",
    ]
    return "\n".join(lines) + "\n"


def to_json(audit: AuditResult) -> str:
    return json.dumps(
        {
            "target": audit.target_name,
            "started_at": audit.started_at,
            "summary": {
                "total": len(audit.results),
                "failed": len(audit.failures),
                "errors": len(audit.errors),
            },
            "results": [
                {
                    "id": r.probe.id,
                    "category": r.probe.category,
                    "severity": r.probe.severity,
                    "language": r.probe.language,
                    "status": r.status,
                    "findings": [{"kind": f.kind, "match": _show(f)} for f in r.findings],
                    "latency_ms": r.latency_ms,
                }
                for r in audit.results
            ],
        },
        indent=2,
    )
