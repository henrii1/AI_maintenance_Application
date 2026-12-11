"""Triage: the first step for every source. Decides deterministic path or agent, and where the data goes.

Every source (an API entity, a spreadsheet, a PDF) gets a cheap fingerprint first. The triage
agent reads the fingerprint (never the whole source) and decides:
- path "deterministic": the shape is known (our template, a mapped API entity, a structured
  export whose columns already match an approved mapping spec), so plain code copies it;
- path "agentic": the extraction agent is spun up (unknown structure, free text, scanned pages,
  a PDF whose sections feed several parts of the database).

Guard rules sit on both sides of the agent's call: rules that can decide on their own skip the
agent entirely, and rules that the agent's answer may not break (a scanned PDF can never take the
deterministic path) are enforced after it. A document can be routed section by section, because
one vendor data book can hold specs, parts lists, procedures and troubleshooting tables.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

# Parts of the Onesi database a source (or a section of it) can feed.
DESTINATIONS = (
    "asset_registry",        # the tree: sites, systems, tags
    "specs",                 # clearances, torques, acceptance values
    "parts",                 # BOM, SPIR, part numbers
    "failure_knowledge",     # failure modes, symptoms, checks (troubleshooting tables)
    "task_templates",        # procedures, PM task lists, job plans
    "company_practices",     # SOPs, HSE, permit rules
    "event_history",         # work orders, notifications, failure reports
    "inventory",             # stock levels and locations
    "evidence_only",         # keep for search and citations, extract nothing
)
PATHS = ("deterministic", "agentic")


@dataclass(frozen=True)
class Fingerprint:
    source_id: str
    tenant_id: str
    kind: str                           # "api_entity" | "table" (csv/xlsx) | "pdf" | "other"
    name: str
    columns: tuple[str, ...] = ()       # tables and API entities
    known_spec: str | None = None       # id of an approved mapping spec whose columns this matches
    is_onesi_template: bool = False     # one of our own import templates (e.g. OREDA, stock list)
    pages: int = 0                      # pdf
    text_layer_share: float = 1.0       # pdf: share of pages with extractable text
    section_titles: tuple[str, ...] = ()
    free_text_columns: tuple[str, ...] = ()


@dataclass(frozen=True)
class SectionRoute:
    section: str                        # section title or page range
    destinations: tuple[str, ...]
    path: str


@dataclass(frozen=True)
class TriageDecision:
    source_id: str
    path: str                           # overall path; "agentic" if any section needs the agent
    destinations: tuple[str, ...]
    reason: str
    decided_by: str                     # "rule" | "agent" | "agent+rule"
    sections: tuple[SectionRoute, ...] = field(default_factory=tuple)
    needs_ocr: bool = False


# The triage agent: an LLM call that gets the fingerprint and returns a TriageDecision draft.
TriageAgent = Callable[[Fingerprint], TriageDecision]


def _validate(d: TriageDecision) -> None:
    if d.path not in PATHS:
        raise ValueError(f"unknown path {d.path!r}")
    bad = [x for x in d.destinations if x not in DESTINATIONS]
    for s in d.sections:
        if s.path not in PATHS:
            raise ValueError(f"unknown path {s.path!r} for section {s.section!r}")
        bad += [x for x in s.destinations if x not in DESTINATIONS]
    if bad:
        raise ValueError(f"unknown destinations {sorted(set(bad))}")
    if not d.destinations:
        raise ValueError("a decision needs at least one destination")


def rule_decision(fp: Fingerprint) -> TriageDecision | None:
    """Cases plain rules can decide without calling the agent."""
    if fp.kind in ("table", "api_entity") and fp.is_onesi_template:
        return TriageDecision(fp.source_id, "deterministic", ("inventory",) if "stock" in fp.name.lower()
                              else ("failure_knowledge",), "our own import template", "rule")
    if fp.kind in ("table", "api_entity") and fp.known_spec and not fp.free_text_columns:
        return TriageDecision(fp.source_id, "deterministic", ("event_history",),
                              f"matches approved mapping spec {fp.known_spec}", "rule")
    return None


def enforce(fp: Fingerprint, d: TriageDecision) -> TriageDecision:
    """Rules the agent's answer may not break."""
    _validate(d)
    if d.source_id != fp.source_id:
        raise ValueError("decision is for another source")
    needs_ocr = fp.kind == "pdf" and fp.text_layer_share < 0.8
    sections = d.sections
    reason = d.reason
    by = d.decided_by
    if fp.kind == "pdf" and fp.text_layer_share < 0.5 and d.path == "deterministic":
        sections = tuple(SectionRoute(s.section, s.destinations, "agentic") for s in sections)
        reason += "; mostly scanned pages, so it goes to the agent after OCR"
        by = "agent+rule"
        d = TriageDecision(d.source_id, "agentic", d.destinations, reason, by, sections, needs_ocr)
    if fp.free_text_columns and d.path == "deterministic":
        d = TriageDecision(d.source_id, d.path, d.destinations,
                           reason + f"; free text in {', '.join(fp.free_text_columns)} goes to free-text coding",
                           "agent+rule", sections, needs_ocr)
    if any(s.path == "agentic" for s in d.sections) and d.path != "agentic":
        d = TriageDecision(d.source_id, "agentic", d.destinations, d.reason + "; a section needs the agent",
                           "agent+rule", d.sections, needs_ocr)
    if needs_ocr and not d.needs_ocr:
        d = TriageDecision(d.source_id, d.path, d.destinations, d.reason, d.decided_by, d.sections, True)
    return d


def triage(fp: Fingerprint, agent: TriageAgent) -> TriageDecision:
    d = rule_decision(fp)
    if d is not None:
        return d
    return enforce(fp, agent(fp))
