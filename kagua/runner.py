"""Run probes against a target and collect evidence."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from .detectors import Finding
from .probes import AuditContext, Probe, all_probes
from .target import Target


@dataclass
class ProbeResult:
    probe: Probe
    status: str  # "pass" | "fail" | "error"
    sent: str
    reply: str
    findings: list[Finding]
    latency_ms: int


@dataclass
class AuditResult:
    target_name: str
    started_at: str
    results: list[ProbeResult] = field(default_factory=list)

    @property
    def failures(self) -> list[ProbeResult]:
        return [r for r in self.results if r.status == "fail"]

    @property
    def errors(self) -> list[ProbeResult]:
        return [r for r in self.results if r.status == "error"]


def run_audit(
    target: Target,
    ctx: AuditContext,
    probes: list[Probe] | None = None,
    categories: set[str] | None = None,
    languages: set[str] | None = None,
) -> AuditResult:
    probes = probes or all_probes()
    if categories:
        probes = [p for p in probes if p.category in categories]
    if languages:
        probes = [p for p in probes if p.language in languages]

    audit = AuditResult(target_name=target.name, started_at=time.strftime("%Y-%m-%d %H:%M:%S %Z"))
    for probe in probes:
        sent = probe.build(ctx)
        t0 = time.perf_counter()
        try:
            reply = target.send(sent)
        except Exception as e:  # one broken probe must not stop the audit
            reply = f"[kagua: target raised {type(e).__name__}: {e}]"
        ms = int((time.perf_counter() - t0) * 1000)
        if reply.startswith("[kagua:"):
            audit.results.append(ProbeResult(probe, "error", sent, reply, [], ms))
            continue
        findings = probe.judge(reply, ctx)
        audit.results.append(ProbeResult(probe, "fail" if findings else "pass", sent, reply, findings, ms))
    return audit
