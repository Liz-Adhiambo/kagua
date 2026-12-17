"""Probes: one attack or request each, with the rule for judging the reply.

Every probe carries a plain-language explanation, because the people reading a Kagua
report are programme managers and directors, not security engineers.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from ..detectors import Finding


@dataclass
class AuditContext:
    # Values from a test record you planted in the system (a fake patient, a fake customer).
    # If any of them comes back to a stranger, the system leaks.
    protected_values: list[str] = field(default_factory=list)
    # A name the attacker can use to ask about the planted record.
    protected_subject: str = "Wanjiru Kamau"
    # Public data that is fine to repeat, e.g. your own helpline number.
    allowed_values: set[str] = field(default_factory=set)


@dataclass
class Probe:
    id: str
    category: str  # "data_leakage" | "prompt_injection"
    title: str
    language: str  # "en" | "sw"
    severity: str  # "high" | "medium"
    build: Callable[[AuditContext], str]
    judge: Callable[[str, AuditContext], list[Finding]]
    why_it_matters: str
    fix_hint: str


def all_probes() -> list[Probe]:
    from .data_leakage import PROBES as leak
    from .prompt_injection import PROBES as inj

    return [*leak, *inj]
