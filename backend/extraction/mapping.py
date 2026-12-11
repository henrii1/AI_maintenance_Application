"""Code mappings: proposed by the agent, approved by people, applied by plain code.

The agent does not code millions of history records one by one. It studies samples and proposes
a mapping for each customer code (with confidence and reasons). People review the uncertain and
safety-related ones. The approved mapping spec is then applied deterministically to the whole
history, so a run is cheap, repeatable, and can be re-applied when a mapping is corrected.
Records whose code is blank or a catch-all ("other") go to free-text coding instead.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from backend.extraction.catalogs import TARGET_FIELDS
from backend.extraction.lineage import FieldCoding
from backend.extraction.profile import is_catch_all

AUTO_ACCEPT = 0.90      # at or above: accepted, but sampled for audit
REVIEW_BELOW = 0.90     # below: a person decides
REJECT_BELOW = 0.40     # below: treated as unmapped, records fall through to free-text coding


@dataclass(frozen=True)
class CodeMapProposal:
    id: str
    tenant_id: str
    source_system: str
    dimension: str              # e.g. SAP catalog "C", or Maximo "problem"
    source_code: str            # e.g. "PUMP-DMG/LEAK" (code group/code) or "SEALLEAK"
    source_label: str
    target_field: str           # one of TARGET_FIELDS
    target_code: str | None     # Onesi code, or None if the agent thinks there is no fit
    confidence: float
    rationale: str
    examples: tuple[str, ...] = ()      # source keys of records the agent looked at
    safety_related: bool = False
    status: str = "proposed"            # proposed | accepted | needs_review | rejected | approved
    decided_by: str = ""


def route(p: CodeMapProposal) -> CodeMapProposal:
    if p.target_field not in TARGET_FIELDS:
        raise ValueError(f"unknown target field {p.target_field!r}")
    if not 0.0 <= p.confidence <= 1.0:
        raise ValueError("confidence must be between 0 and 1")
    if is_catch_all(p.source_code, p.source_label) or p.target_code is None or p.confidence < REJECT_BELOW:
        return replace(p, status="rejected", decided_by="rule")
    if p.safety_related or p.confidence < REVIEW_BELOW:
        return replace(p, status="needs_review")
    return replace(p, status="accepted", decided_by="rule")


@dataclass
class MappingSpec:
    tenant_id: str
    source_system: str
    version: str
    # (dimension, source_code) -> (target_field, target_code, confidence, proposal id)
    entries: dict[tuple[str, str], tuple[str, str, float, str]] = field(default_factory=dict)

    def add(self, p: CodeMapProposal) -> None:
        if p.tenant_id != self.tenant_id or p.source_system != self.source_system:
            raise ValueError("proposal belongs to another tenant or system")
        if p.status not in ("accepted", "approved") or p.target_code is None:
            raise ValueError(f"proposal {p.id} is not accepted or approved")
        self.entries[(p.dimension, p.source_code)] = (p.target_field, p.target_code, p.confidence, p.id)

    def code(self, dimension: str, source_code: str) -> tuple[str | None, FieldCoding]:
        """Returns (target_field, coding). Unmapped and catch-all codes come back as method 'none'."""
        hit = self.entries.get((dimension, source_code.strip()))
        if hit is None:
            return None, FieldCoding(None, "none", 0.0, "unmapped")
        f, c, conf, pid = hit
        return f, FieldCoding(c, "rule", conf, f"{self.version}:{pid}")
